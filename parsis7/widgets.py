"""Reusable visual components for the approved Parsis7 light theme."""

from __future__ import annotations
from collections.abc import Callable, Iterable, Sequence

from PySide6.QtCore import Qt, QSize, QRectF
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPixmap, QIcon
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QWidget,
    QFrame,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
    QComboBox,
    QLineEdit,
    QAbstractItemView,
)

from .core import format_amount, period_title

BG = "#F4F6F3"
PANEL = "#FFFFFF"
BORDER = "#DFE5E0"
TEXT = "#23322F"
MUTED = "#61736D"
TEAL = "#117C67"
BLUE = "#507BA7"
AMBER = "#9E621E"
PURPLE = "#7556A1"
RTL = Qt.LayoutDirection.RightToLeft
RIGHT = (
    Qt.AlignmentFlag.AlignRight
    | Qt.AlignmentFlag.AlignAbsolute
    | Qt.AlignmentFlag.AlignVCenter
)
CENTER = Qt.AlignmentFlag.AlignCenter
ICONS = {
    "grid": '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
    "building": '<rect x="5" y="3" width="14" height="18" rx="2"/><path d="M9 7h1m4 0h1M9 11h1m4 0h1M9 15h1m4 0h1M10 21v-3h4v3"/>',
    "wallet": '<rect x="3" y="5" width="18" height="14" rx="3"/><path d="M21 10h-5a2 2 0 0 0 0 4h5M17 12h.1"/>',
    "receipt": '<path d="M5 3h14v18l-3-2-4 2-4-2-3 2zM9 8h6m-6 4h6m-6 4h3"/>',
    "chart": '<path d="M4 3v17h17M8 16v-4m5 4V8m5 8V5"/>',
    "settings": '<circle cx="12" cy="12" r="3"/><path d="M12 2v4m0 12v4M2 12h4m12 0h4M5 5l3 3m8 8 3 3M19 5l-3 3m-8 8-3 3"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "clock": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    "download": '<path d="M12 3v12m-5-5 5 5 5-5M5 17v4h14v-4"/>',
    "calendar": '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M8 3v4m8-4v4M3 10h18"/>',
}
STYLE = """
QWidget#root {background:#F4F6F3;color:#23322F;} QDialog {background:#F4F6F3;}
QFrame#top {background:white;border-bottom:1px solid #DFE5E0;}
QFrame#panel {background:white;border:1px solid #DFE5E0;border-radius:13px;}
QFrame#soft {background:#EDF4EF;border:1px solid #DFE5E0;border-radius:9px;}
QScrollArea {border:0;background:transparent;} QWidget#scroll_body {background:#F4F6F3;}
QPushButton {color:#23322F;background:#EDF3EF;border:1px solid #DCE5DF;border-radius:8px;padding:0 12px;font-size:12px;font-weight:bold;}
QPushButton:hover {background:#DEEDE4;} QPushButton:focus {border:1px solid #117C67;}
QPushButton:disabled {color:#83918B;background:#F1F3F2;}
QPushButton#primary {background:#117C67;color:white;border:1px solid #117C67;}
QPushButton#primary:hover {background:#0D6757;} QPushButton#primary:disabled {background:#8DAFA5;border-color:#8DAFA5;color:white;}
QPushButton#nav {background:white;color:#61736D;border:1px solid transparent;}
QPushButton#nav:hover {background:#F1F6F3;}
QPushButton#nav_active {background:#DCEFE7;color:#117C67;border:1px solid #DCEFE7;}
QLineEdit,QComboBox,QTextEdit,QSpinBox,QDoubleSpinBox {background:white;color:#23322F;border:1px solid #D9E2DC;
 border-radius:8px;padding:7px 9px;font-size:13px;}
QLineEdit:focus,QComboBox:focus,QTextEdit:focus,QSpinBox:focus,QDoubleSpinBox:focus {border:1px solid #117C67;}
QComboBox QAbstractItemView {background:white;color:#23322F;selection-background-color:#DCEFE7;selection-color:#23322F;}
QCheckBox {color:#23322F;spacing:7px;}
QTableWidget {background:white;alternate-background-color:#F5F8F6;border:1px solid #DFE5E0;border-radius:7px;color:#23322F;}
QTableWidget::item {padding:4px;border:0;} QTableWidget::item:selected {color:#23322F;background:#DCEFE7;}
QHeaderView::section {background:#EAF1ED;color:#425B50;border:0;padding:7px;font-size:12px;font-weight:bold;}
QScrollBar:vertical {background:#F4F6F3;width:10px;margin:0;border:0;} QScrollBar::handle:vertical {background:#BDD0C5;min-height:26px;border-radius:5px;} QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0;} QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical {background:none;} QGroupBox {color:#23322F;} QProgressBar {border:0;border-radius:4px;background:#EAF1ED;color:#23322F;}
QProgressBar::chunk {background:#117C67;border-radius:4px;}
"""


