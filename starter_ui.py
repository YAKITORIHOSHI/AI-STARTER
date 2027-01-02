"""PySide6 surfaces, dialogs, and window controls for AI Starter."""

from dataclasses import dataclass
from math import cos, pi
from time import monotonic

from PySide6.QtCore import QPointF, QRectF, QTimer, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPalette, QPen, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QListView, QProgressBar, QPushButton, QScrollBar,
    QMenu, QStyle, QStyleOptionButton, QStyleOptionComboBox, QStylePainter, QVBoxLayout, QWidget,
)


@dataclass(frozen=True)
class Palette:
    background: str
    rail: str
    panel: str
    field: str
    border: str
    text: str
    muted: str
    accent: str
    bubble: str
    selected: str
    error: str
    danger: str
    shine: str
    disabled: str
    disabled_border: str


DARK = Palette('#152232', '#1e3248', '#263e56', '#182b40', '#55738f', '#f4f9ff', '#bbd0e5',
               '#a1d8ff', '#2d4b69', '#3b6083', '#f4faff', '#385677', '#3b5875', '#92aac1', '#3d566f')
LIGHT = Palette('#edf4fb', '#dae8f5', '#e4effa', '#f7fbff', '#90acc6', '#132d47', '#405f7a',
                '#145785', '#d2e6f8', '#aecfeb', '#102e4d', '#bfd8f1', '#f9fcff', '#627991', '#bdcfe0')


