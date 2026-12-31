import unittest
from queue import SimpleQueue
from threading import Event
from unittest.mock import Mock, patch

from chat_routing import Research, candidate_skills, choose_route
from qwen_chat import LocalModel
from web_browser import WebPage, topic_match


class ChatRoutingTest(unittest.TestCase):
    def test_vague_follow_up_reuses_verified_sources(self):
        page = WebPage("https://docs.arduino.cc/hardware/uno-r4-wifi/", "UNO R4 WiFi", "Arduino board specs")
        research = Research("Arduino UNO R4", "Arduino UNO R4 specifications", (page,))
        wrong = {"action": "search", "topic": "Microsoft Word", "query": "Word instructions"}
        route = choose_route(wrong, {}, "ok now what", research, True)
        self.assertEqual((route.action, route.topic), ("reuse", "Arduino UNO R4"))

    def test_failed_lookup_retries_the_original_topic(self):
        research = Research("Arduino UNO R4", "Arduino UNO R4 specifications")
        wrong = {"action": "search", "topic": "YouTube", "query": "YouTube help"}
        route = choose_route(wrong, {}, "WHAT DO YOU MEAN NONE?", research, True)
        self.assertEqual((route.action, route.topic, route.query), ("search", research.topic, research.query))

    def test_correction_rejects_a_different_search_subject(self):
        wrong = {"action": "search", "topic": "It film", "query": "It movie", "domain": "imdb.com"}
        route = choose_route(wrong, {}, "It's Arduino UNO R4 you dumb", Research(), True)
        self.assertEqual((route.topic, route.query, route.domain), ("Arduino UNO R4", "Arduino UNO R4", ""))

    def test_skill_route_is_limited_to_candidates_and_web_permission(self):
        catalog = {
            "serial-monitor-output": "Serial Monitor tags and global log names in MCU Flasher",
            "simulator-boards": "Boards and GPIO in the MCU Simulator",
        }
        question = "In MCU Flasher, how do I put a Status tag in every Serial Monitor log?"
        candidates = candidate_skills(catalog, question, [])
        self.assertEqual(next(iter(candidates)), "serial-monitor-output")
        proposed = {"skill": "serial-monitor-output", "action": "search", "query": "some query"}
        route = choose_route(proposed, candidates, question, Research(), False)
        self.assertEqual((route.skill, route.action), ("serial-monitor-output", "none"))

    def test_off_topic_pages_and_search_portals_are_filtered(self):
        topic = "Arduino UNO R4"
        self.assertFalse(topic_match(topic, "Bing search", "https://www.bing.com/", topic))
        self.assertFalse(topic_match(topic, "It (2017 film)", "https://en.wikipedia.org/wiki/It", "Information about It."))
        self.assertTrue(topic_match(topic, "UNO R4 Minima", "https://docs.arduino.cc/hardware/uno-r4-minima/", "RA4M1"))

    def test_followups_use_verified_pages_without_another_lookup(self):
        page = WebPage("https://docs.arduino.cc/hardware/uno-r4-minima/", "UNO R4 Minima", "RA4M1")
        research = Research("Arduino UNO R4", "Arduino UNO R4 specifications", (page,))
        model = LocalModel.__new__(LocalModel)
        model.plan_route = Mock(side_effect=AssertionError("No new routing request is needed"))
        model.web_reference = Mock(return_value="Arduino specifications")
        model.reply_context = Mock(return_value=([], 20))
        model.stream = Mock(side_effect=lambda *args: iter(["See [1]."]))
        with (
            patch("qwen_chat.WEB_AVAILABLE", True),
            patch("qwen_chat.browse", side_effect=AssertionError("No new search is needed")),
        ):
            for question in ("WHAT DO YOU MEAN NONE?", "It's Arduino UNO R4 you dumb", "ok now what"):
                with self.subTest(question=question):
                    queue = SimpleQueue()
                    model.generate([], "", question, False, queue, Event(), research=research)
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
        model.stream = Mock(side_effect=lambda *args: iter(["A reply."]))
        cases = (
            ("Hey", {}, False, None),
            ("Explain this string in my code: 'https://example.org'", {"action": "none"}, True, None),
            ("Without web search, explain how weather forecasts work.", {}, False, None),
            ("Summarize https://example.org/forecast", {}, False, {"urls": (page.url,)}),
            ("Will it rain tomorrow in Manila?", {"action": "search", "topic": "Manila forecast",
                                                  "query": "Manila weather tomorrow"}, True,
             {"query": "Manila weather tomorrow", "topic": "Manila forecast", "domain": "", "links": ()}),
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
