"""
日志面板 — 可折叠的底部日志区域，实时显示跟踪事件。
使用 QPlainTextEdit 而非 QTextEdit 是因为前者对大量纯文本更高效。
"""

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QColor, QFont, QTextCharFormat, QTextCursor
from PyQt5.QtWidgets import (
    QHBoxLayout, QLabel, QPushButton, QPlainTextEdit,
    QSizePolicy, QVBoxLayout, QWidget,
)

from utils.logger import LogEntry


_LEVEL_COLORS = {
    "INFO":  "#8B949E",
    "WARN":  "#E3B341",
    "ERROR": "#F85149",
    "TRACK": "#00D4FF",
}


class LogPanel(QWidget):
    clear_requested = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMaximumHeight(160)
        self.setMinimumHeight(100)
        self._build_ui()

    def _build_ui(self):
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)

        # 标题栏
        header = QWidget()
        header.setFixedHeight(28)
        header.setStyleSheet("background-color: #161B22; border-top: 1px solid #21262D;")
        h = QHBoxLayout(header)
        h.setContentsMargins(10, 0, 10, 0)

        title = QLabel("事件日志")
        title.setStyleSheet("color: #58A6FF; font-size: 12px; font-weight: bold;")
        h.addWidget(title)
        h.addStretch()

        btn_clear = QPushButton("清空")
        btn_clear.setFixedSize(48, 20)
        btn_clear.setStyleSheet("font-size: 11px; padding: 0;")
        btn_clear.clicked.connect(self._on_clear)
        h.addWidget(btn_clear)

        v.addWidget(header)

        # 日志文本区
        self._text = QPlainTextEdit()
        self._text.setReadOnly(True)
        self._text.setFont(QFont("Consolas", 11))
        self._text.setStyleSheet(
            "background-color: #0D1117; color: #8B949E; border: none; padding: 4px 8px;"
        )
        self._text.setMaximumBlockCount(2000)
        v.addWidget(self._text)

    def append_entry(self, entry: LogEntry):
        color = _LEVEL_COLORS.get(entry.level, "#8B949E")
        text = entry.formatted()

        cursor = self._text.textCursor()
        cursor.movePosition(QTextCursor.End)

        fmt = QTextCharFormat()
        fmt.setForeground(QColor(color))
        cursor.setCharFormat(fmt)
        cursor.insertText(text + "\n")

        # 自动滚到底部
        self._text.setTextCursor(cursor)
        self._text.ensureCursorVisible()

    def append_text(self, text: str, color: str = "#8B949E"):
        cursor = self._text.textCursor()
        cursor.movePosition(QTextCursor.End)
        fmt = QTextCharFormat()
        fmt.setForeground(QColor(color))
        cursor.setCharFormat(fmt)
        cursor.insertText(text + "\n")
        self._text.setTextCursor(cursor)

    def clear(self):
        self._text.clear()

    def _on_clear(self):
        self.clear()
        self.clear_requested.emit()

    def get_all_text(self) -> str:
        return self._text.toPlainText()
