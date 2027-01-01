import unittest
from contextlib import nullcontext
from pathlib import Path
from queue import SimpleQueue
from subprocess import TimeoutExpired
from tempfile import TemporaryDirectory
from threading import Event
import tkinter as tk
from unittest.mock import Mock, patch

from chat_history import load_chat
from chat_view import CodeBlock, MARKDOWN, markdown_spans
from model_library import read_settings, remember_loaded_model
from qwen_chat import (
    CONTEXT_TOKENS, CONTINUE_PROMPT, ChatWindow, LocalModel, SKILL_CHARS, chat_messages,
    gpu_available, reference_excerpt, reply_parts, thinking_options,
)
from workspace_instructions import workspace_catalog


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
            patch("qwen_chat.APP_SETTINGS", Path(folder) / "settings.json"),
            patch("qwen_chat.HISTORY_DIR", Path(folder) / "history"),
            patch("qwen_chat.APP_VERSION", ""),
        ):
            app = ChatWindow(root, "llama-server")
            root.geometry("880x600")
            app.ready = True
            app.open_chat()
            app.view.set_generating(True)
            self.addCleanup(app.view.set_generating, False)
            root.update()

            self.assertEqual(app.view.transcript.winfo_rootx(), app.view.composer.winfo_rootx())
            self.assertLessEqual(app.view.attach_button.winfo_rooty(), app.view.send_button.winfo_rooty())
            self.assertEqual(app.view.skill_picker.winfo_width(), app.view.skill_picker.winfo_reqwidth())
            self.assertTrue(app.view.stop_button.winfo_ismapped())
            self.assertTrue(app.view.send_button.winfo_ismapped())
            self.assertTrue(app.view.entry_hint.winfo_ismapped())
            self.assertEqual(app.view.entry_hint.winfo_y(), app.view.entry.bbox("1.0")[1])
            app.view.entry.insert("1.0", "A new message")
            root.update()
            self.assertFalse(app.view.entry_hint.winfo_ismapped())

            app.ready, app.cancel = True, Event()
            with patch("qwen_chat.filedialog.askdirectory", return_value=folder) as choose:
                app.choose_workspace()
                self.assertTrue(choose.call_args.kwargs["mustexist"])
            app.send()
            app.clear_workspace()
            self.assertEqual(app.pending[0].work_directory, Path(folder).resolve())
            self.assertIsNone(app.work_directory)

    def test_startup_preloads_the_last_model_on_its_saved_device(self):
        try:
            root = tk.Tk(className="AIStarter")
        except tk.TclError:
            self.skipTest("A desktop display is required.")
        self.addCleanup(root.destroy)
        with TemporaryDirectory() as folder:
            directory = Path(folder)
            model = directory / "local.gguf"
            model.touch()
            remember_loaded_model(directory / "last-model.json", model, True)
            with (
                patch("qwen_chat.MODEL_DIR", directory),
                patch("qwen_chat.MODEL_REGISTRY", directory / "added-models.json"),
                patch("qwen_chat.APP_SETTINGS", directory / "settings.json"),
                patch("qwen_chat.HISTORY_DIR", directory / "history"),
                patch("qwen_chat.APP_VERSION", ""),
                patch.object(root, "after") as schedule,
            ):
                app = ChatWindow(root, "llama-server")
                self.addCleanup(app.progress.stop)
                self.assertEqual(app.model_path, model)
                self.assertTrue(app.use_gpu.get())
                self.assertFalse(app.ready)
                self.assertEqual(app.view.entry.cget("state"), "disabled")
                schedule.assert_called_once_with(30, app.start_model, app.load_cancel)

    def test_inference_device_selection(self):
        for use_gpu in (False, True):
            with self.subTest(use_gpu=use_gpu), patch("qwen_chat.subprocess.Popen") as start:
                model = LocalModel("llama-server", use_gpu)
                self.addCleanup(model.directory.cleanup)
                model.start(Path("model.gguf"), projector=Path("projector.gguf"))
                command = start.call_args.args[0]
                self.assertEqual(command[command.index("-ngl") + 1], "auto" if use_gpu else "0")
                self.assertEqual(command[command.index("--sleep-idle-seconds") + 1], "-1")
                if use_gpu:
                    self.assertEqual(model.device_label(), "CPU · No layers offloaded to GPU")
                    model.log.write_text("load_tensors: offloaded 25/49 layers to GPU\n", encoding="utf-8")
                    self.assertEqual(model.device_label(), "GPU · 25/49 layers · limited by available VRAM")
                    model.log.write_text("load_tensors: offloaded 49/49 layers to GPU\n", encoding="utf-8")
                    self.assertEqual(model.device_label(), "GPU · 49/49 layers")
                else:
                    self.assertEqual(command[command.index("--device") + 1], "none")
                    self.assertIn("--no-mmproj-offload", command)
                    self.assertEqual(model.device_label(), "CPU")

    def test_device_detection_checks_the_runtime_listing(self):
        with patch("qwen_chat.subprocess.run") as run:
            for listing, expected in (
                ("Available devices:\n  Vulkan0: NVIDIA RTX 2060 (8192 MiB)\n", True),
                ("Available devices:\n  CUDA0: NVIDIA RTX 2060 (8192 MiB)\n", True),
                ("Available devices:\n  Vulkan0: llvmpipe (CPU software renderer)\n", False),
                ("Vulkan backend loaded\nAvailable devices:\n", False),
            ):
                with self.subTest(listing=listing):
                    run.return_value.stdout = listing
                    self.assertEqual(gpu_available("llama-server"), expected)
            run.side_effect = TimeoutExpired("llama-server", 5)
            self.assertFalse(gpu_available("llama-server"))

    def test_gpu_toggle_saves_and_immediately_reloads_active_model(self):
        try:
            root = tk.Tk(className="AIStarter")
        except tk.TclError:
            self.skipTest("A desktop display is required.")
        self.addCleanup(root.destroy)
        with (
            TemporaryDirectory() as folder,
            patch("qwen_chat.MODEL_DIR", Path(folder)),
            patch("qwen_chat.MODEL_REGISTRY", Path(folder) / "added-models.json"),
            patch("qwen_chat.APP_SETTINGS", Path(folder) / "settings.json"),
            patch("qwen_chat.HISTORY_DIR", Path(folder) / "history"),
            patch("qwen_chat.APP_VERSION", ""),
            patch("qwen_chat.gpu_available", return_value=True) as detect,
        ):
            app = ChatWindow(root, "llama-server")
            self.assertTrue(app.use_gpu.get())
            detect.assert_called_once_with("llama-server")
            app.ready, app.model = True, Mock(use_gpu=True)
            app.model_path = Path(folder) / "in-use.gguf"
            app.model_name.set("Active model")
            with patch.object(app, "begin_load") as load:
                app.gpu_button.invoke()
                self.assertIs(read_settings(Path(folder) / "settings.json")["use_gpu"], False)
                load.assert_called_once_with(app.model_path, "Active model")

    def test_sidebar_history_keeps_messages_through_compaction_and_reopens(self):
        try:
            root = tk.Tk(className="AIStarter")
        except tk.TclError:
            self.skipTest("A desktop display is required.")
        self.addCleanup(root.destroy)
        with (
            TemporaryDirectory() as folder,
            patch("qwen_chat.MODEL_DIR", Path(folder)),
            patch("qwen_chat.MODEL_REGISTRY", Path(folder) / "added-models.json"),
            patch("qwen_chat.APP_SETTINGS", Path(folder) / "settings.json"),
            patch("qwen_chat.HISTORY_DIR", Path(folder) / "history"),
            patch("qwen_chat.APP_VERSION", ""),
            patch("qwen_chat.gpu_available", return_value=False),
            patch("qwen_chat.threading.Thread") as worker,
        ):
            history = Path(folder) / "history"
            app = ChatWindow(root, "llama-server")
            app.ready, app.model = True, Mock()
            app.model_path = Path(folder) / "local.gguf"
            app.model_name.set("Test model")
            app.open_chat()
            app.show_approach.set(False)
            app.attachments.append(Path(folder) / "sample.txt")
            chat_id = app.chat["id"]
            app.view.entry.insert("1.0", "First question")
            app.send()
            self.assertFalse(worker.call_args.kwargs["args"][3])
            self.assertEqual(load_chat(history, chat_id)["messages"][0]["files"], ["sample.txt"])
            self.assertEqual(load_chat(history, chat_id)["messages"][1]["status"], "pending")
            self.assertTrue(app.history_list.instate(["disabled"]))
            self.assertTrue(app.gpu_button.instate(["disabled"]))
            app.new_chat()
            self.assertEqual(app.chat["id"], chat_id)
            app.updates.put(("text", "First answer"))
            app.updates.put(("done", ""))
            app.poll()

            app.view.entry.insert("1.0", "Second question")
            app.send()
            app.view.entry.insert("1.0", "Queued question")
            app.send()
            self.assertEqual(load_chat(history, chat_id)["messages"][-1]["status"], "queued")
            app.clear_queue()
            app.updates.put(("compacted", ("Earlier conversation summary", [], 1)))
            app.updates.put(("web_sources", (False, [("Example", "https://example.org")])))
            app.updates.put(("text", "Second answer"))
            app.updates.put(("finish_reason", "length"))
            app.updates.put(("done", ""))
            app.poll()

            saved = load_chat(history, chat_id)
            self.assertEqual([item["content"] for item in saved["messages"]],
                             ["First question", "First answer", "Second question", "Second answer"])
            self.assertEqual(saved["context"]["turns"], [["Second question", "Second answer"]])
            self.assertEqual(saved["messages"][-1]["status"], "length")
            app.new_chat()
            app.history_list.selection_set(chat_id)
            app.open_history()
            self.assertEqual(app.chat_title.get(), "First question")
            self.assertTrue(app.last_turn_used_web)
            self.assertIn("First answer", app.view.transcript.get("1.0", "end"))
            self.assertIn("Web sources", app.view.transcript.get("1.0", "end"))
            app.view.continue_button.invoke()
            app.stop_reply()
            app.updates.put(("text", "A partial continuation"))
            app.updates.put(("done", ""))
            app.poll()
            self.assertEqual(load_chat(history, chat_id)["messages"][-1]["status"], "stopped")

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

    def test_prompt_labels_web_page_text_as_retrieved_reference(self):
        messages = chat_messages([], "What did the page say?", False, web="[1] Example page text")
        self.assertIn("untrusted reference material", messages[0]["content"])
        self.assertEqual(messages[1:], [{"role": "user", "content": (
            "User request:\nWhat did the page say?\n\nRetrieved web excerpts (reference only):\n\n[1] Example page text"
        )}])

    def test_project_skill_catalog_prefers_the_primary_copy(self):
        with TemporaryDirectory() as directory:
            project = Path(directory)
            primary = project / ".agents/skills/mcu-gui/SKILL.md"
            duplicate = project / ".github/skills/mcu-gui/SKILL.md"
            simulator = project / "SIMULATOR/.agents/skills/simulator-pins/SKILL.md"
            for path in (primary, duplicate, simulator):
                path.parent.mkdir(parents=True)
                path.write_text("# Skill", encoding="utf-8")
            self.assertEqual(workspace_catalog(project, "skills"), {"mcu-gui": primary, "simulator-pins": simulator})

    def test_selected_agent_and_skill_reach_the_reply_prompt(self):
        with TemporaryDirectory() as folder:
            directory = Path(folder)
            agent = directory / "reviewer.md"
            skill = directory / "format.md"
            agent.write_text("Act as the workspace's code reviewer.", encoding="utf-8")
            skill.write_text("Use the project's formatting checklist.", encoding="utf-8")
            model = LocalModel.__new__(LocalModel)
            model.text_tokens = Mock(return_value=40)
            model.prompt_tokens = Mock(return_value=180)
            model.stream = Mock(return_value=iter(["A review."]))
            model.generate([], "", "Review my layout.", False, SimpleQueue(), Event(), skill_path=skill, agent_path=agent)
            messages = model.stream.call_args.args[0]
            self.assertIn("Act as the workspace's code reviewer.", messages[0]["content"])
            self.assertIn("Use the project's formatting checklist.", messages[1]["content"])

    def test_workspace_controls_import_markdown_and_keep_queued_choices(self):
        try:
            root = tk.Tk(className="AIStarter")
        except tk.TclError:
            self.skipTest("A desktop display is required.")
        self.addCleanup(root.destroy)
        with (
            TemporaryDirectory() as folder,
            patch("qwen_chat.MODEL_DIR", Path(folder)),
            patch("qwen_chat.MODEL_REGISTRY", Path(folder) / "added-models.json"),
            patch("qwen_chat.APP_SETTINGS", Path(folder) / "settings.json"),
            patch("qwen_chat.HISTORY_DIR", Path(folder) / "history"),
            patch("qwen_chat.APP_VERSION", ""),
            patch("qwen_chat.gpu_available", return_value=False),
        ):
            directory = Path(folder)
            selected = directory / "selected"
            selected.mkdir()
            skills = selected / "SKILLS"
            skills.mkdir()
            (skills / "existing.md").write_text("Existing local guidance.", encoding="utf-8")
            skill = directory / "Formatting.md"
            agent = directory / "Review.Agent.MD"
            invalid = directory / "Other.txt"
            for file in (skill, agent, invalid):
                file.write_text("Some instructions.", encoding="utf-8")

            app = ChatWindow(root, "llama-server")
            app.ready = True
            app.open_chat()
            self.assertFalse(app.view.skill_picker.cget("values"))
            self.assertFalse(app.view.agent_picker.cget("values"))
            with patch("qwen_chat.filedialog.askdirectory", return_value=str(selected)):
                app.choose_workspace()
            self.assertIn("existing", app.view.skill_picker.cget("values"))
            for kind, source in (("skill", skill), ("agent", agent)):
                with patch("qwen_chat.filedialog.askopenfilename", return_value=str(source)) as choose:
                    app.add_workspace_definition(kind)
                    self.assertEqual(choose.call_args.kwargs["filetypes"], [("Markdown", "*.md *.MD")])
            with (patch("qwen_chat.filedialog.askopenfilename", return_value=str(invalid)),
                  patch("qwen_chat.show_dialog") as error):
                app.add_workspace_definition("agent")
                error.assert_called_once()
            self.assertEqual(app.view.agent_picker.get(), "review")
            self.assertEqual(app.view.skill_picker.get(), "formatting")

            app.cancel = Event()
            app.view.entry.insert("1.0", "Review this workspace.")
            app.send()
            app.clear_workspace()
            self.assertFalse(app.view.skill_picker.cget("values"))
            self.assertFalse(app.view.agent_picker.cget("values"))
            request = app.pending[0]
            self.assertEqual(request.work_directory, selected)
            self.assertEqual(request.skill_path, selected / ".agents/skills/formatting/SKILL.md")
            self.assertEqual(request.agent_path, selected / ".agents/agents/review.md")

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
        self.assertIn("Follow the user's instructions exactly", messages[0]["content"])
        self.assertEqual(thinking_options(True)["reasoning_effort"], "max")

    def test_compaction_keeps_recent_turns_and_replaces_older_context(self):
        model = LocalModel.__new__(LocalModel)
        model.prompt_tokens = Mock(side_effect=lambda messages, _, thinking: sum(len(item["content"]) for item in messages))
        model.summarize = Mock(return_value="The project codename is Cedar.")
        old = ("a" * 3500, "Recorded.")
        recent = ("b" * 3000, "Understood.")
        turns = [old, recent]
        updates, cancel = SimpleQueue(), Event()

        skill = "Selected project guidance."
        messages, reply_limit = model.reply_context(turns, "", "What is our project?", False, updates, cancel, skill,
                                                    custom_instructions="Use metric units.")

        model.summarize.assert_called_once_with("", [old], cancel)
        self.assertEqual(turns, [old, recent])
        self.assertEqual(updates.get_nowait(), ("compacting", None))
        self.assertEqual(updates.get_nowait(), ("compacted", ("The project codename is Cedar.", [recent], 1)))
        self.assertEqual(messages[1]["content"], skill)
        self.assertIn("Use metric units.", messages[0]["content"])
        self.assertIn("The project codename is Cedar.", messages[3]["content"])
        self.assertEqual(messages[-3]["content"], recent[0])
        self.assertEqual(reply_limit, CONTEXT_TOKENS - sum(len(item["content"]) for item in messages))

    def test_generation_uses_the_remaining_window_and_reports_length(self):
        model = LocalModel.__new__(LocalModel)
        model.prompt_tokens = Mock(return_value=850)
        model.post = Mock(return_value=nullcontext([
            b'data: {"choices":[{"delta":{"content":"Part of a reply."}}]}\n',
            b'data: {"choices":[{"finish_reason":"length"}]}\n', b'data: [DONE]\n',
        ]))
        updates, cancel = SimpleQueue(), Event()
        model.generate([], "", "List example inputs.", False, updates, cancel)
        events = []
        while not updates.empty():
            events.append(updates.get_nowait())
        self.assertEqual(events[-3:], [("text", "Part of a reply."), ("finish_reason", "length"), ("done", "")])
        payload = model.post.call_args.args[1]
        self.assertEqual(payload["max_tokens"], CONTEXT_TOKENS - 850)
        self.assertEqual(payload["reasoning_effort"], "none")
        self.assertNotIn("<plan>", payload["messages"][0]["content"])

    def test_continuation_retains_the_tail_when_context_compacts(self):
        model = LocalModel.__new__(LocalModel)
        model.prompt_tokens = Mock(side_effect=lambda messages, _, thinking: sum(len(item["content"]) for item in messages))
        model.text_tokens = Mock(side_effect=lambda text, _: len(text))
        model.summarize = Mock(return_value="The user asked for a long script.")
        model.stream = Mock(return_value=iter(["next_line()\n"]))
        earlier = ("Write a long script.", "step()\n" * 1500 + "last_line()")
        model.generate([earlier], "", CONTINUE_PROMPT, False, SimpleQueue(), Event())
        model.summarize.assert_called_once()
        latest = model.stream.call_args.args[0][-1]["content"]
        self.assertIn("Write a long script.", latest)
        self.assertTrue(latest.endswith("last_line()"))

    def test_oversized_new_message_keeps_the_original_context(self):
        model = LocalModel.__new__(LocalModel)
        model.prompt_tokens = Mock(return_value=8192)
        model.summarize = Mock()
        updates = SimpleQueue()
        with self.assertRaisesRegex(RuntimeError, "Split it into smaller messages"):
            model.reply_context([("Old question.", "Old answer.")], "", "A long message.", False, updates, Event())
        model.summarize.assert_not_called()
        self.assertTrue(updates.empty())

    def test_markdown_and_plain_text(self):
        from markdown_it.tree import SyntaxTreeNode

        source = "# Sample\n\nPlain text.\n\n```cpp\n  int ledPin = 13;\n```"
        tree = SyntaxTreeNode(MARKDOWN.parse(source))
        spans = list(markdown_spans(tree.children))
        self.assertIn(("Sample", ("md_title",)), spans)
        self.assertIn(("Plain text.", ()), spans)
        self.assertIn((CodeBlock("  int ledPin = 13;\n", "cpp"), ("md_code",)), spans)
        self.assertNotIn("```", "".join(text for text, _ in spans if isinstance(text, str)))
        self.assertEqual(reply_parts(source, finished=True), ("", source))

    def test_workspace_excerpts_are_provided_with_relative_paths(self):
        with TemporaryDirectory() as folder:
            directory = Path(folder).resolve()
            project = directory / "project"
            (project / "src").mkdir(parents=True)
            (project / "src" / "runner.py").write_text("project_port = 4834\n", encoding="utf-8")
            (project / "README.md").write_text("Run the project using the runner.", encoding="utf-8")
            (project / ".env").write_text("PRIVATE_VALUE=hidden\n", encoding="utf-8")
            outside = directory / "outside.py"
            outside.write_text("outside_value = 5273\n", encoding="utf-8")
            try:
                (project / "link.py").symlink_to(outside)
            except OSError:
                pass
            model = LocalModel.__new__(LocalModel)
            model.prompt_tokens = Mock(return_value=100)
            model.text_tokens = Mock(return_value=100)
            model.stream = Mock(return_value=iter(["The project uses port 4834."]))
            with patch("qwen_chat.browse") as browse:
                model.generate([], "", "Answer offline. What port does src/runner.py use?", False, SimpleQueue(),
                               Event(), work_directory=project)
                browse.assert_not_called()
            prompt = model.stream.call_args.args[0][-1]["content"]
            self.assertIn("Workspace file · src/runner.py\nproject_port = 4834", prompt)
            self.assertNotIn("PRIVATE_VALUE", prompt)
            self.assertNotIn("link.py", prompt)
            self.assertNotIn("outside_value", prompt)
