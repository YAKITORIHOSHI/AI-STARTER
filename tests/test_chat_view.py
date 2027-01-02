import os
from pathlib import Path
import unittest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QTextCursor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QToolButton

from chat_view import ChatView


class ChatViewTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.restored = []
        self.view = ChatView(Path('assets/ai-starter.png'), lambda: None, lambda _: None, lambda: None,
                             lambda: None, self.restored.append, lambda: None)
        self.view.resize(644, 600)
        self.view.show()
        self.addCleanup(self.view.close)
        self.app.processEvents()

    def test_user_prompt_is_selectable_and_read_only(self):
        field = self.view.add_prompt({'content': 'Select this text from my own prompt.'}, 4)
        self.app.processEvents()
        field.setFocus()
        cursor = field.textCursor()
        cursor.setPosition(0)
        cursor.setPosition(16, QTextCursor.MoveMode.KeepAnchor)
        field.setTextCursor(cursor)
        QTest.keyClick(field, Qt.Key.Key_C, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(self.app.clipboard().text(), 'Select this text')
        QTest.keyClicks(field, 'cannot edit')
        self.assertEqual(field.toPlainText(), 'Select this text from my own prompt.')

    def test_prompt_and_reply_menus_restore_the_same_turn(self):
        prompt = self.view.add_prompt({'content': 'Restore this one.'}, 7)
        reply = self.view.add_reply({'content': 'Reply in **Markdown**.', 'status': 'done'}, 7)
        bubble = prompt.parentWidget()
        actions = bubble.parentWidget().findChild(QToolButton)
        self.app.processEvents()
        self.assertLess(actions.geometry().right(), bubble.geometry().left())
        menu = actions.menu()
        self.assertEqual([action.text() for action in menu.actions()], ['Restore prompt'])
        menu.actions()[0].trigger()
        self.assertEqual([action.text() for action in reply.actions.menu().actions()], ['Copy reply', 'Restore prompt'])
        reply.actions.menu().actions()[0].trigger()
        self.assertEqual(self.app.clipboard().text(), 'Reply in **Markdown**.')
        reply.actions.menu().actions()[1].trigger()
        self.assertEqual(self.restored, [7, 7])

    def test_web_sources_follow_the_completed_reply(self):
        reply = self.view.add_reply({'content': '', 'status': 'pending'}, 0)
        url = 'https://example.com/board'
        reply.data.update(sources=[('Board guide', url)], content='Board **specifications**')
        reply.render(self.view.palette, busy=True)
        self.assertTrue(reply.sources.isHidden())

        reply.data['status'] = 'done'
        reply.render(self.view.palette)
        self.app.processEvents()
        self.assertTrue(reply.sources.isVisible())
        self.assertLess(reply.text.geometry().bottom(), reply.sources.geometry().top())
        self.assertIn('Web sources', reply.sources.toPlainText())
        self.assertIn(f'href="{url}"', reply.sources.toHtml())

    def test_markdown_table_and_code_copy(self):
        message = '### Sample\n\n| A | B |\n| --- | --- |\n| foo | bar |\n\n```python\nprint(42)\n```'
        reply = self.view.add_reply({'content': message, 'status': 'done'}, 0)
        self.assertIn('foo', reply.text.toPlainText())
        self.assertIn('Copy code', reply.text.toPlainText())
        reply.open_link(QUrl('ai-starter-copy:0'))
        self.assertEqual(self.app.clipboard().text(), 'print(42)\n')

    def test_untrusted_markdown_cannot_load_external_images(self):
        content = '![secret](file:///local/private.png)\n\n<script>evil()</script>'
        reply = self.view.add_reply({'content': content}, 0)
        self.assertIsNone(reply.text.loadResource(2, QUrl('file:///local/private.png')))
        self.assertIn('<script>evil()</script>', reply.text.toPlainText())

    def test_empty_draft_selects_no_text_and_caret_remains_at_start(self):
        entry = self.view.entry
        entry.setFocus()
        QTest.keyClick(entry, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
        self.assertFalse(entry.textCursor().hasSelection())
        QTest.keyClicks(entry, 'First line')
        QTest.keyClick(entry, Qt.Key.Key_Return, Qt.KeyboardModifier.ShiftModifier)
        QTest.keyClicks(entry, 'Second line')
        QTest.keyClick(entry, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(entry.textCursor().selectedText().replace('\u2028', '\n').replace('\u2029', '\n'),
                         'First line\nSecond line')

    def test_send_fits_with_live_activity_at_minimum_width(self):
        self.view.set_scope({'my skill': None}, {'my agent': None}, True)
        self.view.set_activity('Searching for a board guide…')
        self.view.set_attachments([Path(f'board-notes-{index}.txt') for index in range(8)])
        self.app.processEvents()
        self.assertTrue(self.view.activity.isVisible())
        self.assertLess(self.view.activity.geometry().bottom(), self.view.composer.geometry().top())
        control = self.view.send_button
        self.assertTrue(control.isVisible())
        self.assertLess(control.pos().x() + control.width(), self.view.composer.width())

    def test_prompt_wraps_when_the_window_is_resized(self):
        field = self.view.add_prompt({'content': 'A' * 550}, 0)
        self.app.processEvents()
        before = field.height()
        self.view.resize(1050, 600)
        self.app.processEvents()
        self.assertLess(field.height(), before)
        self.assertEqual(field.toPlainText(), 'A' * 550)

    def test_short_prompt_fits_global_labels(self):
        field = self.view.add_prompt({'content': 'Hi', 'skill': 'editor · Global', 'agent': 'writer · Global'}, 0)
        self.app.processEvents()
        self.assertGreaterEqual(field.width(), field.fontMetrics().horizontalAdvance('Agent · writer · Global'))
