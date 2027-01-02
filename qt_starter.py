"""PySide6 application and task lifecycle for AI Starter."""

from collections import Counter, deque
from hashlib import sha256
from pathlib import Path
import http.client
import os
import shutil
import subprocess
import sys
from tempfile import mkdtemp
from threading import Event
import time

from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtCore import QEvent, QLockFile, QSignalBlocker, QSize, QThread, QTimer, Qt, Signal, Slot
from PySide6.QtGui import QColor, QIcon, QKeySequence, QPainter, QShortcut
from PySide6.QtWidgets import (
    QApplication, QDialog, QFileDialog, QFrame, QHBoxLayout, QLabel, QMainWindow,
    QPlainTextEdit, QSizePolicy, QStackedWidget, QTreeWidget, QTreeWidgetItem,
    QVBoxLayout, QWidget,
)

import qwen_chat as core
from app_updates import download_update, find_update, install_update
from attachments import MAX_ATTACHMENTS
from chat_history import delete_chat, fork_before_prompt, history_for_workspace, list_chats, load_chat, move_chat, new_chat, save_chat
from chat_routing import Research, skill_descriptions
from chat_view import AUTO_SKILL, NO_SKILL, ChatView
from model_library import (
    MODEL_SIZES, download_model, library_owns, read_last_model, read_models, read_settings,
    remember_loaded_model, remember_model, remember_setting, uninstall_model,
)
from runtime_env import runtime_environment
from starter_ui import (
    DARK, LIGHT, CardDialog, CheckBox, HoverBar, PopupMenu, ProgressBar, ResizeEdge, TitleBar,
    appearance_icon, ask_text, button, history_icon, label, show_dialog, stylesheet,
)
from web_browser import WebPage
from workspace_instructions import import_definition, workspace_catalog, workspace_directories


GLOBAL_SUFFIX = ' · Global'


class WorkspaceTree(QTreeWidget):
    def drawRow(self, painter, option, index):
        # Qt also paints item selection in the indentation reserved for tree arrows.
        if self.selectionModel().isSelected(index):
            painter.save()
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(self.selection_fill if self.isEnabled() else self.disabled_fill)
            painter.drawRoundedRect(self.visualRect(index), 8, 8)
            painter.restore()
        super().drawRow(painter, option, index)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.RightButton:
            event.accept()
            return
        super().mousePressEvent(event)


class Task(QThread):
    update = Signal(str, object)

    def __init__(self, parent, work):
        super().__init__(parent)
        self.work = work
        self.cancel = Event()

    def put(self, event):
        self.update.emit(*event)

    def approve(self, action, preview):
        ready = Event()
        decision = []
        self.put(('approval', (action, preview, decision, ready)))
        while not ready.wait(0.1):
            if self.cancel.is_set():
                return False
        return bool(decision and decision[0])

    def run(self):
        try:
            result = self.work(self)
        except InterruptedError:
            self.put(('cancelled', None))
        except Exception as error:
            self.put(('error', str(error) or type(error).__name__))
        else:
            if result is not None:
                self.put(('result', result))


