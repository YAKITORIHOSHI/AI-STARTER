import unittest
from queue import SimpleQueue
from threading import Event
from unittest.mock import Mock, patch

from chat_routing import Research, candidate_skills, choose_route, needs_web
from qwen_chat import LocalModel
from web_browser import SearchHit, WebPage, topic_match


class ChatRoutingTest(unittest.TestCase):
    def test_web_gate_defaults_off_and_requires_a_clear_signal(self):
        page = WebPage("https://example.org", "Example", "Text")
        research = Research("Example", "Example", (page,))
        cases = (
            ("Hey", None), ("Hey claude", None), ("heyy", None), ("yo", None), ("kumusta", None),
            ("Can you browse the internet now?", None), ("I though you can browse the internet?", None),
            ("how are you?", None), ("ok thanks then", None), ("ok now what", None), ("what is 2+2", None),
            ("write a python hello world", None), ("read current directory in Java", None),
            ("How do I format today's date in Python?", None), ("Write a script to show the weather", None),
            ("Write some JavaScript that shows the current time", None),
            ("Write a function to search for files in the current directory", None),
            ("Explain this:\n```python\nprint('latest weather')\n```", None),
            ("Explain this:\n~~~text\nSearch for today's news", None),
            ("Explain the string `https://example.org/latest`", None),
            ("https://example.org/latest", None),
            ("Keep it short, but search for ESP32-S3 pinout", "explicit"),
            ("Please google the ESP32-S3 pinout", "explicit"),
            ("I think you should google the ESP32-S3 pinout", "explicit"),
            ("Write a sketch, then search for compatible ESP32-S3 boards", "explicit"),
            ("Could you look it up for me?", "explicit"), ("Can you check online for that?", "explicit"),
            ("Search ESP32-S3 pinout", "explicit"),
            ("latest Kotlin version", "fresh"), ("Show me the latest Kotlin version", "fresh"),
            ("Will it rain tomorrow in Manila?", "fresh"),
            ("https://example.org — summarize this", "link"), ("Read https://example.org", "link"),
            ("source?", "follow_up"), ("tell me more", "follow_up"),
            ("Without web search, what is the latest Kotlin version?", None),
            ("Don't search. What is the latest Kotlin version?", None),
            ("Don't use online search. Tell me the latest news.", None),
            ("Without searching, tell me today's weather", None),
            ("No web. Search for Arduino", None),
            ("Search my workspace for the latest file", None),
            ("Search for settings in src/runner.py", None), ("Search workspace for Widget", None),
            ("Search in ./internal-files for today's report", None),
            ("Search the web for token=private", None),
            ("Search the attached files for C++", None),
            ("Explain `search the web`", None),
            ("Search https://example.org", "link"),
            ("Don't browse. Read https://example.org", None), ("Reply offline. Look it up.", None),
        )
        for question, expected in cases:
            with self.subTest(question=question):
                self.assertEqual(needs_web(question, research, True), expected)
        self.assertIsNone(needs_web("source?", research, False))
        self.assertIsNone(needs_web("tell me more", Research(), False))

    def test_search_preserves_the_requested_target_and_ignores_planner_drift(self):
        research = Research("Earlier subject", "Earlier subject")
        for question, expected in (
            ("Hey can u search ESP32-S3 pinout?", "ESP32-S3 pinout"),
            ("Search: Arduino UNO R4", "Arduino UNO R4"),
            ("Please find the official docs for PySide6", "official PySide6"),
            ("Search for `ESP32-S3`", "ESP32-S3"),
            ("Search for `Arduino UNO R4`", "Arduino UNO R4"),
            ("Find me information about Arduino UNO R4 online", "Arduino UNO R4"),
            ("Can you look Raspberry Pi 5 up?", "Raspberry Pi 5"),
            ("Browse for Raspberry Pi 5 in 3 bullet points", "Raspberry Pi 5"),
            ("Look up C++ and C#", "C++ C#"),
            ("Write a script, then search Raspberry Pi 5. Answer in one line.", "Raspberry Pi 5"),
            ("Search for Arduino UNO R4 and its specs", "Arduino UNO R4 specs"),
            ("Search for Kotlin 2.5.0.\n```\npassword=secret\n```", "Kotlin 2.5.0"),
        ):
            with self.subTest(question=question):
                reason = needs_web(question, research, False)
                route = choose_route({"query": "Arduino UNO R3"}, {}, question, research, reason)
                self.assertEqual((route.action, route.topic, route.query), ("search", expected, expected))

    def test_contextual_lookups_keep_the_subject_and_do_not_send_local_prompts(self):
        research = Research("Arduino UNO R4", "Arduino UNO R4")
        self.assertEqual(needs_web("Try again", research, False), "retry")
        self.assertIsNone(needs_web("Try again", Research(), False))
        self.assertEqual(choose_route({}, {}, "What's its price?", research, "fresh").query, "Arduino UNO R4 price")
        route = choose_route({}, {}, "search it", Research(), "explicit", previous_question="Search my files for secrets")
        self.assertEqual(route.action, "none")
        route = choose_route({"query": "Java stable version"}, {}, "Latest stable Kotlin version? Answer briefly.",
                             Research(), "fresh")
        self.assertEqual(route.query, "Latest stable Kotlin version")

    def test_compact_board_query_uses_family_docs_when_the_exact_board_is_unknown(self):
        question = "Can you search the full specs of an ESP32S3-OCTAL with 44pins?"
        old = "full specs ESP32S3-OCTAL 44pins"
        topic = "full specs ESP32-S3-OCTAL 44 pin"
        self.assertEqual(choose_route({}, {}, "Try again", Research(old, old), "retry").topic, topic)
        self.assertTrue(topic_match(topic, "ESP32 S3 Octal 44-pin", "https://example.org/", "Board specs"))
        self.assertFalse(topic_match(topic, "ESP32-S3 Octal 38-pin", "https://example.org/", "Board specs"))
        self.assertFalse(topic_match(topic, "ESP32-S3 Pinout", "https://example.org/", "Octal variants and 44 pins"))
        page = WebPage("https://www.espressif.com/en/products/socs/esp32-s3/", "ESP32-S3", "Family overview")
        model = LocalModel.__new__(LocalModel)
        model.text_tokens = Mock(return_value=12)
        model.prompt_tokens = Mock(return_value=160)
        model.stream = Mock(return_value=iter(["Family facts [1]."]))
        updates = SimpleQueue()

        def search(phrase, domain, *_args, **_kwargs):
            return [SearchHit(page.url, page.title)] if domain == "espressif.com" and phrase == "ESP32-S3" else []

        with (
            patch("web_browser.WEB_AVAILABLE", False),
            patch("web_browser.search_results", side_effect=search) as provider,
            patch("web_browser.read_page", return_value=page),
        ):
            model.generate([], "", question, True, updates, Event())
        self.assertEqual(provider.call_args_list[0].args[0], "ESP32-S3 OCTAL 44 pin")
        events = list(iter(updates.get_nowait, ("done", "")))
        self.assertIn(("web_sources", (False, [(page.title, page.url)])), events)
        self.assertTrue(any(k == "notice" and "unverified" in v for k, v in events))
        self.assertIn(page.text, model.stream.call_args.args[0][-1]["content"])

    def test_reopened_chat_reads_saved_links_before_reusing_evidence(self):
        url = "https://example.org/kotlin"
        saved = Research("Kotlin", "Kotlin docs", (WebPage(url, "Kotlin", ""),))
        page = WebPage(url, "Kotlin", "Retrieved evidence")
        model = LocalModel.__new__(LocalModel)
        model.text_tokens = Mock(return_value=10)
        model.prompt_tokens = Mock(return_value=100)
        model.stream = Mock(return_value=iter(["Answer [1]."]))
        updates, cancel = SimpleQueue(), Event()
        with patch("qwen_chat.browse", return_value=[page]) as browse:
            model.generate([], "", "Tell me more", False, updates, cancel, research=saved, last_turn_used_web=True)
        browse.assert_called_once_with(cancel, urls=(url,), topic="Kotlin")
        self.assertIn(page.text, model.stream.call_args.args[0][-1]["content"])
        self.assertIn(("research", Research(saved.topic, saved.query, (page,))), list(iter(updates.get_nowait, ("done", ""))))

    def test_explicit_retry_has_a_subject_even_after_an_offline_turn(self):
        route = choose_route({}, {}, "search it", Research(), "explicit", previous_question="Arduino UNO R4 specs")
        self.assertEqual((route.action, route.query), ("search", "Arduino UNO R4 specs"))

    def test_correction_rejects_a_different_search_subject(self):
        wrong = {"action": "none", "topic": "It film", "query": "It movie"}
        route = choose_route(wrong, {}, "Search for Arduino UNO R4", Research(), "explicit")
        self.assertEqual((route.action, route.topic, route.query), ("search", "Arduino UNO R4", "Arduino UNO R4"))

    def test_capability_preamble_preserves_actual_lookup_request(self):
        question = "Can you browse the internet now? Can you search for full specs of ESP32-DevKitC-V1"
        research = Research()
        reason = needs_web(question, research, False)
        route = choose_route({}, {}, question, research, reason)
        self.assertEqual((route.action, route.topic, route.query),
                         ("search", "full specs ESP32-DevKitC-V1", "full specs ESP32-DevKitC-V1"))

    def test_misspelled_lookup_still_runs_a_search(self):
        question = "Can you seach the specs for ESP32-DevKitC-V1"
        research = Research()
        reason = needs_web(question, research, False)
        route = choose_route({}, {}, question, research, reason)
        self.assertEqual((reason, route.action, route.query), ("explicit", "search", "specs ESP32-DevKitC-V1"))
        self.assertIsNone(needs_web("Don't seach online for ESP32-DevKitC-V1", research, False))

    def test_skill_route_is_limited_to_candidates_and_web_permission(self):
        catalog = {
            "serial-monitor-output": "Serial Monitor tags and global log names in MCU Flasher",
            "simulator-boards": "Boards and GPIO in the MCU Simulator",
        }
        question = "In MCU Flasher, how do I put a Status tag in every Serial Monitor log?"
        candidates = candidate_skills(catalog, question, [])
        self.assertEqual(next(iter(candidates)), "serial-monitor-output")
        proposed = {"skill": "serial-monitor-output", "action": "search", "query": "some query"}
        route = choose_route(proposed, candidates, question, Research(), None)
        self.assertEqual((route.skill, route.action), ("serial-monitor-output", "none"))

    def test_off_topic_pages_and_search_portals_are_filtered(self):
        topic = "Arduino UNO R4"
        self.assertFalse(topic_match(topic, "Bing search", "https://www.bing.com/", topic))
        self.assertFalse(topic_match(topic, "It (2017 film)", "https://en.wikipedia.org/wiki/It", "Information about It."))
        self.assertTrue(topic_match(topic, "UNO R4 Minima", "https://docs.arduino.cc/hardware/uno-r4-minima/", "RA4M1"))
        self.assertFalse(topic_match("ESP32-S3 pinout", "NodeMCU-32S pinout", "https://example.org/nodemcu-32s/",
                                     "Other boards: ESP32-S3"))
        self.assertTrue(topic_match("ESP32-S3 pinout", "ESP32S3 pinout", "https://example.org", "Board pins"))
        for topic, wrong in (("Arduino UNO R4", "Arduino UNO R3"), ("Raspberry Pi 5", "Raspberry Pi 4"),
                             ("Python 3.13", "Python 3.12"), ("Kotlin stable version", "Java stable version")):
            with self.subTest(topic=topic):
                self.assertFalse(topic_match(topic, wrong, "https://example.org", wrong))

    def test_followups_use_verified_pages_without_another_lookup(self):
        page = WebPage("https://docs.arduino.cc/hardware/uno-r4-minima/", "UNO R4 Minima", "RA4M1")
        research = Research("Arduino UNO R4", "Arduino UNO R4 specifications", (page,))
        model = LocalModel.__new__(LocalModel)
        model.plan_route = Mock(side_effect=AssertionError("No new routing request is needed"))
        model.web_reference = Mock(return_value="Arduino specifications")
        model.reply_context = Mock(return_value=([], 20))
        model.stream = Mock(side_effect=lambda *args, **kwargs: iter(["See [1]."]))
        with patch("qwen_chat.browse", side_effect=AssertionError("No new search is needed")):
            for question in ("Source?", "Tell me more"):
                with self.subTest(question=question):
                    queue = SimpleQueue()
                    model.generate([], "", question, False, queue, Event(), research=research, last_turn_used_web=True)
                    self.assertEqual(queue.get_nowait(), ("research", research))
                    self.assertEqual(queue.get_nowait(), ("web_sources", (True, [(page.title, page.url)])))
                    if question == "Source?":
                        self.assertEqual(queue.get_nowait(), ("text", f"1. <{page.url}>"))
                        model.stream.assert_not_called()
                    else:
                        self.assertEqual(queue.get_nowait(), ("browsing", "Checking context"))
                        self.assertEqual(queue.get_nowait(), ("browsing", ""))
                        self.assertEqual(queue.get_nowait(), ("text", "See [1]."))
                    self.assertEqual(queue.get_nowait(), ("done", ""))

    def test_comparison_followup_retries_an_unsuccessful_search(self):
        research = Research("ESP32-DevKitC-V1 ESP32-DevKitC-V4", "ESP32-DevKitC-V1 ESP32-DevKitC-V4")
        question = "Could you provide the full specs side to side comparison?"
        reason = needs_web(question, research, False)
        route = choose_route({}, {}, question, research, reason)
        self.assertEqual((reason, route.action, route.query), ("retry", "search", research.query))
        self.assertIsNone(needs_web("thanks", research, False))

    def test_on_the_internet_repeats_the_lookup_when_the_prior_search_found_a_source(self):
        found = WebPage("https://example.org/esp32-devkitc-v4", "ESP32-DevKitC V4", "V4 documentation")
        topic = "ESP32-DevKitC-V1 ESP32-DevKitC-V4"
        research = Research(topic, topic, (found,))
        question = "On the internet"
        reason = needs_web(question, research, True)
        route = choose_route({}, {}, question, research, reason)
        self.assertEqual((reason, route.action, route.query), ("retry", "search", topic))
        self.assertEqual(choose_route({}, {}, question, Research(), "explicit").action, "none")

    def test_failed_lookup_reports_the_actual_attempt_without_inventing_an_answer(self):
        model = LocalModel.__new__(LocalModel)
        model.plan_route = Mock(return_value={})
        model.stream = Mock()
        updates = SimpleQueue()
        with patch("qwen_chat.browse", side_effect=RuntimeError("no results")):
            model.generate([], "", "Search for ESP32-S3 pinout", False, updates, Event())
        events = list(iter(updates.get_nowait, ("done", "")))
        model.stream.assert_not_called()
        self.assertIn(("research", Research("ESP32-S3 pinout", "ESP32-S3 pinout")), events)
        self.assertIn("I searched for **ESP32-S3 pinout**", next(text for event, text in events if event == "text"))

    def test_web_capability_question_describes_the_app_without_starting_a_search(self):
        model = LocalModel.__new__(LocalModel)
        research = Research("ESP32-DevKitC-V1", "ESP32-DevKitC-V1")
        with patch("qwen_chat.browse") as browse:
            for question in ("Can you search the internet?", "Can you browse the internet now?",
                             "I though you can browse the internet?", "I thought you could browse the web!"):
                with self.subTest(question=question):
                    updates = SimpleQueue()
                    model.generate([], "", question, False, updates, Event(), research=research)
                    event, answer = updates.get_nowait()
                    self.assertEqual(event, "text")
                    self.assertIn("**AI Starter can search the public web", answer)
                    self.assertEqual(updates.get_nowait(), ("done", ""))
        browse.assert_not_called()

    def test_partial_version_comparison_lists_unverified_model_before_generating(self):
        found = WebPage("https://example.org/esp32-devkitc-v4", "ESP32-DevKitC V4", "V4 documentation")
        model = LocalModel.__new__(LocalModel)
        model.plan_route = Mock(return_value={})
        model.stream = Mock()
        updates = SimpleQueue()
        with patch("qwen_chat.browse", return_value=[found]):
            model.generate([], "", "Search ESP32-DevKitC-V1 vs ESP32-DevKitC-V4", False, updates, Event())
        events = list(iter(updates.get_nowait, ("done", "")))
        answer = next(value for event, value in events if event == "text")
        model.stream.assert_not_called()
        self.assertIn(("web_sources", (False, [(found.title, found.url)])), events)
        self.assertIn("| ESP32-DevKitC-V1 | Unverified |", answer)
        self.assertIn("| ESP32-DevKitC-V4 | [1] |", answer)

    def test_prompt_controls_automatic_browsing(self):
        page = WebPage("https://example.org/forecast", "Manila forecast", "Rain expected.")
        model = LocalModel.__new__(LocalModel)
        model.web_reference = Mock(return_value="Manila forecast")
        model.reply_context = Mock(return_value=([], 20))
        model.stream = Mock(side_effect=lambda *args, **kwargs: iter(["A reply."]))
        cases = (
            ("Hey", {}, False, None),
            ("Explain this string in my code: 'https://example.org'", {"action": "open"}, False, None),
            ("Write a Python hello world", {"action": "search"}, False, None),
            ("Without web search, explain how weather forecasts work.", {}, False, None),
            ("Summarize https://example.org/forecast", {}, False, {"urls": (page.url,)}),
            ("Will it rain tomorrow in Manila?", {"action": "none", "query": "Manila weather tomorrow"}, True,
             {"query": "Manila weather tomorrow", "topic": "rain tomorrow Manila"}),
            ("Search for ESP32-S3 pinout", {}, False, {"query": "ESP32-S3 pinout", "topic": "ESP32-S3 pinout"}),
        )
        for question, proposed, routed, expected in cases:
            with self.subTest(question=question), patch("qwen_chat.browse", return_value=[page]) as browse:
                model.plan_route = Mock(return_value=proposed)
                updates, cancel = SimpleQueue(), Event()
                model.generate([], "", question, True, updates, cancel, research=Research("Earlier topic"))
                self.assertEqual(model.plan_route.called, routed)
                if expected is None:
                    browse.assert_not_called()
                else:
                    browse.assert_called_once_with(cancel, **expected)
                if question == "Hey":
                    self.assertFalse(model.stream.call_args.args[-1])
