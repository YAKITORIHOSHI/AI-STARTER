"""Qt transcript and composer for AI Starter."""

from html import escape

from markdown_it import MarkdownIt
from PySide6.QtCore import QTimer, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QFontMetrics, QPixmap, QTextOption
from PySide6.QtWidgets import (
    QApplication, QComboBox, QFrame, QHBoxLayout, QLabel, QMenu, QPlainTextEdit,
    QProgressBar, QScrollArea, QSizePolicy, QTextBrowser, QToolButton, QVBoxLayout, QWidget,
)

from starter_ui import DARK, CheckBox, Dropdown, HoverBar, button, label

AUTO_SKILL = 'Auto skill'
NO_SKILL = 'No skill'
NO_AGENT = 'No agent'


def render_code(tokens, index, _options, state):
    token = tokens[index]
    codes = state.setdefault('codes', [])
    codes.append(token.content)
    language = escape(token.info.split()[0] if token.info.strip() else 'Code')
    return (f'<table class="code" width="100%" cellspacing="0" cellpadding="6"><tr><th align="left">{language}</th>'
            f'<th align="right"><a href="ai-starter-copy:{len(codes) - 1}">Copy code</a></th></tr>'
            f'<tr><td colspan="2"><pre>{escape(token.content)}</pre></td></tr></table><p></p>')


MARKDOWN = MarkdownIt('commonmark', {'html': False}).enable(['table', 'strikethrough'])
MARKDOWN.renderer.rules['fence'] = render_code
MARKDOWN.renderer.rules['code_block'] = render_code


class MessageText(QTextBrowser):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setOpenLinks(False)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        self.setMinimumWidth(0)
        self.document().setDocumentMargin(0)
        option = self.document().defaultTextOption()
        option.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        self.document().setDefaultTextOption(option)
        self.document().documentLayout().documentSizeChanged.connect(self.fit_height)

    def fit_height(self, *_):
        height = max(int(self.fontMetrics().height()), round(self.document().size().height() + 1))
        height = min(height, 16777215)
        if self.height() != height or self.minimumHeight() != height:
            self.setFixedHeight(height)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit_height()

    def wheelEvent(self, event):
        event.ignore()

    def loadResource(self, _kind, _name):
        return None


class Composer(QPlainTextEdit):
    send = Signal()

    def __init__(self):
        super().__init__()
        self.setPlaceholderText('Message…  (Shift+Enter for a new line)')
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setTabChangesFocus(True)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.textChanged.connect(self.fit_height)
        self.fit_height()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
            self.send.emit()
            return
        super().keyPressEvent(event)

    def fit_height(self):
        lines = sum(max(1, block.layout().lineCount()) for block in self.blocks())
        self.setFixedHeight(self.fontMetrics().lineSpacing() * min(8, lines) + 10)

    def blocks(self):
        block = self.document().begin()
        while block.isValid():
            yield block
            block = block.next()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if event.oldSize().width() != event.size().width():
            self.fit_height()


def actions_button(parent, name):
    control = QToolButton(parent)
    control.setObjectName('messageActions')
    control.setText('⋯')
    control.setAccessibleName(name)
    control.setToolTip(name)
    menu = QMenu(control)
    control.setMenu(menu)
    control.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
    return control, menu


