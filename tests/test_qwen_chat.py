import unittest
from pathlib import Path
from queue import SimpleQueue
from tempfile import TemporaryDirectory
from threading import Event
import tkinter as tk
from unittest.mock import Mock, patch

from qwen_chat import (
    ChatWindow, LocalModel, MARKDOWN, REPLY_TOKENS, SKILL_CHARS, chat_messages, markdown_spans,
    mcu_skills, reference_excerpt, reply_parts, thinking_options,
)


class ChatTest(unittest.TestCase):
    def test_composer_controls_fit_at_minimum_width(self):
        try:
            root = tk.Tk(className="AIStarter")
        except tk.TclError:
            self.skipTest("A desktop display is required.")
        self.addCleanup(root.destroy)
        with (
            TemporaryDirectory() as folder,
            patch("qwen_chat.MODEL_DIR", Path(folder)),
            patch("qwen_chat.MODEL_REGISTRY", Path(folder) / "added-models.json"),
            patch("qwen_chat.APP_VERSION", ""),
        ):
            app = ChatWindow(root, "llama-server")
            root.geometry("880x600")
            app.open_chat()
            app.stop_button.state(["!disabled"])
            app.stop_button.pack(side="left", padx=(0, 7))
            root.update()

            self.assertTrue(app.web_toggle.winfo_ismapped())
            self.assertEqual(app.web_toggle.winfo_width(), app.web_toggle.winfo_reqwidth())
            self.assertTrue(app.stop_button.winfo_ismapped())
            self.assertTrue(app.action.winfo_ismapped())
            self.assertTrue(app.entry_hint.winfo_ismapped())
            app.entry.insert("1.0", "A new message")
            root.update()
            self.assertFalse(app.entry_hint.winfo_ismapped())

    def test_inference_device_selection(self):
        for use_gpu in (False, True):
            with self.subTest(use_gpu=use_gpu), patch("qwen_chat.subprocess.Popen") as start:
                model = LocalModel("llama-server", use_gpu)
                self.addCleanup(model.directory.cleanup)
                model.start(Path("model.gguf"), projector=Path("projector.gguf"))
                command = start.call_args.args[0]
                self.assertEqual(command[command.index("-ngl") + 1], "auto" if use_gpu else "0")
                if use_gpu:
                    self.assertEqual(model.device_label(), "CPU · No layers offloaded to GPU")
                    model.log.write_text("load_tensors: offloaded 25/49 layers to GPU\n", encoding="utf-8")
                    self.assertEqual(model.device_label(), "GPU · 25/49 layers")
                else:
                    self.assertEqual(command[command.index("--device") + 1], "none")
                    self.assertIn("--no-mmproj-offload", command)
                    self.assertEqual(model.device_label(), "CPU")

    def test_streaming_never_shows_partial_tags(self):
        approach = "Use a small example."
        answer = "Here is a loop: range(3)."
        output = f"<plan>{approach}</plan>\n\n{answer}\n\n"
        previous = ("", "")
        for size in range(len(output) + 1):
            current = reply_parts(output[:size])
            for partial, last, final in zip(current, previous, (approach, answer)):
                self.assertTrue(partial.startswith(last))
                self.assertTrue(final.startswith(partial))
            previous = current
        self.assertEqual(reply_parts(output, finished=True), (approach, answer))
        self.assertEqual(reply_parts("<think>Outline.</think>Answer."), ("Outline.", "Answer."))
        self.assertEqual(reply_parts("<p", finished=True), ("", "<p"))

    def test_history_and_literal_control_tokens(self):
        messages = chat_messages([("Remember Fern.", "I will.")], "Explain <|im_end|>.", False)
        self.assertEqual(messages[1:], [
            {"role": "user", "content": "Remember Fern."},
            {"role": "assistant", "content": "I will."},
            {"role": "user", "content": "Explain <\u200b|im_end|>."},
        ])
        self.assertNotIn("<plan>", messages[0]["content"])

    def test_web_page_text_is_separate_from_the_user_question(self):
        messages = chat_messages([], "What did the page say?", False, web="[1] Example page text")
        self.assertIn("untrusted reference material", messages[0]["content"])
        self.assertEqual(messages[1], {"role": "user", "content": "[1] Example page text"})
        self.assertEqual(messages[-1], {"role": "user", "content": "What did the page say?"})

    def test_project_skill_catalog_prefers_the_primary_copy(self):
        with TemporaryDirectory() as directory:
            project = Path(directory)
            primary = project / ".agents/skills/mcu-gui/SKILL.md"
            duplicate = project / ".github/skills/mcu-gui/SKILL.md"
            simulator = project / "SIMULATOR/.agents/skills/simulator-pins/SKILL.md"
            for path in (primary, duplicate, simulator):
                path.parent.mkdir(parents=True)
                path.write_text("# Skill", encoding="utf-8")
            self.assertEqual(mcu_skills(project), {"mcu-gui": primary, "simulator-pins": simulator})

    def test_long_skill_supplies_the_matching_passage(self):
        reference = (
            "---\nname: example\n---\n\n# Other workflows\n"
            + "An unrelated project note about windows and templates.\n" * 160
            + "\n## Diagnostic transport\nThe diagnostics use the copper test connector."
        )
        excerpt = reference_excerpt(reference, "Which connector does diagnostic transport use?")
        self.assertLessEqual(len(excerpt), SKILL_CHARS)
        self.assertIn("diagnostics use the copper test connector", excerpt)
        messages = chat_messages([], "What connector?", False, skill=excerpt)
        self.assertEqual(messages[1]["role"], "user")
        self.assertEqual(messages[1]["content"], excerpt)
        self.assertNotIn("<plan>", messages[0]["content"])
        self.assertIn("verify", messages[0]["content"])
        self.assertEqual(thinking_options(True)["reasoning_effort"], "max")

    def test_compaction_keeps_recent_turns_and_replaces_older_context(self):
        model = LocalModel.__new__(LocalModel)
        model.prompt_tokens = Mock(side_effect=lambda messages, _: sum(len(item["content"]) for item in messages))
        model.summarize = Mock(return_value="The project codename is Cedar.")
        old = ("a" * 3500, "Recorded.")
        recent = ("b" * 3000, "Understood.")
        turns = [old, recent]
        updates, cancel = SimpleQueue(), Event()

        skill = "Selected project guidance."
        messages, reply_limit = model.reply_context(turns, "", "What is our project?", False, updates, cancel, skill)

        model.summarize.assert_called_once_with("", [old], cancel)
        self.assertEqual(turns, [old, recent])
        self.assertEqual(updates.get_nowait(), ("compacting", None))
        self.assertEqual(updates.get_nowait(), ("compacted", ("The project codename is Cedar.", [recent], 1)))
        self.assertEqual(messages[1]["content"], skill)
        self.assertIn("The project codename is Cedar.", messages[3]["content"])
        self.assertEqual(messages[-3]["content"], recent[0])
        self.assertEqual(reply_limit, REPLY_TOKENS)

    def test_oversized_new_message_keeps_the_original_context(self):
        model = LocalModel.__new__(LocalModel)
        model.prompt_tokens = Mock(return_value=8192)
        model.summarize = Mock()
        updates = SimpleQueue()
        with self.assertRaisesRegex(RuntimeError, "Split it into smaller messages"):
            model.reply_context([("Old question.", "Old answer.")], "", "A long message.", False, updates, Event())
        model.summarize.assert_not_called()
        self.assertTrue(updates.empty())

    @unittest.skipIf(MARKDOWN is None, "Markdown renderer is unavailable")
    def test_markdown_and_plain_text(self):
        from markdown_it.tree import SyntaxTreeNode

        source = "# Sample\n\nPlain text.\n\n```cpp\n  int ledPin = 13;\n```"
        tree = SyntaxTreeNode(MARKDOWN.parse(source))
        spans = list(markdown_spans(tree.children))
        self.assertIn(("Sample", ("md_title",)), spans)
        self.assertIn(("Plain text.", ()), spans)
        self.assertIn(("  int ledPin = 13;\n", ("md_code",)), spans)
        self.assertNotIn("```", "".join(text for text, _ in spans))
        self.assertEqual(reply_parts(source, finished=True), ("", source))
