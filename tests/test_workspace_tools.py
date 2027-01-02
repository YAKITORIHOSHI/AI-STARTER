import json
import os
from pathlib import Path
from queue import SimpleQueue
import sys
from tempfile import TemporaryDirectory
from threading import Event, Timer
import unittest
from unittest.mock import Mock

from qwen_chat import LocalModel
from workspace_tools import execute


class WorkspaceTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve() / "project"
        self.root.mkdir()
        self.file = self.root / "demo.py"
        self.file.write_bytes(b"print(12)\r\n")
        self.cancel = Event()
        self.approve = Mock(return_value=True)

    def step(self, action, **kwargs):
        return execute(self.root, dict(action=action, **kwargs), self.cancel, self.approve, os.environ)

    def test_read_search_edit_and_create(self):
        self.assertIn("demo.py:1: print(12)", self.step("search", text="print"))
        self.assertEqual(self.step("read", path="demo.py"), "print(12)")
        self.approve.assert_not_called()
        self.file.chmod(0o755)
        self.step("edit", path="demo.py", old="12", text="27")
        self.assertIn("+print(27)", self.approve.call_args.args[1])
        self.assertEqual(self.file.read_bytes(), b"print(27)\r\n")
        if os.name != "nt":
            self.assertTrue(os.access(self.file, os.X_OK))
        self.step("create", path="new.py", text="pass")
        self.assertEqual((self.root / "new.py").read_text(), "pass")
        with self.assertRaises(ValueError):
            self.step("create", path="new.py", text="lost")

    def test_reject_outside_hidden_and_changed_files(self):
        outside = self.root.parent / "private.py"
        outside.write_text("private")
        for path in ("../private.py", str(outside), ".env", ".git/config", "src/../demo.py"):
            with self.assertRaises(ValueError):
                self.step("read", path=path)
        try:
            (self.root / "link.py").symlink_to(outside)
        except OSError:
            pass
        else:
            with self.assertRaises(ValueError):
                self.step("edit", path="link.py", old="private", text="other")
            self.assertNotIn("private", self.step("search", text="private"))
        self.approve.side_effect = lambda *_: self.file.write_text("newer")
        with self.assertRaisesRegex(RuntimeError, "changed"):
            self.step("edit", path="demo.py", old="12", text="27")
        self.assertEqual(self.file.read_text(), "newer")

    def test_decline_and_cancel(self):
        self.approve.return_value = False
        self.assertIsNone(self.step("edit", path="demo.py", old="12", text="27"))
        self.assertIsNone(self.step("run", argv=[sys.executable, "-c", "open('demo.py','w')"]))
        self.assertEqual(self.file.read_text(), "print(12)\n")
        self.approve.return_value = True
        timer = Timer(0.12, self.cancel.set)
        timer.start()
        self.addCleanup(timer.cancel)
        with self.assertRaises(InterruptedError):
            self.step("run", argv=[sys.executable, "-c", "import time; time.sleep(5)"])

    def test_command_uses_exact_arguments_and_reports_failure(self):
        argv = [sys.executable, "-c", "import sys;print(open('demo.py').read().strip(),sys.argv[1]);sys.exit(3)", "$HOME"]
        result = self.step("run", argv=argv)
        self.assertEqual(json.loads(self.approve.call_args.args[1]), argv)
        self.assertEqual(result.splitlines(), ["Exit 3", "print(12) $HOME"])

    def test_planner_sees_search_and_stops_on_denial(self):
        model = LocalModel.__new__(LocalModel)
        model.text_tokens = Mock(return_value=40)
        model.structured_request = Mock(side_effect=[{"action": "search", "text": "print"},
                                                     {"action": "edit", "path": "demo.py", "old": "12", "text": "27"}])
        model.stream = Mock()
        self.approve.return_value = False
        updates = SimpleQueue()
        model.generate([], "", "Search my workspace for print and change 12 to 27", False, updates, self.cancel,
                       work_directory=self.root, approve=self.approve)
        events = list(iter(updates.get_nowait, ("done", "")))
        self.assertTrue(any("declined" in item for key, item in events if key == "text"))
        self.assertIn("demo.py:1", model.structured_request.call_args.args[1]["results"][0]["output"])
        model.stream.assert_not_called()
        self.assertEqual(self.file.read_text(), "print(12)\n")