class Reply(QWidget):
    def __init__(self, data, prompt_index, restore_prompt, continue_reply):
        super().__init__()
        self.data = data
        self.codes = []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(1, 1, 3, 4)
        layout.setSpacing(6)
        self.approach = label('', 'secondary')
        self.approach.setWordWrap(True)
        self.approach.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.approach)
        header = QHBoxLayout()
        self.model_label = label(data.get('model') or 'Assistant', 'secondary')
        header.addWidget(self.model_label)
        self.actions, menu = actions_button(self, 'Reply actions')
        self.copy_action = menu.addAction('Copy reply', lambda: QApplication.clipboard().setText(self.data['content']))
        self.restore_action = (menu.addAction('Restore prompt', lambda: restore_prompt(prompt_index))
                               if prompt_index is not None else None)
        header.addWidget(self.actions)
        header.addStretch()
        layout.addLayout(header)
        self.text = MessageText()
        self.text.anchorClicked.connect(self.open_link)
        layout.addWidget(self.text)
        self.sources = MessageText()
        self.sources.anchorClicked.connect(self.open_link)
        layout.addWidget(self.sources)
        self.speed = label('', 'secondary')
        layout.addWidget(self.speed)
        self.continue_button = button('Continue', continue_reply, 'compact')
        layout.addWidget(self.continue_button, 0, Qt.AlignmentFlag.AlignLeft)
        self.setMinimumWidth(0)

    def open_link(self, url):
        if url.scheme() in ('http', 'https'):
            QDesktopServices.openUrl(url)
        elif url.scheme() == 'ai-starter-copy' and url.path().isdigit():
            index = int(url.path())
            if index < len(self.codes):
                QApplication.clipboard().setText(self.codes[index])

    def render(self, palette, thinking, *, latest=True, busy=False):
        reply = self.data
        sources = [] if busy else reply.get('sources', [])
        notes = reply.get('notices', [])
        if sources or notes:
            caption = 'Earlier web sources' if reply.get('reused_sources') else 'Web sources'
            references = [f'<b>{caption}</b><br>'] if sources else []
            for i, (title, url) in enumerate(sources, 1):
                href = escape(url, quote=True)
                references.append(f'[{i}] <a href="{href}" style="color:{palette.accent}">{escape(title)}</a><br>')
            references.extend(escape(note) + '<br>' for note in notes)
            self.sources.setHtml(f'<span style="color:{palette.muted}">{"".join(references)}</span>')
            self.sources.fit_height()
        self.sources.setVisible(bool(sources or notes))
        approach = reply.get('approach', '')
        self.approach.setText(f'Approach\n{approach}')
        self.approach.setVisible(thinking and bool(approach))
        content = reply['content']
        css = f'''<style>body {{ color:{palette.text}; }} a {{ color:{palette.accent}; }}
        th {{ background-color:{palette.bubble}; }} td {{ border:1px solid {palette.border}; }}
        pre, code {{ background-color:{palette.rail}; white-space:pre-wrap; }}
        blockquote {{ color:{palette.muted}; }}</style>'''
        state = {}
        html = MARKDOWN.render(content, state).replace('<table>', '<table width="100%" cellspacing="0" cellpadding="6">')
        self.codes = state.get('codes', [])
        status = reply.get('status')
        finished = not busy and status not in ('pending', 'queued')
        self.actions.setVisible(finished)
        self.speed.setText(reply.get('speed', ''))
        self.speed.setVisible(finished and bool(self.speed.text()))
        if status == 'error':
            html += f'<p style="color:{palette.error}">{escape(reply.get("error", "The reply failed."))}</p>'
        elif status in ('stopped', 'length'):
            html += f'<p style="color:{palette.muted}">{"Stopped" if status == "stopped" else "Reply reached the context limit."}</p>'
        elif not content and status in ('queued', 'pending') and not busy:
            html = '<p>This reply did not finish.</p>'
        self.text.setHtml(css + html)
        self.text.fit_height()
        self.copy_action.setEnabled(finished and bool(content))
        if self.restore_action is not None:
            self.restore_action.setEnabled(not busy)
        self.continue_button.setVisible(latest and status == 'length' and not busy)


