import ctypes
import os
import sys
import threading
from pathlib import Path

from PySide6.QtCore import QObject, QPointF, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (QColor, QFont, QFontDatabase, QIcon, QKeySequence, QPainter, QPen, QPixmap,
                           QPolygonF, QShortcut, QSyntaxHighlighter, QTextCharFormat, QTextCursor, QTextFormat)
from PySide6.QtWidgets import (QApplication, QFileDialog, QFrame, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                               QListWidget, QMainWindow, QMessageBox, QPlainTextEdit, QPushButton, QScrollArea,
                               QScrollBar, QSplitter, QTabWidget, QTextEdit, QTreeWidget, QTreeWidgetItem,
                               QVBoxLayout, QWidget)

from simulation import SimulationResult, TOKENS, simulate
from waveforms import TIME_UNITS, Waveform


C = {
    "bg": "#0d1117", "panel": "#141a23", "raised": "#1a212d", "border": "#252e3d", "hover": "#202938",
    "fg": "#e6edf3", "muted": "#8b97a8", "dim": "#4b5668", "accent": "#4fd1c5", "accent_hi": "#74e0d6",
    "accent_fg": "#062a27", "pass": "#5ad48a", "fail": "#ff6b7a", "warn": "#f5b955", "select": "#1f3b57",
    "line": "#151c27", "error_line": "#3a1d27", "keyword": "#7aa2ff", "type": "#c792ea",
    "comment": "#6b7a8f", "literal": "#f0b072",
}
KEYWORDS = set("""
    abs access after alias all and architecture array assert attribute begin block body buffer
    bus case component configuration constant context disconnect downto else elsif end entity
    exit file for function generate generic group guarded if impure in inertial inout is label
    library linkage literal loop map mod nand new next nor not null of on open or others out
    package parameter port postponed procedure process protected pure range record register reject
    rem report return rol ror select severity shared signal sla sll sra srl subtype then to
    transport type unaffected units until use variable wait when while with xnor xor
""".split())
TYPES = set("""
    std_logic std_logic_vector std_ulogic std_ulogic_vector signed unsigned integer natural positive
    boolean bit bit_vector real time string character ieee std work rising_edge falling_edge
""".split())

STYLE = """
* { color: @fg; }
QPlainTextEdit { font-family: "Cascadia Mono", "JetBrains Mono", Consolas, monospace; font-size: 11pt; }
QMainWindow, #root { background: @bg; }
#toolbar { background: @panel; border-bottom: 1px solid @border; }
#brand { font-size: 12.5pt; font-weight: 600; }
#muted, #fieldLabel { color: @muted; }
#fieldLabel { font-size: 9pt; }
#separator { background: @border; }
QPushButton { background: transparent; border: 1px solid transparent; border-radius: 6px; padding: 6px 12px; }
QPushButton:hover { background: @hover; border-color: @border; }
QPushButton:pressed { background: @border; }
QPushButton#run { background: @accent; color: @accent_fg; font-weight: 600; padding: 7px 18px; }
QPushButton#run:hover { background: @accent_hi; }
QPushButton#run:disabled { background: @border; color: @muted; }
QPushButton#icon { padding: 4px 10px; font-size: 11pt; }
QLineEdit { background: @bg; border: 1px solid @border; border-radius: 6px; padding: 5px 9px;
            selection-background-color: @select; }
QLineEdit:focus { border-color: @accent; }
QTabWidget::pane { border: none; background: @bg; }
QTabWidget::tab-bar { left: 8px; }
QTabBar { background: transparent; }
QTabBar::tab { background: transparent; color: @muted; padding: 8px 16px; border: none;
               border-bottom: 2px solid transparent; }
QTabBar::tab:selected { color: @fg; border-bottom-color: @accent; }
QTabBar::tab:hover:!selected { color: @fg; }
#section { background: @panel; border: 1px solid @border; border-radius: 10px; }
#sectionBody { background: @bg; border-bottom-left-radius: 10px; border-bottom-right-radius: 10px; }
QSplitter::handle { background: transparent; }
QPlainTextEdit, QTextEdit { background: @bg; border: none; selection-background-color: @select; }
QTreeWidget { background: @bg; border: none; outline: none; }
QTreeWidget::item { padding: 5px 2px; border: none; }
QTreeWidget::item:hover { background: @hover; }
QTreeWidget::item:selected { background: @select; color: @fg; }
QHeaderView::section { background: @bg; color: @muted; border: none; border-bottom: 1px solid @border;
                       padding: 6px 8px; font-size: 9pt; font-weight: 600; }
QListWidget { background: @panel; border: none; border-right: 1px solid @border; outline: none; padding: 4px; }
QListWidget::item { padding: 5px 8px; border-radius: 5px; color: @muted; }
QListWidget::item:hover { background: @hover; }
QListWidget::item:selected { background: @select; color: @fg; }
QScrollArea { border: none; background: @bg; }
QScrollBar:vertical { background: transparent; width: 11px; margin: 0; }
QScrollBar:horizontal { background: transparent; height: 11px; margin: 0; }
QScrollBar::handle { background: @border; border-radius: 4px; margin: 2px; }
QScrollBar::handle:vertical { min-height: 30px; }
QScrollBar::handle:horizontal { min-width: 30px; }
QScrollBar::handle:hover { background: #38445a; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: none; }
QStatusBar { background: @panel; color: @muted; border-top: 1px solid @border; }
QStatusBar::item { border: none; }
QStatusBar QLabel { color: @muted; padding: 0 8px; font-size: 9pt; }
#status { font-weight: 600; }
#chip { border-radius: 10px; padding: 2px 10px; font-size: 9pt; font-weight: 600; }
#detail { background: @panel; border-top: 1px solid @border; padding: 8px 12px; color: @muted; }
#readout { color: @muted; font-family: "Cascadia Mono", Consolas, monospace; font-size: 9pt; }
QToolTip { background: @raised; color: @fg; border: 1px solid @border; padding: 4px; }
QMessageBox { background: @panel; }
"""


