"""
应用初始化 — 设置高 DPI、加载样式表、创建主窗口。
"""

import sys
import os
from pathlib import Path

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QFont, QFontDatabase
from PyQt5.QtWidgets import QApplication

from ui.main_window import MainWindow


def _load_stylesheet() -> str:
    qss_path = Path(__file__).parent / "resources" / "styles" / "dark_theme.qss"
    if qss_path.exists():
        with open(qss_path, "r", encoding="utf-8") as f:
            return f.read()
    return ""


def create_app() -> QApplication:
    # 高 DPI 支持，必须在 QApplication 创建之前设置
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)

    app = QApplication(sys.argv)
    app.setApplicationName("溯盟科技目标跟随算法软件")
    app.setOrganizationName("SuMeng Technology")
    app.setApplicationVersion("1.0.0")

    # 设置字体
    font = QFont("Microsoft YaHei UI", 9)
    font.setStyleStrategy(QFont.PreferAntialias)
    app.setFont(font)

    # 加载样式表
    qss = _load_stylesheet()
    if qss:
        app.setStyleSheet(qss)

    return app


def run():
    app = create_app()
    window = MainWindow()
    window.show()
    sys.exit(app.exec_())