def stylesheet(p):
    return f"""
    QWidget {{ color: {p.text}; font-size: 14px; }}
    #conversation {{ background: {p.background}; }}
    #titleBar, #composer, #modelCard, #dialogCard, #activity {{
        background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {p.shine}, stop:0.36 {p.panel}, stop:1 {p.panel});
        border: 1px solid {p.border}; border-radius: 17px;
    }}
    #sidebar {{ background: qlineargradient(x1:0, y1:0, x2:0.65, y2:1,
        stop:0 {p.shine}, stop:0.32 {p.rail}, stop:0.8 {p.rail}, stop:1 {p.panel}); border: 1px solid {p.border}; border-radius: 18px; }}
    #titleBar {{ border-radius: 14px;
        background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {p.rail}, stop:0.72 {p.shine}, stop:1 {p.panel}); }}
    #activity {{ border-radius: 13px; }}
    #prompt {{ background: {p.bubble}; border: 1px solid {p.border}; border-radius: 17px; }}
    #heading {{ font-size: 23px; font-weight: 700; }}
    #section {{ font-size: 15px; font-weight: 700; }}
    QLabel {{ background: transparent; }}
    #secondary {{ color: {p.muted}; font-size: 12px; }}
    #error {{ color: {p.error}; }}
    #workspace {{ color: {p.accent}; font-size: 12px; }}
    #sectionRule {{ background: {p.border}; min-height: 1px; max-height: 1px; }}
    QPushButton, QToolButton, QComboBox {{
        border: 1px solid {p.border}; border-radius: 12px; padding: 6px 12px;
        background: {p.field}; font-weight: 600;
    }}
    QPushButton:enabled:hover, QToolButton:enabled:hover {{ background: {p.bubble}; }}
    QComboBox {{ combobox-popup: 0; padding: 7px 2px 7px 8px; font-size: 13px; border-radius: 9px; font-weight: 500; }}
    #composer QPushButton {{ padding-left: 10px; padding-right: 10px; }}
    QComboBox:on, QComboBox:enabled:hover {{ border-color: {p.accent}; background: {p.bubble}; }}
    QComboBox::drop-down {{ subcontrol-origin: border; subcontrol-position: top right; width: 25px;
        border: none; background: transparent; }}
    QComboBox::down-arrow {{ image: none; width: 0px; height: 0px; }}
    QPushButton:pressed, QToolButton:pressed {{ background: {p.selected}; }}
    QPushButton:focus, QToolButton:focus, QLineEdit:focus, QComboBox:focus {{ border-color: {p.accent}; }}
    #primary {{ background: {p.text}; color: {p.background}; border-color: {p.text}; }}
    #primary:enabled:hover, #primary:focus {{ background: {p.accent}; border-color: {p.accent}; }}
    QCheckBox {{ spacing: 8px; min-height: 26px; font-weight: 600; }}
    QCheckBox::indicator {{ width: 16px; height: 16px; border-radius: 5px;
        border: 1px solid {p.muted}; background: {p.field}; }}
    QCheckBox::indicator:enabled:unchecked:hover {{ background: {p.bubble}; border-color: {p.accent}; }}
    QCheckBox::indicator:checked {{
        background: #acd9fd;
        border-color: {p.accent}; }}
    QCheckBox::indicator:enabled:checked:hover {{ background: #d4ecff; }}
    QCheckBox::indicator:focus {{ border: 2px solid {p.text}; width: 14px; height: 14px; }}
    #danger {{ color: {p.error}; background: {p.danger}; }}
    #nav {{ text-align: left; background: transparent; border-color: transparent; padding: 7px 10px; }}
    #nav:enabled:hover, #nav:focus {{ border-color: {p.border}; background: {p.panel}; }}
    QPushButton:disabled, QToolButton:disabled, QComboBox:disabled, QCheckBox::indicator:disabled,
    #primary:disabled, #danger:disabled {{
        color: {p.disabled}; background: {p.rail}; border-color: {p.disabled_border};
    }}
    #nav:disabled {{ color: {p.disabled}; background: transparent; border-color: transparent; }}
    QCheckBox:disabled, QMenu::item:disabled, QTreeWidget:disabled, QHeaderView::section:disabled {{
        color: {p.disabled};
    }}
    #chromeButton, #messageActions, #compact {{ padding: 2px 8px; border-radius: 9px; }}
    #messageActions {{ font-size: 16px; padding: 0px 6px; }}
    #messageActions::menu-indicator {{ image: none; width: 0px; }}
    QFrame#dropdownPopup {{ background: transparent; border: none; padding: 0; }}
    QComboBox QAbstractItemView, QMenu {{ background: {p.panel}; border: 1px solid {p.border};
        padding: 4px; selection-background-color: {p.selected}; }}
    QComboBox QAbstractItemView {{ outline: none; padding: 5px; border-radius: 11px;
        selection-color: {p.text}; background-color: {p.rail}; }}
    QComboBox QAbstractItemView::item {{ min-height: 24px; padding: 5px 10px; border-radius: 7px; }}
    QComboBox QAbstractItemView::item:hover {{ background: {p.bubble}; }}
    QComboBox QAbstractItemView::item:selected {{ background: {p.selected}; color: {p.text}; }}
    QMenu::separator {{ height: 1px; background: {p.border}; margin: 4px 8px; }}
    QMenu::item {{ padding: 6px 16px; border-radius: 6px; }}
    QMenu::item:enabled:selected {{ background: {p.selected}; }}
    QMenu#popupMenu {{ background: {p.rail}; padding: 5px; border-radius: 12px; }}
    QMenu#popupMenu::item {{ padding: 8px 30px 8px 10px; border-radius: 7px; }}
    QMenu#popupMenu::icon {{ padding-left: 6px; }}
    QPlainTextEdit, QTextEdit, QTextBrowser, QLineEdit {{ border: none; background: transparent;
        selection-background-color: {p.selected}; selection-color: {p.text}; }}
    QLineEdit, #settingsEditor {{ background: {p.field}; border: 1px solid {p.border}; border-radius: 9px; padding: 6px; }}
    QTreeWidget, QScrollArea {{ background: transparent; border: none; outline: none; }}
    QTreeWidget::item {{ padding: 4px; height: 24px; border-radius: 8px; }}
    QTreeWidget::item:enabled:hover {{ background: {p.panel}; }}
    QTreeWidget::item:enabled:selected {{ background: {p.selected}; color: {p.text}; }}
    QTreeWidget::item:disabled {{ color: {p.disabled}; }}
    QTreeWidget::item:disabled:selected {{ background: {p.disabled_border}; }}
    #workspaceTree {{ selection-background-color: transparent; }}
    #workspaceTree::item:selected {{ background: transparent; }}
    #modelList::item {{ border-radius: 0px; }}
    QHeaderView::section {{ background: {p.panel}; color: {p.muted}; border: none; padding: 8px; }}
    QScrollBar {{ background: transparent; border: none; }}
    QScrollBar:vertical {{ width: 11px; }}
    QScrollBar:horizontal {{ height: 10px; }}
    QScrollBar::handle {{ background: {p.border}; border: 2px solid transparent; border-radius: 5px; min-height: 20px; }}
    QScrollBar[hoverReveal="true"]::handle {{ background: transparent; }}
    QScrollBar[hoverReveal="true"][hovered="true"]::handle {{ background: {p.border}; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ width: 0px; height: 0px; }}
    QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
    QProgressBar {{ color: {p.accent}; background: transparent; border: none; font-weight: 600; font-size: 12px; }}
    """


def label(text='', name=None):
    item = QLabel(text)
    item.setTextFormat(Qt.TextFormat.PlainText)
    if name:
        item.setObjectName(name)
    return item


def button(text, callback, name=None):
    item = QPushButton(text)
    if name:
        item.setObjectName(name)
    item.clicked.connect(callback)
    return item


