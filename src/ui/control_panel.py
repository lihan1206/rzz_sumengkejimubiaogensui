"""
左侧控制面板 — 视频源选择、算法配置、播放控制。
面板通过信号通知主窗口，不直接操作业务对象，保持 UI 层职责单一。
"""

from typing import List

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QIcon
from PyQt5.QtWidgets import (
    QComboBox, QDoubleSpinBox, QFrame, QGroupBox, QHBoxLayout,
    QLabel, QPushButton, QSizePolicy, QSlider, QSpinBox,
    QToolButton, QVBoxLayout, QWidget,
)

from core.tracker_engine import ALGORITHM_MAP


class ControlPanel(QWidget):
    # 信号定义
    open_file_requested = pyqtSignal()
    open_image_seq_requested = pyqtSignal()
    open_image_requested = pyqtSignal()
    open_camera_requested = pyqtSignal(int)
    camera_list_requested = pyqtSignal()

    play_requested = pyqtSignal()
    pause_requested = pyqtSignal()
    stop_requested = pyqtSignal()
    step_forward_requested = pyqtSignal()
    step_backward_requested = pyqtSignal()
    speed_changed = pyqtSignal(float)

    algorithm_changed = pyqtSignal(str)
    add_target_requested = pyqtSignal()
    clear_targets_requested = pyqtSignal()
    trail_length_changed = pyqtSignal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedWidth(220)
        self.setObjectName("leftPanel")
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(10)

        layout.addWidget(self._build_source_group())
        layout.addWidget(self._build_playback_group())
        layout.addWidget(self._build_algorithm_group())
        layout.addWidget(self._build_target_group())
        layout.addStretch()

    def _build_source_group(self) -> QGroupBox:
        group = QGroupBox("视频源")
        v = QVBoxLayout(group)
        v.setSpacing(6)

        btn_file = QPushButton("打开视频文件")
        btn_file.setToolTip("支持 MP4, AVI, MKV, MOV")
        btn_file.clicked.connect(self.open_file_requested)
        v.addWidget(btn_file)

        btn_seq = QPushButton("打开图像序列")
        btn_seq.setToolTip("选择包含图像帧的目录")
        btn_seq.clicked.connect(self.open_image_seq_requested)
        v.addWidget(btn_seq)

        btn_img = QPushButton("打开图像文件")
        btn_img.clicked.connect(self.open_image_requested)
        v.addWidget(btn_img)

        h = QHBoxLayout()
        btn_cam = QPushButton("摄像头")
        btn_cam.setObjectName("btnAccent")
        btn_cam.setToolTip("打开系统摄像头")

        self._cam_index = QSpinBox()
        self._cam_index.setRange(0, 9)
        self._cam_index.setValue(0)
        self._cam_index.setFixedWidth(50)
        self._cam_index.setToolTip("摄像头索引")

        btn_cam.clicked.connect(lambda: self.open_camera_requested.emit(self._cam_index.value()))
        h.addWidget(btn_cam)
        h.addWidget(self._cam_index)
        v.addLayout(h)

        return group

    def _build_playback_group(self) -> QGroupBox:
        group = QGroupBox("播放控制")
        v = QVBoxLayout(group)
        v.setSpacing(6)

        # 播放按钮行
        btn_row = QHBoxLayout()
        self._btn_prev = QPushButton("◀")
        self._btn_prev.setFixedWidth(36)
        self._btn_prev.setToolTip("上一帧")
        self._btn_prev.clicked.connect(self.step_backward_requested)

        self._btn_play = QPushButton("▶ 播放")
        self._btn_play.setObjectName("btnPrimary")
        self._btn_play.clicked.connect(self._on_play_clicked)

        self._btn_next = QPushButton("▶")
        self._btn_next.setFixedWidth(36)
        self._btn_next.setToolTip("下一帧")
        self._btn_next.clicked.connect(self.step_forward_requested)

        btn_row.addWidget(self._btn_prev)
        btn_row.addWidget(self._btn_play)
        btn_row.addWidget(self._btn_next)
        v.addLayout(btn_row)

        btn_stop = QPushButton("■ 停止")
        btn_stop.clicked.connect(self.stop_requested)
        btn_stop.setObjectName("btnDanger")
        v.addWidget(btn_stop)

        # 速度控制
        speed_row = QHBoxLayout()
        speed_label = QLabel("速度:")
        self._speed_combo = QComboBox()
        for s in ["0.25x", "0.5x", "1x", "1.5x", "2x", "4x"]:
            self._speed_combo.addItem(s)
        self._speed_combo.setCurrentIndex(2)
        self._speed_combo.currentIndexChanged.connect(self._on_speed_changed)
        speed_row.addWidget(speed_label)
        speed_row.addWidget(self._speed_combo)
        v.addLayout(speed_row)

        self._playing = False
        return group

    def _build_algorithm_group(self) -> QGroupBox:
        group = QGroupBox("跟踪算法")
        v = QVBoxLayout(group)
        v.setSpacing(6)

        self._algo_combo = QComboBox()
        for name, cls in ALGORITHM_MAP.items():
            tracker = cls()
            self._algo_combo.addItem(name)
            self._algo_combo.setItemData(
                self._algo_combo.count() - 1,
                tracker.description,
                Qt.ToolTipRole
            )
        self._algo_combo.currentTextChanged.connect(self.algorithm_changed)
        v.addWidget(self._algo_combo)

        self._algo_desc = QLabel("高精度，适合形变与旋转目标")
        self._algo_desc.setWordWrap(True)
        self._algo_desc.setStyleSheet("color: #8B949E; font-size: 11px;")
        v.addWidget(self._algo_desc)
        self._algo_combo.currentIndexChanged.connect(self._update_algo_desc)

        # 轨迹长度
        trail_row = QHBoxLayout()
        trail_row.addWidget(QLabel("轨迹长度:"))
        self._trail_spin = QSpinBox()
        self._trail_spin.setRange(10, 500)
        self._trail_spin.setValue(80)
        self._trail_spin.setSuffix(" 帧")
        self._trail_spin.valueChanged.connect(self.trail_length_changed)
        trail_row.addWidget(self._trail_spin)
        v.addLayout(trail_row)

        return group

    def _build_target_group(self) -> QGroupBox:
        group = QGroupBox("目标操作")
        v = QVBoxLayout(group)
        v.setSpacing(6)

        btn_add = QPushButton("+ 框选目标")
        btn_add.setObjectName("btnAccent")
        btn_add.setToolTip("点击后在画面上拖拽选择目标")
        btn_add.clicked.connect(self.add_target_requested)
        v.addWidget(btn_add)

        btn_clear = QPushButton("清除所有目标")
        btn_clear.setObjectName("btnDanger")
        btn_clear.clicked.connect(self.clear_targets_requested)
        v.addWidget(btn_clear)

        return group

    def _on_play_clicked(self):
        if self._playing:
            self._playing = False
            self._btn_play.setText("▶ 播放")
            self._btn_play.setObjectName("btnPrimary")
            self._btn_play.setStyleSheet("")
            self.pause_requested.emit()
        else:
            self._playing = True
            self._btn_play.setText("⏸ 暂停")
            self._btn_play.setObjectName("")
            self.play_requested.emit()

    def set_playing(self, playing: bool):
        self._playing = playing
        if playing:
            self._btn_play.setText("⏸ 暂停")
        else:
            self._btn_play.setText("▶ 播放")

    def _on_speed_changed(self, idx: int):
        speeds = [0.25, 0.5, 1.0, 1.5, 2.0, 4.0]
        self.speed_changed.emit(speeds[idx])

    def _update_algo_desc(self, idx: int):
        item_data = self._algo_combo.itemData(idx, Qt.ToolTipRole)
        if item_data:
            self._algo_desc.setText(item_data)

    def get_algorithm(self) -> str:
        return self._algo_combo.currentText()

    def set_algorithm(self, name: str):
        idx = self._algo_combo.findText(name)
        if idx >= 0:
            self._algo_combo.setCurrentIndex(idx)
