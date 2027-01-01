import unittest
from queue import SimpleQueue
from threading import Event
from unittest.mock import Mock, patch

from chat_routing import Research, candidate_skills, choose_route, needs_web
from qwen_chat import LocalModel
from web_browser import WebPage, topic_match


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
            ("Don't browse. Read https://example.org", None), ("Reply offline. Look it up.", None),
        )
        for question, expected in cases:
            with self.subTest(question=question):
                self.assertEqual(needs_web(question, research, True), expected)
        self.assertIsNone(needs_web("source?", research, False))
        self.assertIsNone(needs_web("tell me more", Research(), False))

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

    def test_followups_use_verified_pages_without_another_lookup(self):
        page = WebPage("https://docs.arduino.cc/hardware/uno-r4-minima/", "UNO R4 Minima", "RA4M1")
        research = Research("Arduino UNO R4", "Arduino UNO R4 specifications", (page,))
        model = LocalModel.__new__(LocalModel)
        model.plan_route = Mock(side_effect=AssertionError("No new routing request is needed"))
        model.web_reference = Mock(return_value="Arduino specifications")
        model.reply_context = Mock(return_value=([], 20))
        model.stream = Mock(side_effect=lambda *args, **kwargs: iter(["See [1]."]))
        with (
            patch("qwen_chat.WEB_AVAILABLE", True),
            patch("qwen_chat.browse", side_effect=AssertionError("No new search is needed")),
        ):
            for question in ("Source?", "Tell me more"):
                with self.subTest(question=question):
                    queue = SimpleQueue()
                    model.generate([], "", question, False, queue, Event(), research=research, last_turn_used_web=True)
                    self.assertEqual(queue.get_nowait(), ("research", research))
                    self.assertEqual(queue.get_nowait(), ("web_sources", (True, [(page.title, page.url)])))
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
            ("Search for ESP32-S3 pinout", {}, True, {"query": "ESP32-S3 pinout", "topic": "ESP32-S3 pinout"}),
        )
        with patch("qwen_chat.WEB_AVAILABLE", True):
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