def icon(name: str, color: str = MUTED) -> QIcon:
    if not name:
        return QIcon()
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">{ICONS[name]}</svg>'
    px = QPixmap(20, 20)
    px.fill(Qt.GlobalColor.transparent)
    p = QPainter(px)
    try:
        QSvgRenderer(svg.encode()).render(p)
    finally:
        p.end()
    return QIcon(px)


def vbox(
    widget: QWidget | None = None,
    margins: tuple[int, int, int, int] = (0, 0, 0, 0),
    spacing: int = 10,
) -> QVBoxLayout:
    v = QVBoxLayout(widget) if widget is not None else QVBoxLayout()
    v.setContentsMargins(*margins)
    v.setSpacing(spacing)
    return v


def label(
    text: str,
    size: int = 13,
    color: str = TEXT,
    bold: bool = False,
    align: Qt.AlignmentFlag = RIGHT,
) -> QLabel:
    w = QLabel(text)
    w.setTextFormat(Qt.TextFormat.PlainText)
    w.setAlignment(align)
    w.setStyleSheet(
        f"color:{color};font-size:{size}px;font-weight:{700 if bold else 400};background:transparent;border:0"
    )
    return w


def button(
    text: str,
    action: Callable[[], None] | None = None,
    glyph: str = "",
    *,
    kind: str = "",
) -> QPushButton:
    b = QPushButton(text)
    b.setObjectName(kind)
    b.setFixedHeight(37)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    if glyph:
        b.setIcon(icon(glyph, "#FFFFFF" if kind == "primary" else MUTED))
        b.setIconSize(QSize(18, 18))
    if action is not None:
        b.clicked.connect(lambda _checked=False: action())
    return b


def panel(
    title: str = "", detail: str = "", *, soft: bool = False
) -> tuple[QFrame, QVBoxLayout]:
    p = QFrame()
    p.setObjectName("soft" if soft else "panel")
    p.setLayoutDirection(RTL)
    v = vbox(p, (15, 13, 15, 13), 9)
    if title:
        v.addWidget(label(title, 16, TEXT, True))
    if detail:
        subtitle = label(detail, 12, MUTED)
        subtitle.setWordWrap(True)
        v.addWidget(subtitle)
    return p, v


def metric(title: str, amount: str, note: str, color: str, glyph: str) -> QWidget:
    p, v = panel()
    p.setMinimumWidth(148)
    p.setFixedHeight(107)
    h = QHBoxLayout()
    h.addWidget(label(title, 12, MUTED, True))
    h.addStretch()
    ic = QLabel()
    ic.setPixmap(icon(glyph, color).pixmap(18, 18))
    ic.setAlignment(CENTER)
    ic.setFixedSize(29, 27)
    ic.setStyleSheet("background:#EDF4EF;border-radius:7px;")
    h.addWidget(ic)
    v.addLayout(h)
    v.addWidget(label(amount, 21, TEXT, True))
    v.addWidget(label(note, 11, color))
    return p


