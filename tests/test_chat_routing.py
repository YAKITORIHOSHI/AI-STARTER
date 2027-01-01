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
                    self.assertEqual(queue.get_nowait(), ("web_sources", (True, [(page.title, page.url)])))
                    self.assertEqual(queue.get_nowait(), ("browsing", "Checking context"))
                    self.assertEqual(queue.get_nowait(), ("browsing", ""))
                    self.assertEqual(queue.get_nowait(), ("text", "See [1]."))
                    self.assertEqual(queue.get_nowait(), ("done", ""))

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
