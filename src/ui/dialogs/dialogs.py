"""
对话框模块 — 设置、关于、导出三个对话框。
"""

import os
from pathlib import Path
from typing import Dict

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QFont
from PyQt5.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox,
    QDoubleSpinBox, QFileDialog, QFormLayout, QGroupBox,
    QHBoxLayout, QLabel, QLineEdit, QPushButton, QSlider,
    QSpinBox, QTabWidget, QVBoxLayout, QWidget,
)

from utils.config import app_config


class SettingsDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("系统设置")
        self.setFixedSize(420, 380)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)
        self._build_ui()
        self._load_values()

    def _build_ui(self):
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 16, 16, 16)
        v.setSpacing(12)

        tabs = QTabWidget()

        # 基本设置
        basic = QWidget()
        form = QFormLayout(basic)
        form.setSpacing(12)
        form.setContentsMargins(12, 12, 12, 12)

        self._export_path = QLineEdit()
        self._export_path.setPlaceholderText("默认导出目录")
        btn_browse = QPushButton("浏览...")
        btn_browse.setFixedWidth(60)
        btn_browse.clicked.connect(self._browse_export)
        path_row = QHBoxLayout()
        path_row.addWidget(self._export_path)
        path_row.addWidget(btn_browse)
        form.addRow("导出目录:", path_row)

        self._max_fps = QSpinBox()
        self._max_fps.setRange(5, 120)
        self._max_fps.setSuffix(" fps")
        form.addRow("最大播放帧率:", self._max_fps)

        self._trail_len = QSpinBox()
        self._trail_len.setRange(10, 500)
        self._trail_len.setSuffix(" 帧")
        form.addRow("默认轨迹长度:", self._trail_len)

        self._camera_idx = QSpinBox()
        self._camera_idx.setRange(0, 9)
        form.addRow("默认摄像头:", self._camera_idx)

        tabs.addTab(basic, "基本")

        # 显示设置
        display = QWidget()
        dv = QVBoxLayout(display)
        dv.setContentsMargins(12, 12, 12, 12)
        dv.setSpacing(10)

        self._show_log = QCheckBox("显示事件日志面板")
        self._show_info = QCheckBox("显示信息面板")
        dv.addWidget(self._show_log)
        dv.addWidget(self._show_info)
        dv.addStretch()

        tabs.addTab(display, "显示")

        v.addWidget(tabs)

        btns = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        btns.accepted.connect(self._save_and_accept)
        btns.rejected.connect(self.reject)
        v.addWidget(btns)

    def _browse_export(self):
        path = QFileDialog.getExistingDirectory(self, "选择导出目录",
                                                 self._export_path.text())
        if path:
            self._export_path.setText(path)

    def _load_values(self):
        self._export_path.setText(app_config.get("export_path", ""))
        self._max_fps.setValue(app_config.get("max_fps", 60))
        self._trail_len.setValue(app_config.get("trail_length", 80))
        self._camera_idx.setValue(app_config.get("camera_index", 0))
        self._show_log.setChecked(app_config.get("show_log_panel", True))
        self._show_info.setChecked(app_config.get("show_info_panel", True))

    def _save_and_accept(self):
        app_config.set("export_path", self._export_path.text())
        app_config.set("max_fps", self._max_fps.value())
        app_config.set("trail_length", self._trail_len.value())
        app_config.set("camera_index", self._camera_idx.value())
        app_config.set("show_log_panel", self._show_log.isChecked())
        app_config.set("show_info_panel", self._show_info.isChecked())
        app_config.save()
        self.accept()


class AboutDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("关于")
        self.setFixedSize(360, 240)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)
        self._build_ui()

    def _build_ui(self):
        v = QVBoxLayout(self)
        v.setContentsMargins(32, 32, 32, 32)
        v.setSpacing(12)
        v.setAlignment(Qt.AlignCenter)

        title = QLabel("溯盟科技目标跟随算法软件")
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet("color: #00D4FF; font-size: 16px; font-weight: bold;")
        v.addWidget(title)

        version = QLabel("版本 1.0.0")
        version.setAlignment(Qt.AlignCenter)
        version.setStyleSheet("color: #8B949E; font-size: 13px;")
        v.addWidget(version)

        sep = QLabel()
        sep.setFixedHeight(1)
        sep.setStyleSheet("background-color: #21262D;")
        v.addWidget(sep)

        info = QLabel(
            "桌面端视觉目标连续跟踪工具\n"
            "集成 CSRT / KCF / MOSSE / MIL / Boosting 算法\n"
            "适用于科研与工业视觉场景"
        )
        info.setAlignment(Qt.AlignCenter)
        info.setWordWrap(True)
        info.setStyleSheet("color: #8B949E; font-size: 12px; line-height: 1.6;")
        v.addWidget(info)

        v.addStretch()

        close_btn = QPushButton("关闭")
        close_btn.setFixedWidth(80)
        close_btn.clicked.connect(self.accept)
        v.addWidget(close_btn, alignment=Qt.AlignCenter)


class ExportDialog(QDialog):
    def __init__(self, has_trajectory: bool, parent=None):
        super().__init__(parent)
        self.setWindowTitle("导出选项")
        self.setFixedSize(380, 320)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)
        self._choices: Dict[str, bool] = {}
        self._build_ui(has_trajectory)

    def _build_ui(self, has_trajectory: bool):
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 16, 16, 16)
        v.setSpacing(10)

        v.addWidget(QLabel("选择要导出的内容:"))

        self._chk_csv = QCheckBox("轨迹坐标 (CSV)")
        self._chk_csv.setChecked(True)
        self._chk_csv.setEnabled(has_trajectory)
        v.addWidget(self._chk_csv)

        self._chk_trail_img = QCheckBox("轨迹叠加图像 (PNG)")
        self._chk_trail_img.setChecked(has_trajectory)
        self._chk_trail_img.setEnabled(has_trajectory)
        v.addWidget(self._chk_trail_img)

        self._chk_screenshot = QCheckBox("当前帧截图 (PNG)")
        self._chk_screenshot.setChecked(True)
        v.addWidget(self._chk_screenshot)

        self._chk_log = QCheckBox("事件日志 (TXT)")
        self._chk_log.setChecked(False)
        v.addWidget(self._chk_log)

        sep = QLabel()
        sep.setFixedHeight(1)
        sep.setStyleSheet("background-color: #21262D;")
        v.addWidget(sep)

        path_row = QHBoxLayout()
        self._path_edit = QLineEdit(app_config.get("export_path", str(Path.home() / "Documents")))
        btn_browse = QPushButton("...")
        btn_browse.setFixedWidth(30)
        btn_browse.clicked.connect(self._browse)
        path_row.addWidget(QLabel("目录:"))
        path_row.addWidget(self._path_edit)
        path_row.addWidget(btn_browse)
        v.addLayout(path_row)

        if not has_trajectory:
            note = QLabel("注：尚无轨迹数据，请先完成跟踪")
            note.setStyleSheet("color: #E3B341; font-size: 11px;")
            v.addWidget(note)

        v.addStretch()

        btns = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        btns.button(QDialogButtonBox.Ok).setText("开始导出")
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        v.addWidget(btns)

    def _browse(self):
        path = QFileDialog.getExistingDirectory(self, "选择导出目录", self._path_edit.text())
        if path:
            self._path_edit.setText(path)

    @property
    def export_csv(self) -> bool:
        return self._chk_csv.isChecked()

    @property
    def export_trail_image(self) -> bool:
        return self._chk_trail_img.isChecked()

    @property
    def export_screenshot(self) -> bool:
        return self._chk_screenshot.isChecked()

    @property
    def export_log(self) -> bool:
        return self._chk_log.isChecked()

    @property
    def export_path(self) -> str:
        return self._path_edit.text()