class ChatView(QWidget):
    send = Signal()

    def __init__(self, logo, attach, remove_attachment, stop, clear_queue, restore_prompt, continue_reply):
        super().__init__()
        self.setObjectName('conversation')
        self.palette = DARK
        self.restore_prompt = restore_prompt
        self.continue_reply = continue_reply
        self.remove_attachment = remove_attachment
        self.prompts = []
        self.replies = []
        self.follow = True
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 3)
        layout.setSpacing(9)
        self.title = label('New chat', 'heading')
        self.title.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        layout.addWidget(self.title)
        self.scope = label('General', 'workspace')
        self.scope.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        layout.addWidget(self.scope)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setVerticalScrollBar(HoverBar(self.scroll))
        bar = self.scroll.verticalScrollBar()
        bar.valueChanged.connect(lambda value: setattr(self, 'follow', value >= bar.maximum() - 8))
        bar.rangeChanged.connect(lambda _min, maximum: bar.setValue(maximum) if self.follow else None)
        self.timeline = QWidget()
        self.timeline.setObjectName('conversation')
        self.rows = QVBoxLayout(self.timeline)
        self.rows.setContentsMargins(3, 8, 5, 6)
        self.rows.setSpacing(13)
        self.rows.addStretch()
        self.scroll.setWidget(self.timeline)
        layout.addWidget(self.scroll, 1)
        self.welcome = QWidget()
        welcome = QVBoxLayout(self.welcome)
        welcome.addStretch(2)
        mark = QLabel()
        mark.setPixmap(QPixmap(str(logo)).scaled(88, 88, Qt.AspectRatioMode.KeepAspectRatio,
                                               Qt.TransformationMode.SmoothTransformation))
        welcome.addWidget(mark, 0, Qt.AlignmentFlag.AlignHCenter)
        welcome.addWidget(label('Start a conversation', 'heading'), 0, Qt.AlignmentFlag.AlignHCenter)
        welcome.addStretch(3)
        layout.insertWidget(2, self.welcome, 1)
        self.activity = QFrame()
        self.activity.setObjectName('activity')
        active = QHBoxLayout(self.activity)
        active.setContentsMargins(9, 4, 9, 4)
        busy = QProgressBar()
        busy.setRange(0, 0)
        busy.setTextVisible(False)
        busy.setFixedSize(45, 6)
        active.addWidget(busy)
        self.status = label('', 'secondary')
        active.addWidget(self.status)
        layout.addWidget(self.activity, 0, Qt.AlignmentFlag.AlignLeft)
        self.activity.hide()
        self.composer = QFrame()
        self.composer.setObjectName('composer')
        form = QVBoxLayout(self.composer)
        form.setContentsMargins(13, 8, 13, 8)
        form.setSpacing(5)
        self.attachment_scroll = QScrollArea()
        self.attachment_scroll.setWidgetResizable(True)
        self.attachment_scroll.setFixedHeight(36)
        self.attachment_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.attachment_scroll.viewport().setAutoFillBackground(False)
        strip = QWidget()
        strip.setStyleSheet('background: transparent;')
        self.chips = QHBoxLayout(strip)
        self.chips.setContentsMargins(0, 0, 0, 0)
        self.attachment_scroll.setWidget(strip)
        form.addWidget(self.attachment_scroll)
        self.attachment_scroll.hide()
        self.entry = Composer()
        self.entry.send.connect(self.send.emit)
        form.addWidget(self.entry)
        controls = QHBoxLayout()
        self.attach = button('+ Attach', attach)
        controls.addWidget(self.attach)
        self.skills, self.agents = Dropdown(), Dropdown()
        for field, name in ((self.skills, 'Skill'), (self.agents, 'Agent')):
            field.setAccessibleName(name)
            field.setMinimumContentsLength(12 if name == 'Skill' else 7)
            field.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            field.setMaximumWidth(162 if name == 'Skill' else 120)
            controls.addWidget(field)
        self.thinking = CheckBox('Thinking')
        self.thinking.setChecked(True)
        self.thinking.toggled.connect(self.refresh_replies)
        controls.addWidget(self.thinking)
        controls.addStretch()
        self.stop = button('Stop', stop, 'danger')
        controls.addWidget(self.stop)
        self.stop.hide()
        self.send_button = button('Send', self.send.emit, 'primary')
        controls.addWidget(self.send_button)
        form.addLayout(controls)
        self.queue = QWidget()
        queued = QHBoxLayout(self.queue)
        queued.setContentsMargins(0, 0, 0, 0)
        self.queue_count = label('', 'secondary')
        queued.addWidget(self.queue_count)
        queued.addStretch()
        queued.addWidget(button('Clear queue', clear_queue, 'compact'))
        form.addWidget(self.queue)
        self.queue.hide()
        layout.addWidget(self.composer)
        self.set_scope({}, {}, False)
        self.scroll.hide()

    def set_scope(self, skills, agents, workspace, skill='', agent=''):
        for field, values, chosen, empty, defaults in (
            (self.skills, skills, skill, 'Skill', (AUTO_SKILL, NO_SKILL)),
            (self.agents, agents, agent, 'Agent', (NO_AGENT,)),
        ):
            field.clear()
            field.addItems([*defaults, *values] if values else [defaults[-1] if workspace else empty])
            field.setEnabled(bool(values))
            if chosen and field.findText(chosen) >= 0:
                field.setCurrentText(chosen)

    def set_attachments(self, files):
        while self.chips.count():
            item = self.chips.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        for path in files:
            chip = button(f'{path.name[:16]}  ×', lambda _, path=path: self.remove_attachment(path), 'compact')
            chip.setToolTip(str(path))
            self.chips.addWidget(chip)
        self.chips.addStretch()
        self.attachment_scroll.setVisible(bool(files))

    def set_queue(self, count):
        self.queue_count.setText(f'{count} queued')
        self.queue.setVisible(bool(count))

    def set_activity(self, text):
        self.status.setText(text)
        self.activity.setVisible(bool(text))
        self.stop.setVisible(bool(text))

    def clear(self):
        while self.rows.count() > 1:
            self.rows.takeAt(0).widget().deleteLater()
        self.prompts.clear()
        self.replies.clear()
        self.follow = True
        self.welcome.show()
        self.scroll.hide()

    def append(self, row):
        self.welcome.hide()
        self.scroll.show()
        self.rows.insertWidget(self.rows.count() - 1, row)

    def add_prompt(self, data, index):
        row = QWidget()
        line = QHBoxLayout(row)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(5)
        line.addStretch()
        bubble = QFrame()
        bubble.setObjectName('prompt')
        body = QVBoxLayout(bubble)
        body.setContentsMargins(12, 8, 12, 8)
        body.setSpacing(4)
        content = MessageText()
        content.setAccessibleName('Your prompt')
        content.setPlainText(data['content'])
        body.addWidget(content)
        metadata = []
        for name in ('skill', 'agent'):
            if data.get(name):
                metadata.append(f'{name.capitalize()} · {data[name]}')
        if data.get('files'):
            metadata.append('Files · ' + ', '.join(data['files']))
        if metadata:
            details = label('\n'.join(metadata), 'secondary')
            details.setWordWrap(True)
            body.addWidget(details)
        action, menu = actions_button(row, 'Prompt actions')
        restore = menu.addAction('Restore prompt', lambda: self.restore_prompt(index))
        line.addWidget(action, 0, Qt.AlignmentFlag.AlignTop)
        line.addWidget(bubble)
        measure = QFontMetrics(content.font())
        width = max(measure.horizontalAdvance(item.expandtabs()) for item in data['content'].split('\n'))
        self.prompts.append((bubble, width, restore))
        content.fit_height()
        self.append(row)
        self.resize_prompts()
        return content

    def add_reply(self, data, index):
        if self.replies:
            self.replies[-1].continue_button.hide()
        reply = Reply(data, index, self.restore_prompt, self.continue_reply)
        self.replies.append(reply)
        self.append(reply)
        reply.render(self.palette, self.thinking.isChecked(), busy=not self.activity.isHidden())
        return reply

    def refresh_replies(self, *_):
        for index, reply in enumerate(self.replies):
            reply.render(self.palette, self.thinking.isChecked(), latest=index == len(self.replies) - 1,
                         busy=self.activity.isVisible() and reply is self.replies[-1])

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if event.oldSize().width() != event.size().width():
            self.resize_prompts()

    def resize_prompts(self):
        limit = max(100, int((self.width() - 32) * 0.72))
        for bubble, width, _action in self.prompts:
            bubble.setFixedWidth(max(48, min(limit, width + 28)))