def stylesheet():
    style = STYLE
    for key in sorted(C, key=len, reverse=True):
        style = style.replace(f"@{key}", C[key])
    return style


def code_font(size=11):
    families = set(QFontDatabase.families())
    for family in ("Cascadia Mono", "JetBrains Mono", "Consolas"):
        if family in families:
            return QFont(family, size)
    font = QFontDatabase.systemFont(QFontDatabase.FixedFont)
    font.setPointSize(size)
    return font


def app_icon():
    pixmap = QPixmap(64, 64)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setBrush(QColor(C["accent"]))
    painter.setPen(Qt.NoPen)
    painter.drawRoundedRect(4, 4, 56, 56, 14, 14)
    painter.setPen(QPen(QColor(C["accent_fg"]), 5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    painter.drawPolyline(QPolygonF([QPointF(x, y) for x, y in
                                    ((14, 40), (24, 40), (24, 22), (40, 22), (40, 40), (50, 40))]))
    painter.end()
    return QIcon(pixmap)


def label(text, name=None):
    widget = QLabel(text)
    if name:
        widget.setObjectName(name)
    return widget


def section(tabs):
    frame = QFrame()
    frame.setObjectName("section")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(1, 1, 1, 1)
    layout.addWidget(tabs)
    return frame


class Highlighter(QSyntaxHighlighter):
    def __init__(self, document):
        super().__init__(document)
        self.formats = {}
        for tag in ("keyword", "type", "comment", "literal"):
            style = QTextCharFormat()
            style.setForeground(QColor(C[tag]))
            style.setFontItalic(tag == "comment")
            self.formats[tag] = style

    def highlightBlock(self, text):
        for match in TOKENS.finditer(text):
            token = match[0]
            lowered = token.lower()
            if token.startswith("--"):
                tag = "comment"
            elif lowered in KEYWORDS:
                tag = "keyword"
            elif lowered in TYPES:
                tag = "type"
            elif (token.startswith(('"', "'")) and len(token) > 1) or token.isdecimal():
                tag = "literal"
            else:
                continue
            self.setFormat(match.start(), match.end() - match.start(), self.formats[tag])


class Gutter(QWidget):
    def __init__(self, editor):
        super().__init__(editor)
        self.editor = editor

    def sizeHint(self):
        return QSize(self.editor.gutter_width(), 0)

    def paintEvent(self, event):
        self.editor.paint_gutter(event)


class Editor(QPlainTextEdit):
    def __init__(self, placeholder):
        super().__init__()
        self.path = None
        self.saved = ""
        self.diagnostic_line = None
        self.setFont(code_font())
        self.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.setTabStopDistance(4 * self.fontMetrics().horizontalAdvance(" "))
        self.setPlaceholderText(placeholder)
        self.document().setDocumentMargin(8)
        self.gutter = Gutter(self)
        self.highlighter = Highlighter(self.document())
        self.blockCountChanged.connect(self.update_margins)
        self.updateRequest.connect(self.update_gutter)
        self.cursorPositionChanged.connect(self.decorate)
        self.textChanged.connect(self.clear_diagnostic)
        self.update_margins()
        self.decorate()

    def source(self):
        return self.toPlainText()

    def gutter_width(self):
        return 28 + self.fontMetrics().horizontalAdvance("9") * max(3, len(str(self.blockCount())))

    def update_margins(self, *_):
        self.setViewportMargins(self.gutter_width(), 0, 0, 0)

    def update_gutter(self, rect, dy):
        if dy:
            self.gutter.scroll(0, dy)
        else:
            self.gutter.update(0, rect.y(), self.gutter.width(), rect.height())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        area = self.contentsRect()
        self.gutter.setGeometry(QRect(area.left(), area.top(), self.gutter_width(), area.height()))

    def paint_gutter(self, event):
        painter = QPainter(self.gutter)
        painter.fillRect(event.rect(), QColor(C["bg"]))
        painter.setFont(self.font())
        block = self.firstVisibleBlock()
        number = block.blockNumber()
        top = round(self.blockBoundingGeometry(block).translated(self.contentOffset()).top())
        current = self.textCursor().blockNumber()
        while block.isValid() and top <= event.rect().bottom():
            height = round(self.blockBoundingRect(block).height())
            if block.isVisible():
                color = (C["fail"] if number + 1 == self.diagnostic_line
                         else C["fg"] if number == current else C["dim"])
                painter.setPen(QColor(color))
                painter.drawText(0, top, self.gutter.width() - 14, height,
                                 Qt.AlignRight | Qt.AlignVCenter, str(number + 1))
            block = block.next()
            top += height
            number += 1

    def decorate(self):
        current = QTextEdit.ExtraSelection()
        current.format.setBackground(QColor(C["line"]))
        current.format.setProperty(QTextFormat.FullWidthSelection, True)
        current.cursor = self.textCursor()
        current.cursor.clearSelection()
        selections = [current]
        if self.diagnostic_line:
            error = QTextEdit.ExtraSelection()
            error.format.setBackground(QColor(C["error_line"]))
            error.format.setProperty(QTextFormat.FullWidthSelection, True)
            error.cursor = QTextCursor(self.document().findBlockByNumber(self.diagnostic_line - 1))
            selections.append(error)
        self.setExtraSelections(selections)
        self.gutter.update()

    def clear_diagnostic(self):
        if self.diagnostic_line:
            self.diagnostic_line = None
            self.decorate()

    def load(self, path, source):
        self.setPlainText(source)
        self.path, self.saved = path, source

    def jump(self, line, column):
        block = self.document().findBlockByNumber(line - 1)
        cursor = QTextCursor(block)
        cursor.movePosition(QTextCursor.Right, n=max(0, min(column - 1, block.length() - 1)))
        self.setTextCursor(cursor)
        self.diagnostic_line = line
        self.decorate()
        self.centerCursor()
        self.setFocus()


class WaveCanvas(QWidget):
    NAME_WIDTH, ROW_HEIGHT, TOP = 170, 38, 30

    def __init__(self, view):
        super().__init__()
        self.view = view
        self.setFont(code_font(9))

    def x_of(self, tick):
        view = self.view
        return self.NAME_WIDTH + 14 - view.scroll.value() + view.plot_width() * tick / max(1, view.waveform.end)

    def paintEvent(self, event):
        view = self.view
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.fillRect(self.rect(), QColor(C["bg"]))
        if not view.waveform or not view.waveform.signals:
            painter.setPen(QColor(C["muted"]))
            painter.setFont(QFont("Segoe UI", 10))
            painter.drawText(self.rect(), Qt.AlignCenter, "Pokreni simulaciju (F5) za prikaz signala.")
            return

        signals = view.visible_signals()
        right, height = self.width(), self.height()
        for row in range(len(signals)):
            if row % 2:
                painter.fillRect(0, self.TOP + row * self.ROW_HEIGHT, right, self.ROW_HEIGHT, QColor("#10151d"))

        painter.setClipRect(self.NAME_WIDTH, 0, right - self.NAME_WIDTH, height)
        end = max(1, view.waveform.end)
        steps = max(2, int(view.plot_width() // 120))
        for step in range(steps + 1):
            tick = end * step / steps
            x = self.x_of(tick)
            painter.setPen(QPen(QColor(C["border"]), 1))
            painter.drawLine(QPointF(x, self.TOP - 6), QPointF(x, height))
            painter.setPen(QColor(C["muted"]))
            box = QRectF(x - 124, 6, 120, 16) if step == steps else QRectF(x + 4, 6, 120, 16)
            painter.drawText(box, (Qt.AlignRight if step == steps else Qt.AlignLeft) | Qt.AlignVCenter,
                             view.time_label(round(tick)))
        painter.setPen(QPen(QColor(C["border"]), 1))
        painter.drawLine(self.NAME_WIDTH, self.TOP - 1, right, self.TOP - 1)

        for row, signal in enumerate(signals):
            self.draw_signal(painter, signal, self.TOP + row * self.ROW_HEIGHT)

        if view.cursor is not None:
            x = self.x_of(view.cursor)
            painter.setPen(QPen(QColor(C["warn"]), 1, Qt.DashLine))
            painter.drawLine(QPointF(x, self.TOP - 6), QPointF(x, height))
            text = view.time_label(view.cursor)
            box = QRectF(x - 40, self.TOP - 26, 80, 18)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(C["warn"]))
            painter.drawRoundedRect(box, 4, 4)
            painter.setPen(QColor(C["accent_fg"]))
            painter.drawText(box, Qt.AlignCenter, text)

        painter.setClipping(False)
        painter.fillRect(0, 0, self.NAME_WIDTH, height, QColor(C["panel"]))
        painter.setPen(QPen(QColor(C["border"]), 1))
        painter.drawLine(self.NAME_WIDTH, 0, self.NAME_WIDTH, height)
        painter.setPen(QColor(C["dim"]))
        painter.drawText(QRectF(12, 6, self.NAME_WIDTH - 20, 16), Qt.AlignVCenter, "SIGNAL")
        for row, signal in enumerate(signals):
            y = self.TOP + row * self.ROW_HEIGHT
            box = QRectF(12, y, self.NAME_WIDTH - 22, self.ROW_HEIGHT)
            name = signal.name.split(".", 1)[-1] + (f" [{signal.width - 1}:0]" if signal.width > 1 else "")
            painter.setPen(QColor(C["fg"]))
            painter.drawText(box, Qt.AlignLeft | Qt.AlignVCenter, painter.fontMetrics().elidedText(
                name, Qt.ElideRight, int(box.width()) - 46))
            if view.cursor is not None:
                painter.setPen(QColor(C["warn"]))
                painter.drawText(box, Qt.AlignRight | Qt.AlignVCenter, view.display_value(
                    view.value_at(signal, view.cursor), signal.width))

    def draw_signal(self, painter, signal, y):
        high, low = y + 9, y + self.ROW_HEIGHT - 9
        middle = (high + low) / 2
        changes = signal.changes
        bounds = [(tick, value, following) for (tick, value), following in
                  zip(changes, [tick for tick, _ in changes[1:]] + [self.view.waveform.end])]
        previous = None
        accent, warn = QColor(C["accent"]), QColor(C["warn"])
        for tick, value, following in bounds:
            start, stop = self.x_of(tick), self.x_of(following)
            if stop < self.NAME_WIDTH or start > self.width():
                previous = None
                continue
            if signal.width == 1:
                level = {"1": high, "0": low}.get(value, middle)
                color = accent if value in {"0", "1"} else warn
                painter.setPen(QPen(color, 2))
                if value not in {"0", "1"}:
                    fill = QColor(warn)
                    fill.setAlpha(28)
                    painter.fillRect(QRectF(start, high, stop - start, low - high), fill)
                painter.drawLine(QPointF(start, level), QPointF(stop, level))
                if previous is not None and previous != level:
                    painter.drawLine(QPointF(start, previous), QPointF(start, level))
                previous = level
            else:
                color = accent if set(value) <= {"0", "1"} else warn
                fill = QColor(color)
                fill.setAlpha(30)
                slant = min(4, (stop - start) / 2)
                painter.setPen(QPen(color, 1.5))
                painter.setBrush(fill)
                painter.drawPolygon(QPolygonF([
                    QPointF(start, middle), QPointF(start + slant, high), QPointF(stop - slant, high),
                    QPointF(stop, middle), QPointF(stop - slant, low), QPointF(start + slant, low)]))
                text = self.view.display_value(value, signal.width)
                if stop - start > painter.fontMetrics().horizontalAdvance(text) + 14:
                    painter.setPen(QColor(C["fg"]))
                    painter.drawText(QRectF(start + 7, high, stop - start - 10, low - high),
                                     Qt.AlignLeft | Qt.AlignVCenter, text)
        painter.setBrush(Qt.NoBrush)

    def mousePressEvent(self, event):
        view = self.view
        if view.waveform and event.position().x() > self.NAME_WIDTH:
            fraction = (event.position().x() - self.x_of(0)) / view.plot_width()
            view.cursor = round(min(1, max(0, fraction)) * view.waveform.end)
            view.refresh()

    def wheelEvent(self, event):
        if event.modifiers() & Qt.ControlModifier:
            self.view.set_zoom(1.25 if event.angleDelta().y() > 0 else 0.8)
        elif event.modifiers() & Qt.ShiftModifier or event.angleDelta().x():
            delta = event.angleDelta().x() or event.angleDelta().y()
            self.view.scroll.setValue(self.view.scroll.value() - delta)
        else:
            event.ignore()

    def resizeEvent(self, event):
        self.view.update_scroll()


class WaveView(QWidget):
    def __init__(self):
        super().__init__()
        self.waveform = None
        self.zoom = 1.0
        self.cursor = None
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.signals = QListWidget()
        self.signals.setSelectionMode(QListWidget.ExtendedSelection)
        self.signals.setFixedWidth(220)
        self.signals.itemSelectionChanged.connect(self.refresh)
        layout.addWidget(self.signals)

        right = QWidget()
        column = QVBoxLayout(right)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)
        bar = QHBoxLayout()
        bar.setContentsMargins(8, 6, 8, 6)
        for text, tip, action in (("−", "Umanji (Ctrl + točkić)", lambda: self.set_zoom(0.5)),
                                  ("+", "Uvećaj (Ctrl + točkić)", lambda: self.set_zoom(2)),
                                  ("⤢", "Prikaži celu simulaciju", self.fit)):
            button = QPushButton(text)
            button.setObjectName("icon")
            button.setToolTip(tip)
            button.clicked.connect(action)
            bar.addWidget(button)
        self.readout = label("", "readout")
        bar.addSpacing(8)
        bar.addWidget(self.readout, 1)
        column.addLayout(bar)

        self.canvas = WaveCanvas(self)
        self.area = QScrollArea()
        self.area.setWidgetResizable(True)
        self.area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.area.setWidget(self.canvas)
        column.addWidget(self.area, 1)
        self.scroll = QScrollBar(Qt.Horizontal)
        self.scroll.valueChanged.connect(self.canvas.update)
        column.addWidget(self.scroll)
        layout.addWidget(right, 1)
        self.refresh()

    def set_waveform(self, waveform: Waveform | None):
        self.waveform, self.zoom, self.cursor = waveform, 1.0, None
        self.signals.blockSignals(True)
        self.signals.clear()
        if waveform:
            self.signals.addItems([signal.name for signal in waveform.signals])
            for row in range(min(6, len(waveform.signals))):
                self.signals.item(row).setSelected(True)
        self.signals.blockSignals(False)
        self.scroll.setValue(0)
        self.refresh()

    def visible_signals(self):
        rows = sorted(self.signals.row(item) for item in self.signals.selectedItems())
        return [self.waveform.signals[row] for row in rows[:16]] if self.waveform else []

    def plot_width(self):
        return max(100, self.area.viewport().width() - WaveCanvas.NAME_WIDTH - 28) * self.zoom

    def update_scroll(self):
        hidden = max(0, round(self.plot_width() + WaveCanvas.NAME_WIDTH + 28 - self.area.viewport().width()))
        self.scroll.setRange(0, hidden)
        self.scroll.setPageStep(max(1, self.area.viewport().width() - WaveCanvas.NAME_WIDTH))
        self.scroll.setVisible(hidden > 0)

    def set_zoom(self, factor):
        if not self.waveform:
            return
        visible = self.area.viewport().width() - WaveCanvas.NAME_WIDTH
        center = (self.scroll.value() + visible / 2) / self.plot_width()
        self.zoom = min(64.0, max(1.0, self.zoom * factor))
        self.update_scroll()
        self.scroll.setValue(round(center * self.plot_width() - visible / 2))
        self.canvas.update()

    def fit(self):
        self.zoom = 1.0
        self.update_scroll()
        self.scroll.setValue(0)
        self.canvas.update()

    def time_label(self, tick):
        fs = tick * self.waveform.tick_fs
        for unit, scale in reversed(TIME_UNITS.items()):
            if fs >= scale or unit == "fs":
                return f"{fs / scale:.4g} {unit}"

    @staticmethod
    def value_at(signal, tick):
        value = "?"
        for change, current in signal.changes:
            if change > tick:
                break
            value = current
        return value

    @staticmethod
    def display_value(value, width):
        if width >= 4 and value and set(value) <= {"0", "1"}:
            return f"{int(value, 2):X}h"
        return value

    def refresh(self):
        signals = self.visible_signals()
        self.canvas.setMinimumHeight(WaveCanvas.TOP + len(signals) * WaveCanvas.ROW_HEIGHT + 12)
        if not self.waveform:
            text = ""
        elif self.cursor is None:
            text = "Klikni na dijagram da očitaš vrednosti · Ctrl + točkić za zum"
        else:
            text = f"t = {self.time_label(self.cursor)}"
        if len(self.signals.selectedItems()) > 16:
            text += " · prikazano prvih 16 signala"
        self.readout.setText(text)
        self.update_scroll()
        self.canvas.update()


class Bridge(QObject):
    finished = Signal(object)


class Lab(QMainWindow):
    LABELS = {"passed": "✓  Prošla", "failed": "✕  Pala", "warning": "!  Upozorenje"}

    def __init__(self):
        super().__init__()
        self.setWindowTitle("VHDL Lab")
        self.setWindowIcon(app_icon())
        self.resize(1280, 840)
        self.setMinimumSize(900, 600)
        self.executable = os.environ.get("GHDL", "ghdl")
        self.running = False
        self.result = SimulationResult("")
        self.snapshot = {}
        self.bridge = Bridge()
        self.bridge.finished.connect(self.finish)

        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        page = QVBoxLayout(root)
        page.setContentsMargins(0, 0, 0, 0)
        page.setSpacing(0)
        page.addWidget(self.build_toolbar())

        splitter = QSplitter(Qt.Vertical)
        splitter.setHandleWidth(10)
        splitter.setChildrenCollapsible(False)
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.editors = {"design": Editor("-- Opis kola: entity + architecture"),
                        "testbench": Editor("-- Testbench: pobude i assert provere")}
        self.tabs.addTab(self.editors["design"], "Dizajn")
        self.tabs.addTab(self.editors["testbench"], "Testbench")
        splitter.addWidget(section(self.tabs))

        self.outputs = QTabWidget()
        self.outputs.setDocumentMode(True)
        self.outputs.addTab(self.build_results(), "Rezultati")
        self.wave = WaveView()
        self.outputs.addTab(self.wave, "Signali")
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setStyleSheet("font-size: 10pt;")
        self.outputs.addTab(self.log, "GHDL izlaz")
        splitter.addWidget(section(self.outputs))
        splitter.setSizes([480, 320])
        body = QVBoxLayout()
        body.setContentsMargins(12, 12, 12, 10)
        body.addWidget(splitter)
        page.addLayout(body, 1)

        self.position = label("Ln 1, Col 1")
        self.ghdl_label = label("")
        self.statusBar().addWidget(label("VHDL-2008"))
        self.statusBar().addPermanentWidget(self.position)
        self.statusBar().addPermanentWidget(self.ghdl_label)
        self.statusBar().setSizeGripEnabled(False)
        self.update_ghdl_label()
        for editor in self.editors.values():
            editor.cursorPositionChanged.connect(self.update_position)
        self.tabs.currentChanged.connect(self.update_position)

        for keys, action in (("F5", self.run), ("Ctrl+Return", self.run),
                             ("Ctrl+O", self.open_file), ("Ctrl+S", self.save_file)):
            QShortcut(QKeySequence(keys), self, action)
        self.editors["design"].setFocus()

    def build_toolbar(self):
        bar = QWidget()
        bar.setObjectName("toolbar")
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(14, 8, 14, 8)
        layout.setSpacing(6)
        logo = QLabel()
        logo.setPixmap(app_icon().pixmap(26, 26))
        layout.addWidget(logo)
        layout.addWidget(label("VHDL Lab", "brand"))
        layout.addSpacing(14)
        for text, tip, action in (("Otvori", "Otvori fajl u aktivni tab (Ctrl+O)", self.open_file),
                                  ("Sačuvaj", "Sačuvaj aktivni tab (Ctrl+S)", self.save_file),
                                  ("GHDL…", "Izaberi ghdl.exe", self.choose_ghdl)):
            button = QPushButton(text)
            button.setToolTip(tip)
            button.clicked.connect(action)
            layout.addWidget(button)
        layout.addStretch(1)

        layout.addWidget(label("Entitet", "fieldLabel"))
        self.top = QLineEdit()
        self.top.setPlaceholderText("automatski")
        self.top.setFixedWidth(150)
        self.top.setToolTip("Naziv entiteta testbencha. Prazno = automatski.")
        layout.addWidget(self.top)
        layout.addSpacing(8)
        layout.addWidget(label("Do vremena", "fieldLabel"))
        self.stop_time = QLineEdit("100ns")
        self.stop_time.setFixedWidth(80)
        layout.addWidget(self.stop_time)
        layout.addSpacing(12)
        self.run_button = QPushButton("▶  Pokreni")
        self.run_button.setObjectName("run")
        self.run_button.setToolTip("Analiza, elaboracija i simulacija (F5)")
        self.run_button.setCursor(Qt.PointingHandCursor)
        self.run_button.clicked.connect(self.run)
        layout.addWidget(self.run_button)
        return bar

    def build_results(self):
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        header = QHBoxLayout()
        header.setContentsMargins(14, 10, 14, 10)
        self.status = label("Unesi dizajn i testbench, pa pritisni F5.", "status")
        header.addWidget(self.status, 1)
        self.chips = {}
        for key in ("passed", "failed", "warning"):
            chip = label("", "chip")
            color = QColor(C[{"passed": "pass", "failed": "fail", "warning": "warn"}[key]])
            chip.setStyleSheet(f"color: {color.name()}; background: rgba({color.red()},"
                               f"{color.green()},{color.blue()},0.13);")
            chip.hide()
            header.addWidget(chip)
            self.chips[key] = chip
        layout.addLayout(header)

        self.table = QTreeWidget()
        self.table.setHeaderLabels(["PROVERA", "MESTO", "PORUKA"])
        self.table.setRootIsDecorated(False)
        self.table.setUniformRowHeights(True)
        self.table.header().setStretchLastSection(True)
        self.table.header().setSectionResizeMode(0, QHeaderView.Fixed)
        self.table.setColumnWidth(0, 130)
        self.table.setColumnWidth(1, 130)
        self.table.currentItemChanged.connect(self.show_diagnostic)
        self.table.itemClicked.connect(lambda *_: self.jump())
        self.table.itemActivated.connect(lambda *_: self.jump())
        layout.addWidget(self.table, 1)

        self.detail = label("", "detail")
        self.detail.setWordWrap(True)
        self.detail.hide()
        layout.addWidget(self.detail)
        return tab

    def update_ghdl_label(self):
        self.ghdl_label.setText(f"GHDL: {Path(self.executable).name if self.executable != 'ghdl' else 'PATH'}")
        self.ghdl_label.setToolTip(self.executable)

    def update_position(self, *_):
        cursor = self.current_editor().textCursor()
        self.position.setText(f"Ln {cursor.blockNumber() + 1}, Col {cursor.positionInBlock() + 1}")

    def current_editor(self):
        return self.tabs.currentWidget()

    def confirm_discard(self, editor):
        return editor.source() == editor.saved or QMessageBox.question(
            self, "Nesačuvane izmene", "Odbaciti nesačuvane izmene?") == QMessageBox.Yes

    def closeEvent(self, event):
        if all(self.confirm_discard(editor) for editor in self.editors.values()):
            event.accept()
        else:
            event.ignore()

    def open_file(self):
        editor = self.current_editor()
        name, _ = QFileDialog.getOpenFileName(self, "Otvori VHDL", "", "VHDL (*.vhd *.vhdl);;Svi fajlovi (*)")
        if name and self.confirm_discard(editor):
            path = Path(name)
            try:
                editor.load(path, path.read_text(encoding="utf-8-sig"))
            except (OSError, UnicodeError) as error:
                QMessageBox.critical(self, "Otvaranje fajla", str(error))

    def save_file(self):
        editor = self.current_editor()
        path = editor.path
        if path is None:
            name, _ = QFileDialog.getSaveFileName(self, "Sačuvaj VHDL", "", "VHDL (*.vhd *.vhdl)")
            if not name:
                return
            path = Path(name) if Path(name).suffix else Path(name).with_suffix(".vhd")
        source = editor.source()
        try:
            path.write_text(source, encoding="utf-8")
        except OSError as error:
            QMessageBox.critical(self, "Čuvanje fajla", str(error))
        else:
            editor.path, editor.saved = path, source
            self.statusBar().showMessage(f"Sačuvano · {path}", 4000)

    def choose_ghdl(self):
        path, _ = QFileDialog.getOpenFileName(self, "Izaberi GHDL", "", "ghdl (ghdl.exe ghdl);;Svi fajlovi (*)")
        if path:
            self.executable = path
            self.update_ghdl_label()

    def run(self):
        if self.running:
            return
        self.running = True
        self.run_button.setEnabled(False)
        self.run_button.setText("Simulacija…")
        self.snapshot = {name: editor.source() for name, editor in self.editors.items()}
        args = (*self.snapshot.values(), self.top.text(), self.stop_time.text(), self.executable)
        self.outputs.setCurrentIndex(0)
        self.display(SimulationResult("Simulacija je u toku…"))
        threading.Thread(target=self.worker, args=args, daemon=True).start()

    def worker(self, *args):
        try:
            result = simulate(*args)
        except (OSError, ValueError) as error:
            result = SimulationResult(f"Pokretanje nije uspelo · {error}")
        self.bridge.finished.emit(result)

    def finish(self, result):
        self.running = False
        self.run_button.setEnabled(True)
        self.run_button.setText("▶  Pokreni")
        self.display(result)

    def display(self, result):
        self.result = result
        self.table.clear()
        self.detail.hide()
        counts = dict.fromkeys(self.chips, 0)
        colors = {"passed": C["pass"], "failed": C["fail"], "warning": C["warn"]}
        for index, item in enumerate(result.diagnostics):
            location = f"{item.file}:{item.line}" if item.file else ""
            row = QTreeWidgetItem([self.LABELS.get(item.outcome, ""), location, item.message])
            row.setData(0, Qt.UserRole, index)
            row.setForeground(1, QColor(C["muted"]))
            if item.outcome:
                counts[item.outcome] += 1
                for column in (0, 2):
                    row.setForeground(column, QColor(colors[item.outcome]))
            elif item.hint:
                row.setToolTip(2, item.hint)
            self.table.addTopLevelItem(row)
        ok = result.status == "Simulacija završena"
        color = C["fg"] if not result.output else C["pass"] if ok else C["fail"]
        self.status.setStyleSheet(f"color: {color};")
        self.status.setText(result.status)
        names = {"passed": "prošlo", "failed": "palo", "warning": "upozorenja"}
        for key, chip in self.chips.items():
            chip.setText(f"{counts[key]} {names[key]}")
            chip.setVisible(bool(result.output))
        self.wave.set_waveform(result.waveform)
        self.log.setPlainText(result.output)

    def selected_diagnostic(self):
        item = self.table.currentItem()
        return self.result.diagnostics[item.data(0, Qt.UserRole)] if item else None

    def show_diagnostic(self, *_):
        item = self.selected_diagnostic()
        text = "   ".join(part for part in (item.message, item.hint) if part) if item else ""
        self.detail.setText(text)
        self.detail.setVisible(bool(text))

    def jump(self):
        item = self.selected_diagnostic()
        if item and item.file:
            editor = self.editors[item.file]
            if editor.source() != self.snapshot[item.file]:
                self.detail.setText("Kod je izmenjen posle simulacije. Pokreni novu proveru.")
                self.detail.show()
                return
            self.tabs.setCurrentWidget(editor)
            editor.jump(item.line, item.column)


def dark_title_bar(window):
    if sys.platform == "win32":
        try:
            value = ctypes.c_int(1)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(int(window.winId()), 20, ctypes.byref(value), 4)
        except (AttributeError, OSError):
            pass


def main():
    if sys.platform == "win32":
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("vhdl-lab")
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setFont(QFont("Segoe UI", 10))
    app.setStyleSheet(stylesheet())
    window = Lab()
    dark_title_bar(window)
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
