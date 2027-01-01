from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from chat_history import chat_groups, delete_chat, fork_before_prompt, list_chats, load_chat, new_chat, save_chat


class ChatHistoryTest(unittest.TestCase):
    def test_restore_branch_rebuilds_context_from_the_prefix(self):
        chat = new_chat()
        chat["messages"] = [
            {"role": "user", "content": "Earlier prompt"},
            {"role": "assistant", "content": "Earlier answer", "status": "done"},
            {"role": "user", "content": "Try a second approach"},
            {"role": "assistant", "content": "Later answer", "status": "done"},
        ]
        chat["context"] = {"summary": "Summary includes later information", "turns": []}
        branch = fork_before_prompt(chat, 2)
        self.assertNotEqual(branch["id"], chat["id"])
        self.assertEqual(branch["context"], {"summary": "", "turns": [("Earlier prompt", "Earlier answer")]})
        branch["messages"][0]["content"] = "Changed in branch"
        self.assertEqual(chat["messages"][0]["content"], "Earlier prompt")
        self.assertEqual(chat["messages"][-1]["content"], "Later answer")

    def test_round_trip_uses_a_separate_context_and_skips_unreadable_files(self):
        with TemporaryDirectory() as folder:
            history = Path(folder) / "history"
            chat = new_chat()
            chat.update(title="Kumusta", model="local.gguf", messages=[
                {"role": "user", "content": "Kumusta", "files": ["notes.txt"]},
                {"role": "assistant", "content": "Mabuti.", "approach": "", "status": "done",
                 "sources": [["Example", "https://example.org/"]]},
            ])
            chat["context"]["summary"] = "The user greeted the assistant."
            save_chat(history, chat)
            broken = new_chat()
            (history / (broken["id"] + ".json")).write_text("{broken", encoding="utf-8")
            malformed = new_chat()
            malformed["messages"] = [{"role": "user", "content": None}]
            save_chat(history, malformed)
            self.assertEqual(load_chat(history, chat["id"]), chat)
            self.assertEqual([(chat_id, title) for chat_id, title, _ in list_chats(history)],
                             [(chat["id"], "Kumusta")])
            self.assertEqual(chat["context"]["turns"], [])
            self.assertEqual(len(chat["messages"]), 2)
            delete_chat(history, chat)
            self.assertEqual(list_chats(history), [])

    def test_failed_save_preserves_existing_file_and_stale_writes_are_rejected(self):
        with TemporaryDirectory() as folder:
            history = Path(folder)
            chat = new_chat()
            save_chat(history, chat)
            copy = load_chat(history, chat["id"])
            chat["title"] = "Renamed"
            with patch("chat_history.os.replace", side_effect=OSError("write failed")):
                with self.assertRaises(OSError):
                    save_chat(history, chat)
            self.assertEqual(load_chat(history, chat["id"]), copy)
            self.assertEqual(list(history.glob(".chat-*")), [])
            save_chat(history, chat)
            with self.assertRaisesRegex(RuntimeError, "another window"):
                save_chat(history, copy)
            delete_chat(history, chat)
            with self.assertRaisesRegex(RuntimeError, "another window"):
                save_chat(history, chat)

    def test_history_groups_by_last_update_date(self):
        now = datetime(2027, 1, 1, 14, 0, tzinfo=timezone.utc)
        entries = [(str(day), f"Chat {day}", now - timedelta(days=day)) for day in range(4)]
        self.assertEqual(chat_groups(entries, now.date()), {
            "Today": [("0", "Chat 0")], "Yesterday": [("1", "Chat 1")],
            "Older": [("2", "Chat 2"), ("3", "Chat 3")],
        })
