import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import time
import unittest
from unittest.mock import Mock, patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PySide6.QtCore import QPoint, QTimer, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog, QMenu

import qwen_chat as core
from chat_history import history_for_workspace, load_chat, new_chat, save_chat
from model_library import read_settings, remember_loaded_model
from qt_starter import ChatWindow
from starter_ui import DARK, LIGHT, appearance_icon


class DesktopTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name).resolve()
        for attribute, value in {
            'APP_SETTINGS': self.directory / 'settings.json', 'HISTORY_DIR': self.directory / 'history',
            'MODEL_DIR': self.directory / 'models', 'MODEL_REGISTRY': self.directory / 'models/registered.json',
        }.items():
            change = patch.object(core, attribute, value)
            change.start()
            self.addCleanup(change.stop)
        self.detector = patch.object(core, 'gpu_available', return_value=False)
        self.detector.start()
        self.addCleanup(self.detector.stop)
        self.window = ChatWindow('llama-server')
        self.window.show()
        self.addCleanup(self.window.close)
        self.app.processEvents()

    def save(self, workspace, name, prompt, answer):
        chat = new_chat()
        chat.update(title=name, messages=[{'role': 'user', 'content': prompt},
                                         {'role': 'assistant', 'content': answer, 'status': 'done'}])
        save_chat(history_for_workspace(core.HISTORY_DIR, workspace), chat)
        return chat

    def wait(self, condition):
        until = time.monotonic() + 4
        while not condition() and time.monotonic() < until:
            QTest.qWait(8)
        self.assertTrue(condition())

    def test_workspace_groups_persist_and_each_reopened_chat_uses_its_own_directory(self):
        window = self.window
        first = self.directory / 'one/project'
        second = self.directory / 'two/project'
        general = self.save(None, 'General chat', 'General', 'Answer here')
        for workspace in (first, second):
            workspace.mkdir(parents=True)
            (workspace / 'SKILLS').mkdir()
            (workspace / 'SKILLS' / f'{workspace.parent.name}.md').write_text('Workspace skill')
            with patch.object(QFileDialog, 'getExistingDirectory', return_value=str(workspace)):
                window.choose_workspace()
        original = self.save(first, 'First chat', 'First workspace prompt', 'First answer')
        other = self.save(second, 'Second chat', 'Second workspace prompt', 'Second answer')
        self.assertEqual(read_settings(core.APP_SETTINGS)['workspaces'], [str(first), str(second)])
        self.assertTrue(window.pinned_section.isHidden())
        self.app.processEvents()
        point = window.history.visualItemRect(window.history_rows[first]).center()
        QTest.mouseClick(window.history.viewport(), Qt.MouseButton.RightButton, pos=point)
        self.assertEqual(window.work_directory, second)

        window.workspace_menu(point)
        menu = window.history.findChild(QMenu)
        action, = menu.actions()
        self.assertEqual(action.text(), 'Pin workspace')
        action.trigger()
        menu.close()
        self.assertEqual(window.work_directory, second)
        self.assertFalse(window.pinned_section.isHidden())
        reopened = ChatWindow('llama-server')
        self.addCleanup(reopened.close)
        self.assertEqual(set(reopened.history_rows), {None, first, second})
        self.assertEqual(reopened.recents_section.text(0), 'Recents')
        self.assertEqual(reopened.recents_section.child(0).text(0), general['title'])
        self.assertIs(reopened.history_rows[first].parent(), reopened.pinned_section)
        self.assertIs(reopened.history_rows[second].parent(), reopened.projects_section)
        reopened.history.setCurrentItem(reopened.history_rows[second].child(0))
        self.assertEqual(reopened.chat['id'], other['id'])
        reopened.history.setCurrentItem(reopened.history_rows[first].child(0))
        self.assertEqual(reopened.chat['id'], original['id'])
        self.assertEqual(reopened.work_directory, first)
        self.assertEqual(set(reopened.skills), {'one'})
        self.assertEqual(reopened.history_rows[first].text(0), 'one/project')
        self.assertEqual(reopened.history_rows[second].text(0), 'two/project')

        def generate(*args, **kwargs):
            self.assertEqual(kwargs['work_directory'], first)
            args[4].put(('text', 'Answer in the first project.'))
            args[4].put(('done', None))

        reopened.model = Mock(generate=Mock(side_effect=generate))
        reopened.view.entry.setPlainText('Use the workspace.')
        reopened.send()
        self.wait(lambda: reopened.reply_task is None and not reopened.tasks)
        self.assertEqual(load_chat(reopened.history_dir, original['id'])['messages'][-1]['content'], 'Answer in the first project.')
        self.assertEqual(load_chat(history_for_workspace(core.HISTORY_DIR, second), other['id'])['messages'][-1]['content'], 'Second answer')
        reopened.set_workspace_pinned(first, False)
        self.assertTrue(reopened.pinned_section.isHidden())
        self.assertIs(reopened.history_rows[first].parent(), reopened.projects_section)
        self.assertEqual(reopened.chat['id'], original['id'])
        reopened.history.setCurrentItem(reopened.recents_section.child(0))
        self.assertEqual(reopened.chat['id'], general['id'])
        self.assertIsNone(reopened.work_directory)

    def test_workspace_imports_and_restore_preserve_saved_messages(self):
        workspace = self.directory / 'project'
        workspace.mkdir()
        self.window.view.entry.setPlainText('Draft to keep')
        with patch.object(QFileDialog, 'getExistingDirectory', return_value=str(workspace)):
            self.window.choose_workspace()
        self.assertEqual(self.window.view.entry.toPlainText(), 'Draft to keep')
        self.window.view.entry.clear()
        for kind in ('skill', 'agent'):
            source = self.directory / f'sample-{kind}.md'
            source.write_text('Project notes.')
            with patch.object(QFileDialog, 'getOpenFileName', return_value=(str(source), 'Markdown')):
                self.window.import_workspace_file(self.window, kind)
        self.assertIn('sample-skill', self.window.skills)
        self.assertIn('sample-agent', self.window.agents)
        chat = self.save(workspace, 'Prompt', 'Try this again.', 'Original answer.')
        self.window.show_conversation(chat, workspace)
        self.window.view.replies[0].restore_action.trigger()
        self.assertEqual(self.window.view.entry.toPlainText(), 'Try this again.')
        self.assertNotEqual(self.window.chat['id'], chat['id'])
        self.assertEqual(load_chat(self.window.history_dir, chat['id'])['messages'][-1]['content'], 'Original answer.')

    def test_appearance_change_keeps_draft_and_survives_reopening(self):
        control = self.window.appearance
        self.assertEqual(control.text(), '')
        self.assertEqual(control.accessibleName(), 'Switch to light mode')
        moon = control.icon().pixmap(control.iconSize()).toImage()
        self.assertEqual(moon, appearance_icon(False, DARK.text).pixmap(control.iconSize()).toImage())
        self.window.view.entry.setPlainText('A draft survives a theme switch.')
        control.click()
        self.assertEqual(self.window.palette, LIGHT)
        self.assertEqual(control.accessibleName(), 'Switch to dark mode')
        sun = control.icon().pixmap(control.iconSize()).toImage()
        self.assertEqual(sun, appearance_icon(True, LIGHT.text).pixmap(control.iconSize()).toImage())
        self.assertNotEqual(sun, moon)
        self.assertEqual(self.window.view.entry.toPlainText(), 'A draft survives a theme switch.')
        reopened = ChatWindow('llama-server')
        self.addCleanup(reopened.close)
        self.assertTrue(reopened.light)
        self.assertEqual(reopened.palette, LIGHT)
        self.assertEqual(sun, reopened.appearance.icon().pixmap(control.iconSize()).toImage())

    def test_model_card_fits_the_wrapped_name_and_device_at_minimum_size(self):
        window = self.window
        window.resize(window.minimumSize())
        window.model_name.setText('Qwen2.5 Coder 14B Instruct · Q5_K_M')
        window.device.setText('GPU · 28/49 layers · limited by available VRAM')
        details = (window.model_name, window.device)
        self.wait(lambda: all(detail.height() >= detail.heightForWidth(detail.width()) for detail in details))
        for detail in details:
            self.assertGreater(detail.height(), detail.fontMetrics().height())

    def test_checkboxes_accept_keyboard_and_label_clicks_in_both_themes(self):
        window = self.window
        window.resize(window.minimumSize())
        for _ in range(2):
            for show, control in ((window.open_library, window.gpu), (window.open_chat, window.view.thinking)):
                show()
                self.app.processEvents()
                initial = control.isChecked()
                control.setFocus(Qt.FocusReason.TabFocusReason)
                QTest.keyClick(control, Qt.Key.Key_Space)
                self.assertEqual(control.isChecked(), not initial)
                self.assertGreaterEqual(control.height(), 24)
                QTest.mouseClick(control, Qt.MouseButton.LeftButton, pos=QPoint(38, control.height() // 2))
                self.assertEqual(control.isChecked(), initial)
            window.appearance.click()

    def test_settings_reopens_with_update_state(self):
        self.window.packaged = True
        self.window.available_update = (Mock(version='0.9.0'), Path('test.deb'))
        self.window.update_status = 'Version 0.9.0 ready'

        def inspect():
            self.status = self.window.update_label.text()
            self.action = self.window.update_button.text()
            self.window.settings_dialog.accept()

        for _ in range(2):
            QTimer.singleShot(0, inspect)
            self.window.show_settings()
            self.assertEqual(self.status, 'Version 0.9.0 ready')
            self.assertEqual(self.action, 'Install and restart')

    def test_saved_gpu_choice_preloads_model_and_toggle_reloads(self):
        model = core.MODEL_DIR / 'qwen2.5-coder-7b-instruct-q4_k_m.gguf'
        model.parent.mkdir()
        model.touch()
        remember_loaded_model(core.MODEL_DIR / 'last-model.json', model, True)
        with patch.object(ChatWindow, 'load') as load:
            reopened = ChatWindow('llama-server')
            self.addCleanup(reopened.close)
            self.app.processEvents()
            self.assertTrue(reopened.use_gpu)
            load.assert_called_once_with(model)
            reopened.model = Mock(use_gpu=True)
            reopened.model_path = model
            load.reset_mock()
            reopened.gpu.setChecked(False)
            self.assertFalse(read_settings(core.APP_SETTINGS)['use_gpu'])
            load.assert_called_once_with(model)

    def test_queue_preserves_workspace_and_history_after_stop(self):
        started = Event()

        def generate(*args, **_):
            started.set()
            args[5].wait(3)
            args[4].put(('text', 'Partial answer.'))
            args[4].put(('done', None))

        self.window.model = Mock(generate=Mock(side_effect=generate))
        workspace = self.directory / 'project'
        workspace.mkdir()
        with patch.object(QFileDialog, 'getExistingDirectory', return_value=str(workspace)):
            self.window.choose_workspace()
        self.window.view.entry.setPlainText('First message')
        self.window.send()
        self.wait(started.is_set)
        self.window.view.entry.setPlainText('Next message')
        self.window.send()
        self.assertEqual(self.window.pending[0].work_directory, workspace)
        self.window.clear_queue()
        self.window.stop_reply()
        self.wait(lambda: not self.window.tasks)
        stored = load_chat(self.window.history_dir, self.window.chat['id'])
        self.assertEqual(len(stored['messages']), 2)
        self.assertEqual(stored['messages'][1]['status'], 'stopped')

    def test_right_click_targets_inactive_chat_and_preserves_draft(self):
        window = self.window
        project = self.directory / 'demo'
        project.mkdir()
        chat = self.save(None, 'Original', 'Question', 'Answer')
        window.workspaces = [project]
        window.refresh_history()
        window.view.entry.setPlainText('draft')

        def menu_for(row):
            row.setExpanded(True)
            self.app.processEvents()
            window.workspace_menu(window.history.visualItemRect(row.child(0)).center())
            return QApplication.activePopupWidget()

        menu = menu_for(window.recents_section)
        self.assertEqual([a.text() for a in menu.actions() if not a.isSeparator()],
                         ['Rename', 'Move to workspace', 'Delete'])
        with patch('qt_starter.ask_text', return_value='Renamed'):
            menu.actions()[0].trigger()
        menu.close()
        menu = menu_for(window.recents_section)
        menu.actions()[1].menu().actions()[0].trigger()
        menu.close()
        self.assertEqual(window.recents_section.childCount(), 0)
        self.assertEqual(window.history_rows[project].child(0).text(0), 'Renamed')
        self.assertEqual(window.view.entry.toPlainText(), 'draft')
        self.assertIsNone(window.work_directory)
        moved = load_chat(history_for_workspace(core.HISTORY_DIR, project), chat['id'])
        self.assertEqual(moved['messages'], chat['messages'])
        window.show_conversation(moved, project, keep_draft=True)
        window.change_chat('move', (project, chat['id']), None)
        self.assertIsNone(window.work_directory)
        self.assertEqual(window.chat['id'], chat['id'])
        self.assertEqual(window.history_rows[project].childCount(), 0)
        menu = menu_for(window.recents_section)
        with patch('qt_starter.show_dialog', return_value=True):
            menu.actions()[-1].trigger()
        menu.close()
        self.assertEqual(window.recents_section.childCount(), 0)
        self.assertEqual(window.view.entry.toPlainText(), 'draft')

    def test_reply_actions_speed_and_approval_follow_worker_lifecycle(self):
        resume = Event()

        def reply(*args, **kwargs):
            task = args[4]
            task.put(('text', 'Streaming'))
            resume.wait(3)
            if not kwargs['approve']('Run command', '["pwd"]'):
                task.put(('text', ' declined'))
            task.put(('speed', 15.256))
            task.put(('done', None))

        window = self.window
        window.model = Mock(generate=Mock(side_effect=reply))
        window.view.entry.setPlainText('Run pwd')
        window.send()
        widget = window.active_widget
        self.assertTrue(widget.actions.isHidden())
        self.wait(lambda: window.active_reply['content'] == 'Streaming')
        window.toggle_appearance()
        self.assertTrue(widget.actions.isHidden())
        self.assertTrue(widget.speed.isHidden())
        with patch('qt_starter.CardDialog.exec', return_value=0):
            resume.set()
            self.wait(lambda: not window.tasks)
        self.assertFalse(widget.actions.isHidden())
        self.assertEqual(widget.data['content'], 'Streaming declined')
        stored = load_chat(window.history_dir, window.chat['id'])
        window.show_conversation(stored, None)
        self.assertEqual(window.view.replies[0].speed.text(), '15.3 tokens/s')

    def test_session_quit_joins_running_worker(self):
        started = Event()

        def work(task):
            started.set()
            task.cancel.wait(3)

        worker = self.window.task(work, lambda *_: None)
        worker.start()
        self.wait(started.is_set)
        self.window.shutdown()
        self.assertTrue(worker.cancel.is_set())
        self.assertFalse(worker.isRunning())
        self.app.processEvents()

    def test_second_launch_requests_activation_without_creating_a_window(self):
        from PySide6.QtCore import QLockFile
        from qt_starter import main

        lock = QLockFile(str(self.directory / 'instance.lock'))
        self.assertTrue(lock.tryLock(0))
        self.addCleanup(lock.unlock)
        with (patch.object(core, 'DATA_DIR', self.directory), patch('qt_starter.QApplication'),
              patch('qt_starter.shutil.which', return_value='llama-server'), patch('qt_starter.QLocalSocket') as client,
              patch('qt_starter.ChatWindow') as window):
            self.assertEqual(main(), 0)
            window.assert_not_called()
            client.return_value.connectToServer.assert_called_once()
