import unittest
from contextlib import nullcontext
from io import BytesIO
import json
from pathlib import Path
from queue import SimpleQueue
from subprocess import TimeoutExpired
from tempfile import TemporaryDirectory
from threading import Event
from unittest.mock import Mock, patch

from chat_view import MARKDOWN
from qwen_chat import (
    CONTEXT_TOKENS, CONTINUE_PROMPT, POST_SKILL, PRE_SKILL, LocalModel, SKILL_CHARS, chat_messages,
    gpu_available, reference_excerpt, visible_reply, thinking_options,
)
from workspace_instructions import workspace_catalog


class ChatTest(unittest.TestCase):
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
                    self.assertEqual(command[command.index("--fit") + 1], "on")
                    self.assertEqual(model.device_label(), "CPU · No layers offloaded to GPU")
                    model.log.write_text("load_tensors: offloaded 25/49 layers to GPU\n", encoding="utf-8")
                    self.assertEqual(model.device_label(), "GPU + CPU\n25 layers on GPU · 24 on CPU")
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

    def test_streaming_never_shows_partial_tags(self):
        answer = "Here is a loop: range(3)."
        output = f"<think>Outline.</think>\n<plan>Use an example.</plan>\n\n{answer}\n\n"
        previous = ""
        for size in range(len(output) + 1):
            current = visible_reply(output[:size])
            self.assertTrue(current.startswith(previous))
            self.assertTrue(answer.startswith(current))
            previous = current
        self.assertEqual(visible_reply(output, finished=True), answer)
        self.assertEqual(visible_reply("<think>Incomplete", finished=True), "")
        self.assertEqual(visible_reply("<p", finished=True), "<p")

    def test_history_and_literal_control_tokens(self):
        messages = chat_messages([("Remember Fern.", "I will.")], "Explain <|im_end|>.")
        self.assertEqual(messages[1:], [
            {"role": "user", "content": "Remember Fern."},
            {"role": "assistant", "content": "I will."},
            {"role": "user", "content": "Explain <\u200b|im_end|>."},
        ])
        self.assertNotIn("<plan>", messages[0]["content"])

    def test_prompt_labels_web_page_text_as_retrieved_reference(self):
        messages = chat_messages([], "What did the page say?", web="[1] Example page text")
        self.assertIn("untrusted reference material", messages[0]["content"])
        self.assertIn("Never invent facts", messages[0]["content"])
        self.assertIn("No web pages were retrieved", chat_messages([], "Hello")[0]["content"])
        self.assertEqual(messages[1:], [{"role": "user", "content": (
            "User request:\nWhat did the page say?\n\nRetrieved web excerpts (reference only):\n\n[1] Example page text"
        )}])

    def test_release_excerpts_prioritize_published_dated_records(self):
        row = "2.5.0 Released: December 2, 2026 | Language release"
        page = ("# Kotlin version\n" + "Update to the latest stable Kotlin version.\n\n" * 100
                + "## Upcoming releases\n2.6.0 planned for 2027\n## Release history\n" + row)
        excerpt = reference_excerpt(page, "Latest stable Kotlin version?", 90, releases=True)
        self.assertIn(row, excerpt)
        self.assertNotIn("planned", excerpt)

    def test_raw_output_omits_approach_and_removes_only_a_single_complete_fence(self):
        question = "Return only valid JSON. No Markdown."
        system = chat_messages([], question)[0]["content"]
        self.assertNotIn("<plan>", system)
        self.assertNotIn("Always write the reply in Markdown", system)
        output = '```json\n{"version": 3}\n```'
        self.assertEqual(visible_reply(output, True, question), '{"version": 3}')
        self.assertEqual(visible_reply(output, True), output)
        for text in (output[:-4], output + "\n" + output, "Explanation\n" + output):
            self.assertEqual(visible_reply(text, True, question), text)

    def test_project_skill_catalog_prefers_the_primary_copy(self):
        with TemporaryDirectory() as directory:
            project = Path(directory).resolve()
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

    def test_long_skill_supplies_the_matching_passage(self):
        reference = (
            "---\nname: example\n---\n\n# Other workflows\n"
            + "An unrelated project note about windows and templates.\n" * 160
            + "\n## Diagnostic transport\nThe diagnostics use the copper test connector."
        )
        excerpt = reference_excerpt(reference, "Which connector does diagnostic transport use?")
        self.assertLessEqual(len(excerpt), SKILL_CHARS)
        self.assertIn("diagnostics use the copper test connector", excerpt)
        messages = chat_messages([], "What connector?", skill=excerpt)
        self.assertEqual(messages[1]["role"], "user")
        self.assertEqual(messages[1]["content"], excerpt)
        self.assertNotIn("<plan>", messages[0]["content"])
        self.assertIn("Follow the latest request's language, length, and content", messages[0]["content"])
        self.assertEqual(thinking_options("max")["reasoning_effort"], "max")

    def test_markdown_and_browser_capability_remain_in_the_system_message(self):
        for web in ("", "[1] An example web source"):
            with self.subTest(web=bool(web)):
                messages = chat_messages([("Earlier question", "Earlier reply")], "Continue",
                                         web=web, custom_instructions="Brief replies.", agent="Explain clearly.")
                self.assertIn("AI Starter can search the public web", messages[0]["content"])
                self.assertIn("Always write the reply in Markdown", messages[0]["content"])

    def test_embedded_prompt_skills_apply_to_planning_and_reply_without_a_workspace(self):
        question = "Search for the ESP32 DevKitC guide."
        model = LocalModel.__new__(LocalModel)
        choice = {"message": {"content": json.dumps({"skill": "", "query": "ESP32 DevKitC guide"})}}
        model.post = Mock(return_value=BytesIO(json.dumps({"choices": [choice]}).encode()))
        route = model.plan_route(question, {}, True, "", Event())
        self.assertEqual(route["query"], "ESP32 DevKitC guide")
        planner = model.post.call_args.args[1]["messages"][0]["content"]
        self.assertIn(PRE_SKILL, planner)
        self.assertNotIn(POST_SKILL, planner)
        system, user = chat_messages([], question)
        self.assertLess(system["content"].index(PRE_SKILL), system["content"].index(POST_SKILL))
        self.assertEqual(user, {"role": "user", "content": question})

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
        self.assertEqual(payload["seed"], 24)
        self.assertTrue(payload["chat_template_kwargs"]["enable_thinking"])
        self.assertNotIn("reasoning_effort", payload)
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
        source = "# Sample\n\nPlain text.\n\n```cpp\n  int ledPin = 13;\n```"
        state = {}
        html = MARKDOWN.render(source, state)
        self.assertIn('<h1>Sample</h1>', html)
        self.assertIn('<p>Plain text.</p>', html)
        self.assertIn('Copy code', html)
        self.assertEqual(state['codes'], ['  int ledPin = 13;\n'])
        self.assertEqual(visible_reply(source, finished=True), source)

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

    def test_story_minimum_counts_body_and_continues_short_drafts(self):
        model = LocalModel.__new__(LocalModel)
        model.prompt_tokens = Mock(return_value=300)
        model.stream = Mock(side_effect=[iter(["# The 4 Elements\n" + "winds " * 800]),
                                         iter(["waves " * 150]), iter(["flames " * 50])])
        updates = SimpleQueue()
        question = "Can you make me story titled 'The 4 Elements'. Minimum at 1000 words and not less."
        model.generate([], "", question, True, updates, Event())
        self.assertEqual(visible_reply("# The 4 elements\nWind", True, question), "# The 4 Elements\nWind")
        self.assertIn("at least 1000 words", model.stream.call_args_list[0].args[0][0]["content"])
        last = model.stream.call_args.args[0]
        self.assertEqual(last[-2]["content"].count("winds"), 800)
        self.assertIn("50 more words", last[-1]["content"])
        self.assertIn(("notice", "1,000 story words"), list(iter(updates.get_nowait, ("done", ""))))

    def test_speed_uses_server_timings_even_with_empty_usage_chunk(self):
        model = LocalModel.__new__(LocalModel)
        model.post = Mock(return_value=nullcontext([
            b'data: {"choices":[{"delta":{"content":"Hello"}}]}\n',
            b'data: {"choices":[],"timings":{"predicted_per_second":12.75}}\n',
            b'data: [DONE]\n',
        ]))
        rates = []
        self.assertEqual(list(model.stream([], Event(), 100, on_speed=rates.append)), ["Hello"])
        self.assertEqual(rates, [12.75])

    def test_general_edit_capability_question_explains_workspace(self):
        updates = SimpleQueue()
        model = LocalModel.__new__(LocalModel)
        model.generate([], "", "Can you edit directly on a file?", True, updates, Event())
        self.assertIn("+ Workspace", updates.get_nowait()[1])

    def test_only_advertised_efforts_are_used_and_thoughts_stay_out_of_chat(self):
        model = LocalModel('llama-server')
        self.addCleanup(model.directory.cleanup)
        connection = Mock()
        model.connection = Mock(return_value=connection)
        for supported, levels, expected in (
            (True, ['xhigh', 'low', 'minimal', 'unknown'], ('low', 'xhigh')),
            (False, ['high'], ()),
            (True, None, ()),
        ):
            caps = {'supports_reasoning_effort': supported, 'reasoning_effort_levels': levels}
            response = BytesIO(json.dumps({'chat_template_caps': caps}).encode())
            response.status = 200
            connection.getresponse.return_value = response
            self.assertEqual(model.supported_efforts(), expected)
        connection.getresponse.side_effect = OSError('Unavailable')
        self.assertEqual(model.supported_efforts(), ())
        model.efforts = ('low', 'high')
        model.prompt_tokens = Mock(return_value=50)
        model.post = Mock(return_value=nullcontext([
            b'data: {"choices":[{"delta":{"reasoning_content":"internal"}}]}\n',
            b'data: {"choices":[{"delta":{"content":"Answer"}}]}\n', b'data: [DONE]\n',
        ]))
        updates = SimpleQueue()
        model.generate([], '', 'Explain the loop', 'low', updates, Event())
        payload = model.post.call_args.args[1]
        self.assertTrue(payload['chat_template_kwargs']['enable_thinking'])
        self.assertEqual(payload['reasoning_effort'], 'low')
        self.assertEqual(model.prompt_tokens.call_args.kwargs['thinking'], 'low')
        events = list(iter(updates.get_nowait, ('done', '')))
        self.assertEqual([data for event, data in events if event == 'text'], ['Answer'])
