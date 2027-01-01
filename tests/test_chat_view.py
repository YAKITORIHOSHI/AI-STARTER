from pathlib import Path
import tkinter as tk
from tkinter import ttk
import unittest
from unittest.mock import patch

from chat_view import ChatView
from starter_ui import BG, CODE_HEADER, StarterTheme


class ChatViewTest(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk(className="AIStarter")
        except tk.TclError:
            self.skipTest("A desktop display is required.")
        self.addCleanup(self.root.destroy)
        self.theme = StarterTheme(self.root)
        self.root.geometry("880x600")
        parent = tk.Frame(self.root, bg=BG)
        parent.pack(fill="both", expand=True, padx=(218, 0))
        self.files = [Path(f"document-with-a-long-name-{index}.txt") for index in range(8)]
        self.thinking = tk.BooleanVar(self.root, value=True)
        self.view = ChatView(parent, tk.StringVar(self.root, "Example chat"), tk.StringVar(self.root, "Ready"),
                             self.thinking, send=lambda *_: None, stop=lambda: None,
                             attach=lambda: None, remove_attachment=self.remove, clear_queue=lambda: None,
                             continue_reply=lambda: None)
        self.view.set_workspace_options(["example-skill"], ["reviewer"], workspace=True)
        self.root.update()

    def remove(self, path):
        self.files.remove(path)
        self.view.set_attachments(self.files)

    def test_composer_grows_wraps_and_removes_individual_attachments(self):
        view = self.view
        self.assertEqual(view.entry.cget("height"), 1)
        self.assertFalse(view.stop_button.winfo_ismapped())
        view.entry.insert("1.0", "A single line that wraps in the composer. " * 65)
        view.set_attachments(self.files)
        view.set_generating(True)
        self.addCleanup(view.set_generating, False)
        self.root.update()
        self.assertEqual(view.entry.cget("height"), 8)
        self.assertTrue(view.stop_button.winfo_ismapped())
        self.assertTrue(view.send_button.winfo_ismapped())
        chips = view.attachment_row.winfo_children()
        self.assertEqual(len(chips), 8)
        self.assertTrue(all(chip.winfo_x() + chip.winfo_width() <= view.attachment_row.winfo_width() for chip in chips))
        chips[2].invoke()
        self.root.update()
        self.assertEqual(len(self.files), 7)
        view.clear_draft()
        self.root.update()
        self.assertEqual(view.entry.cget("height"), 1)
        self.assertTrue(view.entry_hint.winfo_ismapped())

    def test_user_bubble_stays_right_aligned_on_resize_with_fifty_turns(self):
        view = self.view
        for turn in range(50):
            prompt = "X" * 600 if turn == 49 else f"Question {turn}"
            view.write_user({"content": prompt})
            view.begin_reply()
            reply = {"content": f"Answer {turn}", "model": "Qwen", "status": "done"}
            view.show_reply(reply, final=True)
            view.finish_reply(reply)
        self.root.update()
        last = next(label for label in view.bubble_labels if label.cget("text") == "X" * 600).master
        text = view.transcript
        self.assertLessEqual(last.winfo_width(), text.winfo_width() * .70)
        self.assertGreaterEqual(last.winfo_x() + last.winfo_width(), text.winfo_width() - 14)
        before = last.winfo_height()
        self.root.geometry("1460x950")
        self.root.update()
        self.assertEqual(view.column.winfo_width(), 760)
        self.assertLess(last.winfo_height(), before)
        self.assertIn("Answer 0", text.get("1.0", "end"))
        self.assertIn("Answer 49", text.get("1.0", "end"))

    def test_markdown_stream_copy_and_keyboard_selection(self):
        view = self.view
        reply = {"content": "# Sample\n\n1. First\n   - Nested\n\n", "model": "Qwen", "status": "done"}
        with (patch("chat_view.time.monotonic", side_effect=[10, 10.04, 10.16, 10.18]),
              patch.object(view, "render_reply", wraps=view.render_reply) as render):
            view.show_reply(reply)
            reply["content"] += "A | B\n--- | ---\none | two\n\n"
            view.show_reply(reply)
            self.assertEqual(render.call_count, 1)
            reply["content"] += "```python\nprint('sample')\n"
            view.show_reply(reply)
            self.assertEqual(render.call_count, 2)
            self.assertIn("print('sample')", view.transcript.get("1.0", "end"))
            reply["content"] += "```\n\nFinal answer."
            view.show_reply(reply, final=True)
            self.assertEqual(render.call_count, 3)
        view.finish_reply(reply)
        self.root.update()
        transcript = view.transcript.get("1.0", "end")
        self.assertIn("    • Nested", transcript)
        self.assertIn("one  │  two", transcript)
        self.assertNotIn("```", transcript)
        self.assertTrue(view.transcript.tag_ranges("md_title"))
        for row in view.full_rows:
            button = next(child for child in row.winfo_children() if isinstance(child, ttk.Button))
            button.invoke()
            expected = "print('sample')\n" if row.cget("bg") == CODE_HEADER else reply["content"]
            self.assertEqual(self.root.clipboard_get(), expected)
        start = view.transcript.search("Final answer.", "1.0")
        view.transcript.tag_add("sel", start, f"{start}+13c")
        view.transcript.focus_force()
        self.root.update()
        view.transcript.event_generate("<Control-c>")
        self.root.update()
        self.assertEqual(self.root.clipboard_get(), "Final answer.")