def combo(values: Iterable[tuple[str, object]], value: object = None) -> QComboBox:
    w = QComboBox()
    w.setMinimumHeight(37)
    for name, k in values:
        w.addItem(name, k)
    index = w.findData(value)
    if index >= 0:
        w.setCurrentIndex(index)
    return w


def line(value: str = "", placeholder: str = "", max_length: int = 200) -> QLineEdit:
    w = QLineEdit(value)
    w.setPlaceholderText(placeholder)
    w.setAlignment(RIGHT)
    w.setMaxLength(max_length)
    w.setMinimumHeight(37)
    return w


def field(title: str, widget: QWidget) -> QWidget:
    w = QWidget()
    v = vbox(w, spacing=4)
    lab = label(title, 12, TEXT, True)
    lab.setBuddy(widget)
    v.addWidget(lab)
    v.addWidget(widget)
    return w


def badge(text: str, color: str = TEAL, bg: str = "#DDEFE5") -> QLabel:
    b = label(text, 11, color, True, CENTER)
    b.setStyleSheet(
        f"background:{bg};color:{color};border-radius:8px;padding:3px 8px;font-weight:700"
    )
    return b


def table(
    headers: Sequence[str],
    rows: Sequence[Sequence[str]],
    *,
    min_height: int = 245,
    status_col: int | None = None,
) -> QTableWidget:
    t = QTableWidget(len(rows), len(headers))
    t.setHorizontalHeaderLabels(headers)
    t.setLayoutDirection(RTL)
    t.verticalHeader().hide()
    t.verticalHeader().setDefaultSectionSize(36)
    t.setShowGrid(False)
    t.setAlternatingRowColors(True)
    t.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    t.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    t.horizontalHeader().setMinimumHeight(36)
    for i, row in enumerate(rows):
        for j, text in enumerate(row):
            item = QTableWidgetItem(text)
            item.setTextAlignment(CENTER)
            item.setToolTip(text)
            if j == status_col:
                item.setForeground(
                    QColor(
                        AMBER
                        if text in {"پرداخت نشده", "بدهکار", "پرداخت ناقص"}
                        else TEAL
                    )
                )
            t.setItem(i, j, item)
    t.setMinimumHeight(min_height)
    return t


class Trend(QWidget):
    """Draw actual received and paid totals from fixed monthly buckets."""

    def __init__(self, values: list[tuple[str, int, int]]) -> None:
        super().__init__()
        self.values = values
        self.setMinimumHeight(134)

    def paintEvent(self, event: object) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        try:
            w, h = self.width(), self.height()
            left, top, right, bottom = 58, 8, w - 12, h - 26
            if right <= left or bottom <= top:
                return
            peak = max((max(a, b) for _, a, b in self.values), default=0)
            raw = max(1, (peak + 2) // 3)
            unit = 10 ** (len(str(raw)) - 1)
            step = ((raw + unit - 1) // unit) * unit
            scale = step * 3
            span = bottom - top
            p.setFont(QFont("Tahoma", 8))
            for i in range(4):
                y = bottom - span * i / 3
                p.setPen(QPen(QColor(BORDER), 1))
                p.drawLine(left, int(y), right, int(y))
                p.setPen(QColor(MUTED))
                p.drawText(
                    QRectF(0, y - 8, left - 4, 16),
                    CENTER,
                    format_amount(i * step) if peak else ("۰" if i == 0 else ""),
                )
            each = (right - left) / max(1, len(self.values))
            for i, (month, received, paid) in enumerate(self.values):
                x = right - (i + 0.5) * each
                for dx, amount, color in [(-14, received, TEAL), (3, paid, BLUE)]:
                    if not amount:
                        continue
                    bh = amount * span / scale
                    p.setPen(Qt.PenStyle.NoPen)
                    p.setBrush(QColor(color))
                    p.drawRoundedRect(QRectF(x + dx, bottom - bh, 12, bh), 3, 3)
                p.setPen(QColor(MUTED))
                p.drawText(
                    QRectF(x - each / 2, bottom + 3, each, 21),
                    CENTER,
                    period_title(month).split()[0],
                )
        finally:
            p.end()