class PopupMenu(QMenu):
    def __init__(self, parent, title=''):
        super().__init__(title, parent)
        self.setObjectName('popupMenu')
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)


def history_icon(name, palette):
    path = {
        'pin': 'M5 2h6l-1 5 3 3H3l3-3Z M8 10v5',
        'folder': 'M1 4q0-1 1-1h4l2 2h6q1 0 1 1v6q0 1-1 1H2q-1 0-1-1Z',
        'rename': 'M2 14l1-4 8-8 3 3-8 8Z M9 4l3 3',
        'delete': 'M2 4h12 M6 2h4 M4 4l1 10h6l1-10 M8 7v4',
        'recent': 'M8 1.5a6.5 6.5 0 1 0 .01 0 M8 4v4l3 2',
    }[name]
    ink = palette.error if name == 'delete' else palette.accent
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16">'
           f'<path d="{path}" fill="none" stroke="{ink}" stroke-width="1.4" '
           'stroke-linecap="round" stroke-linejoin="round"/></svg>')
    pixmap = QPixmap(48, 48)
    pixmap.setDevicePixelRatio(3)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    QSvgRenderer(svg.encode()).render(painter, QRectF(0, 0, 16, 16))
    painter.end()
    return QIcon(pixmap)


def appearance_icon(light, color):
    pixmap = QPixmap(48, 48)
    pixmap.setDevicePixelRatio(3)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QPen(QColor(color), 1.3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    if light:
        painter.drawEllipse(QRectF(4.8, 4.8, 6.4, 6.4))
        painter.translate(8, 8)
        for _ in range(8):
            painter.drawLine(QPointF(0, -5.5), QPointF(0, -7))
            painter.rotate(45)
    else:
        moon = QPainterPath(QPointF(14, 9.8))
        moon.cubicTo(9.4, 10.8, 6, 7, 7, 2)
        moon.cubicTo(3.6, 2.9, 1.7, 5.9, 2.8, 9.8)
        moon.cubicTo(4.6, 14.8, 11.1, 15.1, 14, 9.8)
        moon.closeSubpath()
        painter.drawPath(moon)
    painter.end()
    return QIcon(pixmap)


class ProgressBar(QProgressBar):
    def __init__(self, name):
        super().__init__()
        self.setAccessibleName(name)
        self.setFixedHeight(18)
        self.timer = QTimer(self)
        self.timer.setInterval(40)
        self.timer.timeout.connect(self.update)
        self.set_progress()

    def set_progress(self, percent=None):
        self.setRange(0, 0 if percent is None else 100)
        if percent is not None:
            self.setValue(percent)
            self.timer.stop()
        elif self.isVisible() and self.style().styleHint(QStyle.StyleHint.SH_Widget_Animate):
            self.timer.start()

    def showEvent(self, event):
        super().showEvent(event)
        if not self.maximum():
            self.set_progress()

    def hideEvent(self, event):
        self.timer.stop()
        super().hideEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        ink = self.palette().windowText().color()
        width = self.width()
        if self.maximum():
            painter.setPen(ink)
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, self.text())
            painter.setPen(Qt.PenStyle.NoPen)
            width -= self.fontMetrics().horizontalAdvance('100%') + 10
        count = max(1, width // (6 if width < 100 else 10))
        step = width / count
        phase = monotonic() / 2.1 if self.timer.isActive() else 0.5
        for i in range(count):
            position = (i + 0.5) / count
            if self.maximum():
                level = min(1, max(0, self.value() * count / 100 - i))
            else:
                level = (0.5 + 0.5 * cos(2 * pi * (position - phase))) ** 6
            height = 4 + 10 * level
            ink.setAlphaF(0.24 + 0.76 * level)
            painter.setBrush(ink)
            painter.drawRoundedRect(QRectF(i * step + 1.2, (self.height() - height) / 2,
                                           step - 2.4, height), 2, 2)
        painter.end()


class CheckBox(QCheckBox):
    def paintEvent(self, event):
        super().paintEvent(event)
        if not self.isChecked():
            return
        option = QStyleOptionButton()
        self.initStyleOption(option)
        box = self.style().subElementRect(QStyle.SubElement.SE_CheckBoxIndicator, option, self)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.translate(QRectF(box).center())
        ink = QColor('#122942') if self.isEnabled() else option.palette.color(QPalette.ColorRole.WindowText)
        painter.setPen(QPen(ink, 2.1, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        tick = QPainterPath(QPointF(-4, 0))
        tick.lineTo(-1, 3)
        tick.lineTo(4.5, -3)
        painter.drawPath(tick)
        painter.end()


class Dropdown(QComboBox):
    def __init__(self):
        super().__init__()
        view = QListView()
        view.setMouseTracking(True)
        view.setVerticalScrollBar(HoverBar(view))
        view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setView(view)
        self.setMaxVisibleItems(8)
        popup = view.window()
        popup.setObjectName('dropdownPopup')
        popup.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.currentTextChanged.connect(self.setToolTip)

    def showPopup(self):
        view = self.view()
        view.setMinimumWidth(min(380, max(210, view.sizeHintForColumn(0) + 32, self.width())))
        super().showPopup()

    def paintEvent(self, event):
        option = QStyleOptionComboBox()
        self.initStyleOption(option)
        painter = QStylePainter(self)
        painter.drawComplexControl(QStyle.ComplexControl.CC_ComboBox, option)
        field = self.style().subControlRect(QStyle.ComplexControl.CC_ComboBox, option,
                                            QStyle.SubControl.SC_ComboBoxEditField, self)
        option.currentText = self.fontMetrics().elidedText(option.currentText, Qt.TextElideMode.ElideRight,
                                                           max(0, field.width() - 4))
        painter.drawControl(QStyle.ControlElement.CE_ComboBoxLabel, option)
        arrow = self.style().subControlRect(QStyle.ComplexControl.CC_ComboBox, option,
                                            QStyle.SubControl.SC_ComboBoxArrow, self)
        x, y = arrow.center().x(), arrow.center().y()
        chevron = QPainterPath(QPointF(x - 4, y - 1.5))
        chevron.lineTo(x, y + 2)
        chevron.lineTo(x + 4, y - 1.5)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        ink = option.palette.color(QPalette.ColorRole.ButtonText)
        painter.setPen(QPen(ink, 1.3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        if self.view().isVisible():
            painter.translate(2 * x, 2 * y)
            painter.rotate(180)
        painter.drawPath(chevron)
        painter.end()


class HoverBar(QScrollBar):
    def __init__(self, parent):
        super().__init__(Qt.Orientation.Vertical, parent)
        self.setProperty('hoverReveal', True)

    def update_hover(self, active):
        self.setProperty('hovered', active)
        self.style().unpolish(self)
        self.style().polish(self)
        self.update()

    def enterEvent(self, event):
        self.update_hover(True)
        super().enterEvent(event)

    def leaveEvent(self, event):
        if not self.isSliderDown():
            self.update_hover(False)
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        self.update_hover(self.underMouse())


class TitleBar(QFrame):
    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            window = self.window()
            if not window.isMaximized() and window.windowHandle().startSystemMove():
                return
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            window = self.window()
            window.showNormal() if window.isMaximized() else window.showMaximized()


class ResizeEdge(QWidget):
    def __init__(self, parent, edges, cursor):
        super().__init__(parent)
        self.edges = edges
        self.setCursor(cursor)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.window().windowHandle().startSystemResize(self.edges):
            event.accept()
        else:
            super().mousePressEvent(event)


class CardDialog(QDialog):
    def __init__(self, parent, title):
        super().__init__(parent, Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setWindowTitle(title)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setModal(True)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        card = QFrame()
        card.setObjectName('dialogCard')
        outer.addWidget(card)
        self.body = QVBoxLayout(card)
        self.body.setContentsMargins(24, 19, 24, 20)
        self.body.setSpacing(11)
        self.body.addWidget(label(title, 'heading'))

    def message(self, text):
        text_label = label(text, 'secondary')
        text_label.setWordWrap(True)
        text_label.setMaximumWidth(455)
        text_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.body.addWidget(text_label)

    def actions(self, text, *, cancel=False, danger=False):
        row = QHBoxLayout()
        row.addStretch()
        if cancel:
            cancel_button = button('Cancel', self.reject)
            row.addWidget(cancel_button)
            cancel_button.setDefault(True)
            cancel_button.setFocus()
        action = button(text, self.accept, 'danger' if danger else 'primary')
        row.addWidget(action)
        if not cancel:
            action.setDefault(True)
        self.body.addLayout(row)


def show_dialog(parent, title, message, action='Close', cancel=False, destructive=False):
    dialog = CardDialog(parent, title)
    dialog.message(message)
    dialog.actions(action, cancel=cancel, danger=destructive)
    return dialog.exec() == QDialog.DialogCode.Accepted


def ask_text(parent, title, name, initial='', action='Save'):
    dialog = CardDialog(parent, title)
    dialog.body.addWidget(label(name, 'secondary'))
    field = QLineEdit(initial)
    field.setMinimumWidth(300)
    dialog.body.addWidget(field)
    dialog.actions(action, cancel=True)
    field.setFocus()
    field.selectAll()
    field.returnPressed.connect(dialog.accept)
    return field.text().strip() if dialog.exec() == QDialog.DialogCode.Accepted else None