class ChatWindow(QMainWindow):
    def __init__(self, runtime):
        super().__init__()
        self.runtime = runtime
        self.settings = read_settings(core.APP_SETTINGS)
        self.workspaces = workspace_directories(self.settings.get('workspaces'))
        self.pinned_workspaces = set(workspace_directories(self.settings.get('pinned_workspaces')))
        self.work_directory = None
        self.history_dir = core.HISTORY_DIR
        self.history_rows = {}
        self.unsaved = False
        self.chat = new_chat()
        self.research = Research()
        self.last_turn_used_web = False
        self.turns = []
        self.summary = ''
        self.attachments = []
        self.pending = deque()
        self.global_instructions = core.APP_SETTINGS.parent / 'global'
        self.tasks = set()
        self.operation = self.reply_task = self.update_task = None
        self.model = self.loading_model = self.model_path = None
        self.closing = False
        self.installing = self.applied_update = False
        self.active_reply = None
        self.active_widget = None
        self.update_stage = self.available_update = None
        self.settings_dialog = None
        self.install_dialog = None
        self.update_percent = None
        self.update_status = f'Version {core.APP_VERSION}'
        self.packaged = getattr(sys, 'frozen', False) and bool(core.APP_VERSION)
        last, last_gpu = read_last_model(core.MODEL_DIR / 'last-model.json')
        gpu = self.settings.get('use_gpu', last_gpu)
        self.use_gpu = gpu if isinstance(gpu, bool) else core.gpu_available(runtime)
        instructions = self.settings.get('custom_instructions')
        self.instructions = instructions[:core.MAX_INSTRUCTION_CHARS] if isinstance(instructions, str) else ''
        self.light = self.settings.get('light_mode') is True
        self.logo = core.RESOURCE_DIR / 'assets/ai-starter.png'
        self.setWindowTitle('AI Starter')
        self.setWindowIcon(QIcon(str(self.logo)))
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setMinimumSize(880, 600)
        self.resize(1200, 790)
        self.build_window()
        self.render_timer = QTimer(self)
        self.render_timer.setSingleShot(True)
        self.render_timer.setInterval(95)
        self.render_timer.timeout.connect(self.render_active_reply)
        self.apply_appearance()
        self.refresh_instructions()
        self.refresh_history()
        self.refresh_models(last)
        self.refresh_controls()
        if last is not None and last.is_file() and any(item.path == last for item in self.models):
            QTimer.singleShot(0, lambda: self.load(last))
        else:
            self.open_library()
        if self.packaged:
            self.update_timer = QTimer(self)
            self.update_timer.timeout.connect(self.check_updates)
            self.update_timer.start(4 * 60 * 60 * 1000)
            QTimer.singleShot(1600, self.check_updates)

    def build_window(self):
        shell = QWidget()
        shell.setObjectName('shell')
        self.setCentralWidget(shell)
        layout = QVBoxLayout(shell)
        layout.setContentsMargins(9, 8, 9, 9)
        layout.setSpacing(8)
        title = TitleBar()
        title.setObjectName('titleBar')
        top = QHBoxLayout(title)
        top.setContentsMargins(10, 3, 6, 3)
        mark = QLabel()
        mark.setPixmap(self.windowIcon().pixmap(25, 25))
        top.addWidget(mark)
        top.addWidget(label('AI Starter', 'section'))
        top.addStretch()
        self.appearance = button('', self.toggle_appearance, 'chromeButton')
        self.appearance.setIconSize(QSize(16, 16))
        top.addWidget(self.appearance)
        for glyph, name, action in (('−', 'Minimize', self.showMinimized), ('□', 'Maximize or restore', self.toggle_maximize),
                                    ('×', 'Close', self.close)):
            control = button(glyph, action, 'chromeButton')
            control.setAccessibleName(name)
            control.setToolTip(name)
            top.addWidget(control)
        layout.addWidget(title)
        content = QHBoxLayout()
        content.setSpacing(13)
        content.addWidget(self.build_sidebar())
        self.pages = QStackedWidget()
        self.view = ChatView(self.logo, self.attach_files, self.remove_attachment, self.stop_reply, self.clear_queue,
                             self.restore_prompt, self.continue_reply)
        self.view.send.connect(self.send)
        self.view.entry.textChanged.connect(self.refresh_send)
        self.chat_page = QWidget()
        column = QHBoxLayout(self.chat_page)
        column.setContentsMargins(0, 0, 0, 0)
        column.addStretch(0)
        self.view.setMaximumWidth(1030)
        column.addWidget(self.view, 1)
        column.addStretch(0)
        self.pages.addWidget(self.chat_page)
        self.pages.addWidget(self.build_library())
        content.addWidget(self.pages, 1)
        layout.addLayout(content, 1)
        edge, cursor = Qt.Edge, Qt.CursorShape
        self.resize_edges = [ResizeEdge(shell, sides, shape) for sides, shape in (
            (edge.TopEdge, cursor.SizeVerCursor), (edge.BottomEdge, cursor.SizeVerCursor),
            (edge.LeftEdge, cursor.SizeHorCursor), (edge.RightEdge, cursor.SizeHorCursor),
            (edge.TopEdge | edge.LeftEdge, cursor.SizeFDiagCursor),
            (edge.TopEdge | edge.RightEdge, cursor.SizeBDiagCursor),
            (edge.BottomEdge | edge.LeftEdge, cursor.SizeBDiagCursor),
            (edge.BottomEdge | edge.RightEdge, cursor.SizeFDiagCursor),
        )]
        QShortcut(QKeySequence('Ctrl+N'), self, activated=self.new_conversation)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(self.palette.background))
        radius = 0 if self.isMaximized() or self.isFullScreen() else 20
        painter.drawRoundedRect(self.rect(), radius, radius)
        painter.end()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if not hasattr(self, 'resize_edges'):
            return
        w, h = self.width(), self.height()
        for handle, bounds in zip(self.resize_edges, (
            (12, 0, w - 24, 5), (12, h - 5, w - 24, 5), (0, 12, 5, h - 24), (w - 5, 12, 5, h - 24),
            (0, 0, 12, 12), (w - 12, 0, 12, 12), (0, h - 12, 12, 12), (w - 12, h - 12, 12, 12),
        )):
            handle.setGeometry(*bounds)
            handle.raise_()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.WindowStateChange:
            for handle in self.resize_edges:
                handle.setVisible(not (self.isMaximized() or self.isFullScreen()))
            self.update()

    def toggle_maximize(self):
        self.showNormal() if self.isMaximized() else self.showMaximized()

    def build_sidebar(self):
        rail = QFrame()
        rail.setObjectName('sidebar')
        rail.setFixedWidth(238)
        items = QVBoxLayout(rail)
        items.setSpacing(7)
        items.setContentsMargins(12, 12, 12, 12)
        self.new_button = button('+ New chat', self.new_conversation, 'primary')
        self.models_button = button('Model library', self.open_library, 'nav')
        items.addWidget(self.new_button)
        items.addWidget(self.models_button)
        tools = QHBoxLayout()
        tools.addWidget(label('Chats', 'section'))
        tools.addStretch()
        self.add_workspace_button = button('+ Workspace', self.choose_workspace, 'compact')
        tools.addWidget(self.add_workspace_button)
        items.addLayout(tools)
        self.history = WorkspaceTree()
        self.history.setObjectName('workspaceTree')
        self.history.setHeaderHidden(True)
        self.history.setRootIsDecorated(False)
        self.history.setIndentation(16)
        self.history.setUniformRowHeights(True)
        self.history.setVerticalScrollBar(HoverBar(self.history))
        self.history.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.history.customContextMenuRequested.connect(self.workspace_menu)
        self.pinned_section, self.projects_section, self.recents_section = (
            QTreeWidgetItem(self.history, [title]) for title in ('Pinned', 'Projects', 'Recents')
        )
        for section in (self.pinned_section, self.projects_section, self.recents_section):
            section.setExpanded(True)
        for section in (self.pinned_section, self.projects_section):
            section.setFlags(section.flags() & ~Qt.ItemFlag.ItemIsSelectable)
        self.recents_section.setData(0, Qt.ItemDataRole.UserRole, (None, None))
        self.recents_section.setToolTip(0, 'Chats without a workspace')
        self.history_rows[None] = self.recents_section
        self.history.itemSelectionChanged.connect(self.open_history)
        for key, action in (('F2', 'rename'), ('Delete', 'delete')):
            QShortcut(QKeySequence(key), self.history, activated=lambda name=action: self.change_chat(name),
                      context=Qt.ShortcutContext.WidgetShortcut)
        items.addWidget(self.history, 1)
        self.history_error = label('', 'error')
        self.history_error.setWordWrap(True)
        self.history_error.hide()
        items.addWidget(self.history_error)
        current = QFrame()
        current.setObjectName('modelCard')
        current.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
        model = QVBoxLayout(current)
        model.addWidget(label('Current model', 'secondary'))
        self.model_name = label('No model loaded')
        self.device = label('', 'workspace')
        for detail in (self.model_name, self.device):
            detail.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
            detail.setWordWrap(True)
            model.addWidget(detail)
        items.addWidget(current)
        items.addWidget(button('Settings', self.show_settings, 'nav'))
        return rail

    def build_library(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(12, 18, 12, 8)
        top = QHBoxLayout()
        top.addWidget(label('Model library', 'heading'))
        top.addStretch()
        self.add_model_button = button('+ Add GGUF', self.add_model)
        top.addWidget(self.add_model_button)
        layout.addLayout(top)
        layout.addWidget(label('Download a model or open a local GGUF file.', 'secondary'))
        self.model_list = QTreeWidget()
        self.model_list.setObjectName('modelList')
        self.model_list.setHeaderLabels(['Model', 'Size', 'Status'])
        self.model_list.setRootIsDecorated(False)
        self.model_list.setColumnWidth(0, 318)
        self.model_list.itemSelectionChanged.connect(self.update_model_details)
        self.model_list.itemDoubleClicked.connect(lambda *_: self.load_selected())
        layout.addWidget(self.model_list, 1)
        options = QFrame()
        options.setObjectName('modelCard')
        card = QVBoxLayout(options)
        self.model_details = label('', 'secondary')
        self.model_details.setWordWrap(True)
        card.addWidget(self.model_details)
        self.gpu = CheckBox('Use HARDWARE ACCELERATION')
        self.gpu.setToolTip('Use available GPU memory and run the remaining layers on the CPU.')
        self.gpu.setChecked(self.use_gpu)
        self.gpu.toggled.connect(self.toggle_gpu)
        card.addWidget(self.gpu)
        controls = QHBoxLayout()
        controls.addWidget(button('Instructions…', self.edit_instructions))
        self.back_button = button('Back to chat', self.open_chat)
        controls.addWidget(self.back_button)
        controls.addStretch()
        self.remove_model = button('Remove model', self.remove_selected_model, 'danger')
        self.load_button = button('Load model', self.load_selected, 'primary')
        controls.addWidget(self.remove_model)
        controls.addWidget(self.load_button)
        card.addLayout(controls)
        self.model_status = label('', 'secondary')
        self.model_status.setWordWrap(True)
        card.addWidget(self.model_status)
        self.progress = ProgressBar('Model progress')
        self.progress.hide()
        card.addWidget(self.progress)
        self.cancel_model = button('Cancel', self.cancel_operation, 'compact')
        self.cancel_model.hide()
        card.addWidget(self.cancel_model, 0, Qt.AlignmentFlag.AlignRight)
        layout.addWidget(options)
        return page

    def task(self, work, handler):
        task = Task(self, work)
        task.update.connect(handler, Qt.ConnectionType.QueuedConnection)
        task.finished.connect(self.task_finished, Qt.ConnectionType.QueuedConnection)
        self.tasks.add(task)
        return task

    @Slot()
    def task_finished(self):
        task = self.sender()
        self.tasks.discard(task)
        task.deleteLater()
        if self.closing and not self.tasks:
            self.close()

    def apply_appearance(self):
        self.palette = LIGHT if self.light else DARK
        self.history.selection_fill = QColor(self.palette.selected)
        self.history.disabled_fill = QColor(self.palette.disabled_border)
        self.setStyleSheet(stylesheet(self.palette))
        action = 'Switch to dark mode' if self.light else 'Switch to light mode'
        self.appearance.setIcon(appearance_icon(self.light, self.palette.text))
        self.appearance.setAccessibleName(action)
        self.appearance.setToolTip(action)
        for section in (self.pinned_section, self.projects_section, self.recents_section):
            section.setForeground(0, QColor(self.palette.muted))
        self.view.palette = self.palette
        self.view.refresh_replies()

    def toggle_appearance(self):
        try:
            remember_setting(core.APP_SETTINGS, 'light_mode', not self.light)
        except (OSError, RuntimeError) as error:
            show_dialog(self, 'Could not save appearance', str(error))
            return
        self.light = not self.light
        self.apply_appearance()

    def idle(self):
        return not (self.reply_task or self.operation or self.pending or self.closing or self.installing)

    def refresh_send(self):
        ready = self.model is not None and not (self.operation or self.closing or self.installing)
        self.view.attach.setEnabled(ready and len(self.attachments) < MAX_ATTACHMENTS)
        self.view.send_button.setEnabled(ready and bool(self.attachments or self.view.entry.toPlainText().strip()))

    def refresh_controls(self):
        idle = self.idle()
        for control in (self.new_button, self.add_workspace_button, self.history, self.models_button,
                        self.gpu, self.model_list, self.add_model_button, self.back_button):
            control.setEnabled(idle)
        self.refresh_send()
        self.view.send_button.setText('Queue' if self.reply_task or self.pending else 'Send')
        for field in (self.view.skills, self.view.agents, self.view.effort):
            field.setEnabled(field.count() > 1 and not (self.operation or self.closing or self.installing))
        for _, _, menu_button in self.view.prompts:
            menu_button.setEnabled(idle)
        for reply in self.view.replies:
            if reply.restore_action is not None:
                reply.restore_action.setEnabled(idle)
            reply.actions.setEnabled(reply.copy_action.isEnabled() or (idle and reply.restore_action is not None))
            reply.continue_button.setEnabled(idle and self.model is not None)
        self.update_model_details()
        self.refresh_updates()

    def selected_model(self):
        node = self.model_list.currentItem()
        return self.models[node.data(0, Qt.ItemDataRole.UserRole)] if node is not None else None

    @staticmethod
    def model_label(path):
        return core.MODEL_NAMES.get(path.name, path.stem)

    def refresh_models(self, preferred=None):
        with QSignalBlocker(self.model_list):
            self.model_list.clear()
            self.models = read_models(core.MODEL_DIR, core.MODEL_LINKS, core.MODEL_REGISTRY)
            for i, item in enumerate(self.models):
                try:
                    installed = item.path.is_file()
                    size = item.path.stat().st_size if installed else MODEL_SIZES.get(item.path.name, 0)
                except OSError:
                    installed = False
                    size = MODEL_SIZES.get(item.path.name, 0)
                node = QTreeWidgetItem([self.model_label(item.path), f'{size / 1024**3:.1f} GiB' if size else '—',
                                        'In use' if item.path == self.model_path else 'On disk' if installed else 'Available'])
                node.setData(0, Qt.ItemDataRole.UserRole, i)
                self.model_list.addTopLevelItem(node)
                if preferred == item.path:
                    self.model_list.setCurrentItem(node)
            if not self.model_list.currentItem() and self.models:
                self.model_list.setCurrentItem(self.model_list.topLevelItem(0))
        self.update_model_details()

    def update_model_details(self):
        item = self.selected_model()
        installed = item is not None and item.path.is_file()
        self.load_button.setEnabled(self.idle() and item is not None and (installed or bool(item.url)))
        self.remove_model.setEnabled(self.idle() and installed)
        if item is None:
            self.model_details.setText('Choose a model.')
            return
        self.model_details.setText(str(item.path) if installed else item.url)
        partial = item.path.with_suffix(item.path.suffix + '.part').is_file()
        self.load_button.setText('Load model' if installed else 'Resume download' if partial else 'Download and load')
        self.remove_model.setText('Uninstall model' if library_owns(item.path, core.MODEL_DIR) else 'Remove from library')

    def open_chat(self):
        self.pages.setCurrentWidget(self.chat_page)
        self.view.entry.setFocus()

    def open_library(self):
        self.pages.setCurrentIndex(1)

    def load_selected(self):
        item = self.selected_model()
        if item is None or not self.idle():
            return
        if item.path.is_file():
            if self.model_path == item.path and self.model is not None and self.model.use_gpu == self.use_gpu:
                self.open_chat()
            else:
                self.load(item.path)
        elif item.url:
            self.set_model_activity('Downloading model…', 'Pause download')

            def download(task):
                download_model(item.url, item.path, lambda done, size, stage: task.put(('progress', (done, size, stage))),
                               task.cancel)
                return item.path

            self.operation = self.task(download, self.on_model_task)
            self.operation.start()
            self.refresh_controls()

    def set_model_activity(self, text, cancel):
        self.open_library()
        self.model_status.setText(text)
        self.progress.set_progress()
        self.progress.show()
        self.cancel_model.setText(cancel)
        self.cancel_model.setEnabled(True)
        self.cancel_model.show()

    def load(self, path):
        prior = self.model
        self.model = self.model_path = None
        self.view.set_efforts(())
        self.loading_model = model = core.LocalModel(self.runtime, self.use_gpu)
        self.loading_path = path
        self.model_name.setText(self.model_label(path))
        self.device.clear()
        self.set_model_activity('Loading model with hardware acceleration…' if self.use_gpu else 'Loading model on CPU…', 'Cancel')

        def start(task):
            if prior is not None:
                prior.close()
            model.start(path)
            model.prepare(task, task.cancel)
            if task.cancel.is_set():
                raise InterruptedError

        self.operation = self.task(start, self.on_model_task)
        self.operation.start()
        self.refresh_controls()

    def on_model_task(self, event, value):
        if self.operation and self.operation.cancel.is_set():
            if event in ('progress', 'warming'):
                return
            event = 'cancelled'
        if event == 'progress':
            done, total, stage = value
            self.progress.set_progress(done * 100 // total if total and stage != 'Verifying' else None)
            self.model_status.setText(f'{stage} · {done / 1024**3:.2f} of {total / 1024**3:.2f} GiB')
            return
        if event == 'warming':
            self.model_status.setText('Warming up the model…')
            return
        self.operation = None
        self.progress.hide()
        self.cancel_model.hide()
        if event == 'result' and not self.closing:
            self.load(value)
            return
        model, self.loading_model = self.loading_model, None
        if event == 'ready' and not self.closing:
            self.model, self.model_path = model, self.loading_path
            self.view.set_efforts(model.efforts)
            self.device.setText(model.device_label())
            self.model_status.clear()
            try:
                remember_loaded_model(core.MODEL_DIR / 'last-model.json', self.model_path, model.use_gpu)
            except (OSError, RuntimeError):
                pass
            self.open_chat()
        else:
            if model is not None:
                model.close()
                self.model_name.setText('No model loaded')
            self.model_status.setText(value if event == 'error' else 'Model task paused.')
        self.refresh_models(self.model_path)
        self.refresh_controls()

    def cancel_operation(self):
        if self.operation:
            self.operation.cancel.set()
            self.cancel_model.setEnabled(False)
            self.model_status.setText('Stopping…')
            if self.loading_model:
                self.loading_model.interrupt()

    def toggle_gpu(self, enabled):
        try:
            remember_setting(core.APP_SETTINGS, 'use_gpu', enabled)
        except (OSError, RuntimeError) as error:
            with QSignalBlocker(self.gpu):
                self.gpu.setChecked(self.use_gpu)
            show_dialog(self, 'Could not save hardware acceleration preference', str(error))
            return
        self.use_gpu = enabled
        if self.model_path is not None and self.idle():
            self.load(self.model_path)

    def edit_instructions(self):
        dialog = CardDialog(self, 'Custom instructions')
        dialog.message('Set preferences for all chats. The latest message takes priority.')
        editor = QPlainTextEdit(self.instructions)
        editor.setObjectName('settingsEditor')
        editor.setMinimumSize(400, 145)
        dialog.body.addWidget(editor)
        dialog.actions('Save', cancel=True)
        editor.setFocus()
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        value = editor.toPlainText().strip()
        if len(value) > core.MAX_INSTRUCTION_CHARS:
            show_dialog(self, 'Instructions are too long', f'Use up to {core.MAX_INSTRUCTION_CHARS:,} characters.')
            return
        try:
            remember_setting(core.APP_SETTINGS, 'custom_instructions', value)
        except (OSError, RuntimeError) as error:
            show_dialog(self, 'Could not save instructions', str(error))
            return
        self.instructions = value

    def add_model(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Add a local GGUF', str(core.MODEL_DIR), 'GGUF models (*.gguf)')
        if path:
            try:
                model = Path(path).resolve()
                remember_model(model, core.MODEL_REGISTRY)
                self.refresh_models(model)
            except (OSError, RuntimeError, ValueError) as error:
                show_dialog(self, 'Could not add model', str(error))

    def remove_selected_model(self):
        item = self.selected_model()
        if item is None or not self.idle():
            return
        owned = library_owns(item.path, core.MODEL_DIR)
        title = 'Uninstall model' if owned else 'Remove from library'
        verb = 'Delete' if owned else 'Remove'
        if not show_dialog(self, title, f'{verb} {self.model_label(item.path)}?', action=title, cancel=True, destructive=True):
            return
        if item.path == self.model_path:
            self.model.close()
            self.model = self.model_path = None
            self.model_name.setText('No model loaded')
            self.view.set_efforts(())
            self.device.clear()
        try:
            uninstall_model(item.path, core.MODEL_DIR, core.MODEL_REGISTRY)
            saved, _ = read_last_model(core.MODEL_DIR / 'last-model.json')
            if saved == item.path:
                (core.MODEL_DIR / 'last-model.json').unlink(missing_ok=True)
        except (OSError, RuntimeError, ValueError) as error:
            show_dialog(self, 'Could not remove model', str(error))
        self.refresh_models()
        self.refresh_controls()

    def add_workspace(self):
        value = QFileDialog.getExistingDirectory(self, 'Add a workspace', str(self.work_directory or Path.home()))
        if not value:
            return
        try:
            directory = Path(value).resolve(strict=True)
            if not directory.is_dir():
                raise ValueError('Choose an existing folder.')
            if directory not in self.workspaces:
                saved = remember_setting(core.APP_SETTINGS, 'workspaces', lambda paths: [
                    str(path) for path in dict.fromkeys([*workspace_directories(paths), directory])
                ])
                self.workspaces = workspace_directories(saved)
        except (OSError, RuntimeError, ValueError) as error:
            show_dialog(self, 'Could not add workspace', str(error))
            return
        return directory

    def choose_workspace(self):
        directory = self.add_workspace()
        if directory is None:
            return
        if self.work_directory != directory:
            self.show_conversation(new_chat(), directory, keep_draft=True)
        else:
            self.refresh_instructions()
            self.refresh_history()

    def refresh_instructions(self, skill='', agent=''):
        workspace = self.work_directory

        def choices(kind):
            shared = workspace_catalog(self.global_instructions, kind)
            local = workspace_catalog(workspace, kind) if workspace is not None else {}
            return {name + GLOBAL_SUFFIX: path for name, path in shared.items()} | local

        self.skills = choices('skills')
        self.agents = choices('agents')
        # Match raw names so a workspace skill takes precedence in Auto skill.
        auto = {name.removesuffix(GLOBAL_SUFFIX): path for name, path in self.skills.items()}
        self.skill_options = {name: (auto[name], desc) for name, desc in skill_descriptions(auto).items()}
        self.view.set_scope(self.skills, self.agents, workspace is not None, skill, agent)

    def workspace_menu(self, point):
        item = self.history.itemAt(point)
        selection = item.data(0, Qt.ItemDataRole.UserRole) if item is not None else None
        if not self.idle() or not selection or selection == (None, None):
            return
        workspace, chat_id = selection
        menu = PopupMenu(self.history)
        menu.setMinimumWidth(210)
        if chat_id is None:
            pin = workspace not in self.pinned_workspaces
            menu.addAction(history_icon('pin', self.palette), 'Pin workspace' if pin else 'Unpin workspace',
                           lambda: self.set_workspace_pinned(workspace, pin))
        else:
            menu.addAction(history_icon('rename', self.palette), 'Rename', lambda: self.change_chat('rename', selection))
            move = PopupMenu(menu, 'Move to workspace')
            move.setMinimumWidth(190)
            folder, pin = history_icon('folder', self.palette), history_icon('pin', self.palette)
            move.setIcon(folder)
            menu.addMenu(move)
            for section, icon in ((self.pinned_section, pin), (self.projects_section, folder)):
                for i in range(section.childCount()):
                    row = section.child(i)
                    path, _ = row.data(0, Qt.ItemDataRole.UserRole)
                    if path != workspace:
                        move.addAction(icon, row.text(0).replace('&', '&&'),
                                       lambda checked=False, dest=path: self.change_chat('move', selection, dest))
            move.menuAction().setEnabled(not move.isEmpty())
            if workspace is not None:
                menu.addAction(history_icon('recent', self.palette), 'Move to Recents',
                               lambda: self.change_chat('move', selection, None))
            menu.addSeparator()
            menu.addAction(history_icon('delete', self.palette), 'Delete', lambda: self.change_chat('delete', selection))
        menu.aboutToHide.connect(menu.deleteLater)
        menu.popup(self.history.viewport().mapToGlobal(point))

    def set_workspace_pinned(self, workspace, pin):
        def update(previous):
            paths = workspace_directories(previous)
            if pin and workspace not in paths:
                paths.append(workspace)
            return [str(path) for path in paths if pin or path != workspace]

        try:
            saved = remember_setting(core.APP_SETTINGS, 'pinned_workspaces', update)
        except (OSError, RuntimeError) as error:
            show_dialog(self, 'Could not update pinned workspaces', str(error))
            return
        self.pinned_workspaces = set(workspace_directories(saved))
        self.refresh_history()

    def refresh_history(self, changed=()):
        tree = self.history
        active = None
        names = Counter(path.name for path in self.workspaces)
        with QSignalBlocker(tree):
            self.pinned_section.setHidden(self.pinned_workspaces.isdisjoint(self.workspaces))
            for workspace in (None, *self.workspaces):
                current = workspace == self.work_directory
                row = self.history_rows.get(workspace)
                fresh = row is None
                if workspace is not None:
                    pinned = workspace in self.pinned_workspaces
                    section = self.pinned_section if pinned else self.projects_section
                    if fresh:
                        row = QTreeWidgetItem(section)
                        row.setData(0, Qt.ItemDataRole.UserRole, (workspace, None))
                        self.history_rows[workspace] = row
                        row.setExpanded(pinned or current)
                    elif row.parent() is not section:
                        expanded = row.isExpanded()
                        old_section = row.parent()
                        section.addChild(old_section.takeChild(old_section.indexOfChild(row)))
                        row.setExpanded(expanded)
                    name = workspace.name or str(workspace)
                    row.setText(0, f'{workspace.parent.name}/{name}' if names[name] > 1 else name)
                    action = 'Unpin workspace' if pinned else 'Pin workspace'
                    row.setToolTip(0, f'{workspace}\nRight-click for {action.lower()}')
                font = row.font(0)
                font.setBold(current or workspace is None)
                row.setFont(0, font)
                if not (current or fresh or workspace in changed):
                    continue
                expanded = workspace is None or row.isExpanded()
                try:
                    entries = list_chats(history_for_workspace(core.HISTORY_DIR, workspace))
                except OSError as error:
                    self.set_history_error(f'Could not read history. {error}')
                    entries = []
                row.takeChildren()
                if current:
                    active = row
                for chat_id, name, updated in entries:
                    chat = QTreeWidgetItem(row, [name])
                    chat.setData(0, Qt.ItemDataRole.UserRole, (workspace, chat_id))
                    chat.setToolTip(0, f'{name}\n{updated:%Y-%m-%d %H:%M}')
                    if current and expanded and chat_id == self.chat['id']:
                        active = chat
                row.setExpanded(expanded)
            if active is not None:
                tree.setCurrentItem(active)

    def set_history_error(self, message):
        self.history_error.setText(message)
        self.history_error.setVisible(bool(message))

    def open_history(self):
        selected = self.history.currentItem()
        if selected is None or not self.idle():
            return
        scope = selected.data(0, Qt.ItemDataRole.UserRole)
        if scope is None:
            return
        workspace, chat_id = scope
        if workspace == self.work_directory and (chat_id is None or chat_id == self.chat['id']):
            return
        if chat_id is None:
            self.show_conversation(new_chat(), workspace, keep_draft=True)
            return
        if self.view.entry.toPlainText() or self.attachments:
            if not show_dialog(self, 'Open chat', 'Opening this chat will clear the unsent draft and attachments.',
                               action='Open chat', cancel=True):
                self.refresh_history()
                return
        try:
            chat = load_chat(history_for_workspace(core.HISTORY_DIR, workspace), chat_id)
        except (OSError, ValueError, RecursionError) as error:
            show_dialog(self, 'Could not open chat', str(error))
            self.refresh_history()
        else:
            self.show_conversation(chat, workspace)
            self.history.setFocus()

    def show_conversation(self, chat, workspace, *, keep_draft=False):
        if self.unsaved and not self.persist():
            self.refresh_history()
            return
        changed = workspace != self.work_directory
        self.work_directory = workspace
        self.history_dir = history_for_workspace(core.HISTORY_DIR, workspace)
        self.chat = chat
        self.unsaved = False
        if not keep_draft:
            self.view.entry.clear()
            self.attachments.clear()
            self.view.set_attachments(self.attachments)
        if changed:
            skill = self.view.skills.currentText()
            agent = self.view.agents.currentText()
            self.refresh_instructions(skill if skill.endswith(GLOBAL_SUFFIX) else '',
                                      agent if agent.endswith(GLOBAL_SUFFIX) else '')
            if workspace in self.history_rows:
                self.history_rows[workspace].setExpanded(True)
        self.view.scope.setText((workspace.name or str(workspace)) if workspace is not None else 'General')
        self.view.scope.setToolTip(str(workspace) if workspace is not None else 'Chats without a workspace')
        self.view.title.setText(chat['title'])
        self.view.title.setToolTip(chat['title'])
        self.view.clear()
        self.summary = chat['context']['summary']
        self.turns = [tuple(turn) for turn in chat['context']['turns']]
        latest = next((item for item in reversed(chat['messages']) if item['role'] == 'assistant'
                       and item.get('status') not in ('pending', 'queued')), {})
        pages = tuple(WebPage(url, title, '') for title, url in latest.get('sources', ()))
        self.research = Research(latest.get('topic', ''), latest.get('query', ''), pages)
        self.last_turn_used_web = bool(pages)
        prompt = None
        for index, item in enumerate(chat['messages']):
            if item['role'] == 'user':
                prompt = index
                self.view.add_prompt(item, index)
            else:
                self.view.add_reply(item, prompt)
        self.set_history_error('')
        self.refresh_history()
        self.refresh_controls()
        self.open_chat()

    def persist(self):
        self.chat['context'] = {'summary': self.summary, 'turns': self.turns}
        try:
            save_chat(self.history_dir, self.chat)
        except (OSError, RuntimeError, ValueError) as error:
            self.unsaved = True
            self.set_history_error(f'Could not save chat. {error}')
            return False
        self.unsaved = False
        self.set_history_error('')
        self.refresh_history()
        return True

    def new_conversation(self):
        if not self.idle():
            return
        if self.view.entry.toPlainText() or self.attachments:
            if not show_dialog(self, 'New chat', 'Start a new chat and clear the unsent draft and attachments?',
                               action='New chat', cancel=True):
                return
        self.show_conversation(new_chat(), self.work_directory)

    def change_chat(self, action, selection=None, destination=None):
        if not self.idle():
            return
        if selection is None:
            item = self.history.currentItem()
            selection = item.data(0, Qt.ItemDataRole.UserRole) if item else None
        if not selection or not selection[1]:
            return
        workspace, chat_id = selection
        active = workspace == self.work_directory and chat_id == self.chat['id']
        if active and self.unsaved and not self.persist():
            return
        directory = history_for_workspace(core.HISTORY_DIR, workspace)
        try:
            chat = self.chat if active else load_chat(directory, chat_id)
            if action == 'rename':
                title = ask_text(self, 'Rename chat', 'Chat title', chat['title'], 'Rename')
                if not title:
                    return
                renamed = {**chat, 'title': title[:96]}
                save_chat(directory, renamed)
                if active:
                    self.chat = renamed
                    self.view.title.setText(renamed['title'])
                    self.view.title.setToolTip(renamed['title'])
            elif action == 'delete':
                if not show_dialog(self, 'Delete chat', f'Delete “{chat["title"]}” from local history?',
                                   action='Delete chat', cancel=True, destructive=True):
                    return
                delete_chat(directory, chat)
                if active:
                    self.show_conversation(new_chat(), workspace, keep_draft=True)
                    return
            else:
                move_chat(directory, history_for_workspace(core.HISTORY_DIR, destination), chat)
                if active:
                    self.show_conversation(chat, destination, keep_draft=True)
        except (OSError, RuntimeError, ValueError, RecursionError) as error:
            show_dialog(self, f'Could not {action} chat', str(error))
        self.refresh_history((workspace, destination))

    def restore_prompt(self, index):
        if not self.idle() or not 0 <= index < len(self.chat['messages']):
            return
        prompt = self.chat['messages'][index]
        if prompt['role'] != 'user' or (self.unsaved and not self.persist()):
            return
        if (self.view.entry.toPlainText() or self.attachments) and not show_dialog(
            self, 'Restore prompt', 'Replace this draft with the earlier prompt?', action='Restore prompt', cancel=True
        ):
            return
        self.show_conversation(fork_before_prompt(self.chat, index), self.work_directory)
        self.refresh_instructions(prompt.get('skill', ''), prompt.get('agent', ''))
        self.view.entry.setPlainText(prompt['content'])
        self.view.entry.setFocus()

    def attach_files(self):
        files, _ = QFileDialog.getOpenFileNames(self, 'Attach images or documents', str(self.work_directory or Path.home()),
                                               'Supported files (*.png *.jpg *.jpeg *.webp *.bmp *.gif *.tif *.tiff *.pdf *.docx *.txt *.md);;All files (*)')
        attached = list(dict.fromkeys([*self.attachments, *(Path(file) for file in files)]))
        if len(attached) > MAX_ATTACHMENTS:
            show_dialog(self, 'Attachment limit', f'Choose up to {MAX_ATTACHMENTS} files per message.')
            return
        self.attachments = attached
        self.view.set_attachments(attached)
        self.refresh_send()
        self.view.entry.setFocus()

    def remove_attachment(self, path):
        self.attachments.remove(path)
        self.view.set_attachments(self.attachments)
        self.refresh_send()
        self.view.entry.setFocus()

    def send(self):
        text = self.view.entry.toPlainText().strip()
        if self.model is None or self.operation is not None or self.closing or self.installing or not (text or self.attachments):
            return
        files = tuple(self.attachments)
        self.view.entry.clear()
        self.attachments.clear()
        self.view.set_attachments(self.attachments)
        self.refresh_send()
        self.enqueue(text or core.ATTACHMENT_PROMPT, files, self.view.skills.currentText(), self.view.agents.currentText())

    def continue_reply(self):
        if self.model is not None and self.idle():
            self.enqueue(core.CONTINUE_PROMPT, (), NO_SKILL, self.view.agents.currentText())

    def enqueue(self, text, files, skill, agent):
        messages = self.chat['messages']
        if not messages:
            self.chat['title'] = ' '.join(text.split())[:48]
            self.view.title.setText(self.chat['title'])
            self.view.title.setToolTip(self.chat['title'])
        skill_path, agent_path = self.skills.get(skill), self.agents.get(agent)
        messages.extend((
            {'role': 'user', 'content': text, 'files': [path.name for path in files],
             'skill': skill if skill_path else '', 'agent': agent if agent_path else ''},
            {'role': 'assistant', 'content': '', 'status': 'queued', 'model': self.model_name.text()},
        ))
        self.pending.append(core.ChatRequest(text, files, skill_path, self.skill_options if skill == AUTO_SKILL else {},
                                             agent_path, self.work_directory, len(messages) - 1,
                                             self.view.effort.currentData() or ''))
        if self.model_path is not None:
            self.chat['model'] = self.model_path.name
        if self.reply_task is not None:
            self.persist()
            self.view.set_queue(len(self.pending))
        else:
            self.start_next()

    def clear_queue(self):
        if self.pending:
            del self.chat['messages'][self.pending[0].reply_index - 1:]
            self.pending.clear()
            self.persist()
        self.view.set_queue(0)
        self.refresh_controls()

    def start_next(self):
        if self.reply_task is not None or self.operation is not None or self.model is None or self.closing or not self.pending:
            return
        request = self.pending.popleft()
        self.view.set_queue(len(self.pending))
        index = request.reply_index - 1
        self.active_reply = self.chat['messages'][index + 1]
        self.active_reply['status'] = 'pending'
        self.question = request.question
        self.output = self.reply_error = self.finish_reason = ''
        self.reply_started = time.monotonic()
        self.view.follow = True
        self.view.add_prompt(self.chat['messages'][index], index)
        self.view.set_activity('Preparing reply…')
        self.active_widget = self.view.add_reply(self.active_reply, index)
        model = self.model
        context = (self.turns.copy(), self.summary, self.research, self.last_turn_used_web)

        def generate(task):
            turns, summary, research, used_web = context
            model.generate(turns, summary, request.question, request.effort, task, task.cancel, request.skill_path,
                           skill_options=request.skill_options, agent_path=request.agent_path, research=research,
                           last_turn_used_web=used_web, custom_instructions=self.instructions,
                           attachments=request.files, work_directory=request.work_directory, approve=task.approve)

        self.research = Research()
        self.last_turn_used_web = False
        self.reply_task = self.task(generate, self.on_reply)
        self.persist()
        self.refresh_controls()
        self.reply_task.start()

    def stop_reply(self):
        if self.reply_task is not None:
            self.reply_task.cancel.set()
            self.model.interrupt()
            self.view.set_activity('Stopping…')
            self.view.stop.setEnabled(False)

    def on_reply(self, event, value):
        if self.reply_task is None:
            return
        reply = self.active_reply
        if event == 'text':
            self.output += value
        elif event == 'browsing':
            if not self.reply_task.cancel.is_set():
                self.view.set_activity(f'{value or "Preparing reply…"}  ·  {time.monotonic() - self.reply_started:.1f} s')
            return
        elif event == 'research':
            self.research = value
            reply.update(topic=value.topic, query=value.query)
        elif event == 'web_sources':
            self.last_turn_used_web = True
            reused, sources = value
            reply.update(sources=sources, reused_sources=reused)
        elif event == 'skill_selected':
            reply['skill'] = value
            reply.setdefault('notices', []).append(f'Skill · {value}')
        elif event == 'compacting':
            if not self.reply_task.cancel.is_set():
                self.view.set_activity('Compacting conversation…')
            return
        elif event == 'compacted':
            self.summary, self.turns, count = value
            reply.setdefault('notices', []).append(f'Compacted {count} earlier turns into a conversation summary.')
        elif event == 'notice':
            reply.setdefault('notices', []).append(value)
        elif event == 'approval':
            action, preview, decision, ready = value
            try:
                if not self.closing and not self.reply_task.cancel.is_set():
                    dialog = CardDialog(self, action)
                    dialog.message(f'Workspace · {self.work_directory}')
                    if action == 'Run command':
                        dialog.message('This command runs with your account permissions. It can access files outside '
                                       'this folder and use the network. Review every argument.')
                    code = QPlainTextEdit()
                    code.setReadOnly(True)
                    code.setPlainText(preview)
                    code.setObjectName('settingsEditor')
                    code.setMinimumSize(510, 230)
                    dialog.body.addWidget(code)
                    dialog.actions(action, cancel=True)
                    decision.append(dialog.exec() == QDialog.DialogCode.Accepted)
                    dialog.deleteLater()
            finally:
                ready.set()
            return
        elif event == 'speed':
            reply['speed'] = f'{value:.1f} tokens/s'
        elif event == 'finish_reason':
            self.finish_reason = value
        elif event in ('done', 'error', 'cancelled'):
            # The engine emits its own `done` after reporting a generation error.
            if event == 'error':
                self.reply_error = value
                QTimer.singleShot(0, self.finish_failed_reply)
            else:
                self.finish_reply()
            return
        if not self.render_timer.isActive():
            self.render_timer.start()

    def finish_failed_reply(self):
        if self.reply_task is not None and self.reply_error:
            self.finish_reply()

    def render_active_reply(self, final=False):
        if self.active_widget is None:
            return
        if self.output and not final and not self.reply_task.cancel.is_set():
            self.view.set_activity(f'Writing reply…  ·  {time.monotonic() - self.reply_started:.1f} s')
        self.active_reply['content'] = core.visible_reply(self.output, final, self.question)
        self.active_widget.render(self.palette, busy=not final)

    def finish_reply(self):
        self.render_timer.stop()
        reply = self.active_reply
        status = ('error' if self.reply_error else 'stopped' if self.reply_task.cancel.is_set()
                  else 'length' if self.finish_reason == 'length' else 'done')
        reply.update(status=status, error=self.reply_error)
        self.render_active_reply(final=True)
        if reply['content'] and not self.reply_error:
            self.turns.append((self.question, reply['content']))
        self.active_widget = self.active_reply = None
        self.reply_task = None
        self.view.stop.setEnabled(True)
        self.view.set_activity('')
        self.persist()
        self.refresh_controls()
        QTimer.singleShot(0, self.start_next)

    def show_settings(self):
        dialog = CardDialog(self, 'Settings')
        self.settings_dialog = dialog
        self.import_buttons = []
        for title, root in (('Global', self.global_instructions), ('Workspace', self.work_directory)):
            if root is None:
                continue
            imports = QHBoxLayout()
            imports.addWidget(label(title, 'section'))
            imports.addStretch()
            for kind in ('skill', 'agent'):
                control = button(f'Add {kind}…', lambda _, k=kind, r=root: self.import_instruction(dialog, k, r))
                control.setAccessibleName(f'Add {title.lower()} {kind}')
                self.import_buttons.append(control)
                imports.addWidget(control)
            dialog.body.addLayout(imports)
            dialog.message('Available in all chats, including workspaces.' if root == self.global_instructions else str(root))
        line = QFrame()
        line.setObjectName('sectionRule')
        dialog.body.addWidget(line)
        dialog.body.addWidget(label('Updates', 'section'))
        row = QHBoxLayout()
        self.update_label = label('', 'secondary')
        self.update_label.setWordWrap(True)
        row.addWidget(self.update_label, 1)
        self.update_button = button('Check for updates', self.update_clicked)
        row.addWidget(self.update_button)
        dialog.body.addLayout(row)
        self.update_progress = ProgressBar('Update progress')
        dialog.body.addWidget(self.update_progress)
        dialog.actions('Done')
        dialog.setMinimumWidth(410)
        self.refresh_updates()
        dialog.exec()
        self.settings_dialog = None
        dialog.deleteLater()

    def import_instruction(self, dialog, kind, root):
        shared = root == self.global_instructions
        title = f'Add global {kind}' if shared else f'Add workspace {kind}'
        name, _ = QFileDialog.getOpenFileName(dialog, title, str(self.work_directory or Path.home()), 'Markdown (*.md *.MD)')
        if not name:
            return
        try:
            if shared:
                root.mkdir(parents=True, exist_ok=True)
            chosen = import_definition(root, kind + 's', Path(name))
            if shared:
                chosen += GLOBAL_SUFFIX
        except (OSError, RuntimeError, ValueError) as error:
            show_dialog(dialog, f'Could not add {kind}', str(error))
            return
        self.refresh_instructions(chosen if kind == 'skill' else self.view.skills.currentText(),
                                  chosen if kind == 'agent' else self.view.agents.currentText())

    def refresh_updates(self):
        if self.settings_dialog is None:
            return
        for control in self.import_buttons:
            control.setEnabled(self.idle())
        self.update_label.setText(self.update_status if self.packaged else f'Version {core.APP_VERSION} · Source checkout')
        self.update_button.setEnabled(self.update_task is None and (not self.available_update or self.idle()))
        self.update_progress.setVisible(self.update_task is not None)
        self.update_progress.set_progress(self.update_percent)
        self.update_button.setVisible(self.packaged)
        self.update_button.setText('Install and restart' if self.available_update else 'Check for updates')

    def update_clicked(self):
        if self.available_update is None:
            self.check_updates()
            return
        if not self.idle():
            show_dialog(self.settings_dialog, 'Update ready', 'Finish the current model task before restarting.')
            return
        update, path = self.available_update
        if not show_dialog(self.settings_dialog, 'Install update', f'Version {update.version} is ready.',
                           action='Install and restart', cancel=True):
            return
        if self.view.entry.toPlainText() or self.attachments:
            if not show_dialog(self.settings_dialog, 'Restart AI Starter', 'Restarting will clear the unsent draft and attachments.',
                               action='Restart', cancel=True):
                return
        self.settings_dialog.accept()
        self.installing = True
        self.refresh_controls()
        self.install_dialog = CardDialog(self, 'Installing update')
        self.install_dialog.message(f'Installing AI Starter {update.version}…')
        progress = ProgressBar('Installing update')
        progress.setMinimumWidth(260)
        self.install_dialog.body.addWidget(progress)
        self.install_dialog.show()

        def install(_task):
            install_update(update, path)
            return 'installed', None

        self.update_task = self.task(install, self.on_update)
        self.update_task.start()

    def check_updates(self):
        if self.update_task is not None or self.available_update or self.closing or not self.packaged:
            return
        self.update_percent = None
        self.update_status = 'Checking GitHub…'
        self.installing = False

        def check(task):
            update = find_update(core.APP_VERSION, task.cancel)
            if update is None:
                return ('current', None)
            if self.update_stage is None:
                self.update_stage = Path(mkdtemp(prefix='ai-starter-update-'))
            status = f'Downloading {update.version}…'
            task.put(('progress', (status, 0)))
            path = download_update(update, self.update_stage, task.cancel,
                                   lambda done, size: task.put(('progress', (status, done * 100 // size))))
            return ('ready', (update, path))

        self.update_task = self.task(check, self.on_update)
        self.refresh_updates()
        self.update_task.start()

    def on_update(self, event, value):
        if event == 'progress':
            self.update_status, self.update_percent = value
        else:
            self.update_task = None
            if self.install_dialog is not None:
                self.install_dialog.close()
                self.install_dialog.deleteLater()
                self.install_dialog = None
            if event == 'error':
                self.update_status = value
                if self.installing:
                    self.installing = False
                    self.available_update = None
                    self.refresh_controls()
                    show_dialog(self, 'Update failed', value)
            elif event == 'result':
                action, result = value
                if action == 'current':
                    self.update_status = f'Version {core.APP_VERSION} is up to date'
                elif action == 'ready':
                    self.available_update = result
                    self.update_status = f'Version {result[0].version} ready'
                else:
                    self.installing = False
                    self.applied_update = True
                    self.close()
        self.refresh_updates()

    def closeEvent(self, event):
        if getattr(self, 'installing', False):
            event.ignore()
            return
        if self.unsaved and not self.persist():
            if not show_dialog(self, 'Chat could not be saved', 'Close with unsaved changes?', action='Close', cancel=True):
                event.ignore()
                return
        self.cancel_tasks()
        if self.tasks:
            self.refresh_controls()
            event.ignore()
            return
        self.release_resources()
        event.accept()

    def cancel_tasks(self):
        self.closing = True
        for task in self.tasks:
            task.cancel.set()
        for model in (self.model, self.loading_model):
            if model is not None:
                model.interrupt()

    def shutdown(self):
        # A desktop session quit can bypass closeEvent and destroy live QThread children.
        self.cancel_tasks()
        for task in self.tasks:
            task.wait()
        self.release_resources()

    def release_resources(self):
        if self.loading_model is not None:
            self.loading_model.close()
            self.loading_model = None
        if self.model is not None:
            self.model.close()
            self.model = None
        if self.update_stage is not None and not (os.name == 'nt' and self.applied_update):
            shutil.rmtree(self.update_stage, ignore_errors=True)
            self.update_stage = None


def main():
    runtime_name = 'llama-server.exe' if os.name == 'nt' else 'llama-server'
    bundled = core.RESOURCE_DIR / 'llama' / runtime_name
    override = os.environ.get('AI_STARTER_LLAMA_SERVER')
    runtime = shutil.which(override) if override else str(bundled) if bundled.is_file() else shutil.which(runtime_name)
    if runtime is None:
        raise SystemExit('Install llama.cpp or set AI_STARTER_LLAMA_SERVER to its server executable.')
    app = QApplication(sys.argv)
    app.setApplicationName('AI-Starter')
    app.setApplicationDisplayName('AI Starter')
    app.setDesktopFileName('ai-starter')
    app.setStyle('Fusion')
    core.DATA_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
    lock = QLockFile(str(core.DATA_DIR / 'instance.lock'))
    lock.setStaleLockTime(0)
    name = 'ai-starter-' + sha256(os.fsencode(core.DATA_DIR.resolve())).hexdigest()[:24]
    if not lock.tryLock(0):
        if lock.error() != QLockFile.LockError.LockFailedError:
            raise SystemExit('Cannot lock the AI Starter data directory.')
        client = QLocalSocket()
        client.connectToServer(name)
        client.waitForConnected(500)
        return 0
    server = QLocalServer()
    server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
    QLocalServer.removeServer(name)
    server.listen(name)
    window = ChatWindow(runtime)

    def activate():
        while server.hasPendingConnections():
            server.nextPendingConnection().deleteLater()
        if window.isMinimized():
            window.showNormal()
        window.raise_()
        window.activateWindow()

    server.newConnection.connect(activate)
    app.aboutToQuit.connect(window.shutdown)
    window.show()
    result = app.exec()
    server.close()
    lock.unlock()
    if window.applied_update and os.name != 'nt':
        subprocess.Popen([sys.executable], env={**runtime_environment(), 'PYINSTALLER_RESET_ENVIRONMENT': '1'},
                         start_new_session=True)
    return result


if __name__ == '__main__':
    raise SystemExit(main())
