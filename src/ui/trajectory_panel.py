"""
右侧信息面板 — 目标列表、轨迹统计、坐标显示、性能指标。
数据刷新频率与视频帧率相同，使用 update_* 方法从主窗口推送数据。
"""

from typing import Dict, Optional, Tuple

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QColor
from PyQt5.QtWidgets import (
    QFrame, QGroupBox, QHBoxLayout, QLabel, QListWidget,
    QListWidgetItem, QPushButton, QSizePolicy, QVBoxLayout, QWidget,
)


class ColorDot(QLabel):
    def __init__(self, color: Tuple[int, int, int], parent=None):
        super().__init__(parent)
        r, g, b = color[2], color[1], color[0]  # BGR->RGB
        self.setFixedSize(12, 12)
        self.setStyleSheet(
            f"background-color: rgb({r},{g},{b}); border-radius: 6px;"
        )


class TargetListItem(QWidget):
    rename_requested = pyqtSignal(int, str)
    remove_requested = pyqtSignal(int)
    reinit_requested = pyqtSignal(int)

    def __init__(self, tid: int, label: str, color: Tuple, parent=None):
        super().__init__(parent)
        self.tid = tid
        h = QHBoxLayout(self)
        h.setContentsMargins(4, 2, 4, 2)
        h.setSpacing(6)

        h.addWidget(ColorDot(color))

        self._label = QLabel(f"#{tid} {label}")
        self._label.setStyleSheet("color: #C9D1D9; font-size: 12px;")
        h.addWidget(self._label)
        h.addStretch()

        btn_reinit = QPushButton("重选")
        btn_reinit.setFixedSize(40, 22)
        btn_reinit.setStyleSheet("font-size: 11px; padding: 0;")
        btn_reinit.setToolTip("重新框选该目标")
        btn_reinit.clicked.connect(lambda: self.reinit_requested.emit(self.tid))
        h.addWidget(btn_reinit)

        btn_del = QPushButton("×")
        btn_del.setFixedSize(24, 22)
        btn_del.setObjectName("btnDanger")
        btn_del.setStyleSheet("font-size: 13px; padding: 0; border: none;")
        btn_del.clicked.connect(lambda: self.remove_requested.emit(self.tid))
        h.addWidget(btn_del)

    def set_lost(self, lost: bool):
        color = "#FF6B35" if lost else "#C9D1D9"
        suffix = " [丢失]" if lost else ""
        self._label.setStyleSheet(f"color: {color}; font-size: 12px;")


class TrajectoryPanel(QWidget):
    remove_target = pyqtSignal(int)
    reinit_target = pyqtSignal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedWidth(220)
        self.setObjectName("rightPanel")
        self._items: Dict[int, QListWidgetItem] = {}
        self._item_widgets: Dict[int, TargetListItem] = {}
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(10)

        layout.addWidget(self._build_target_list())
        layout.addWidget(self._build_coord_group())
        layout.addWidget(self._build_perf_group())
        layout.addStretch()

    def _build_target_list(self) -> QGroupBox:
        group = QGroupBox("目标列表")
        v = QVBoxLayout(group)
        v.setContentsMargins(6, 8, 6, 6)

        self._list = QListWidget()
        self._list.setFixedHeight(160)
        self._list.setSpacing(2)
        v.addWidget(self._list)

        return group

    def _build_coord_group(self) -> QGroupBox:
        group = QGroupBox("坐标信息")
        g = QVBoxLayout(group)
        g.setSpacing(4)

        self._lbl_target = QLabel("目标: —")
        self._lbl_x = self._make_value_row(g, "X:")
        self._lbl_y = self._make_value_row(g, "Y:")
        self._lbl_w = self._make_value_row(g, "宽:")
        self._lbl_h = self._make_value_row(g, "高:")
        self._lbl_speed = self._make_value_row(g, "速度:")
        self._lbl_dist = self._make_value_row(g, "总位移:")
        self._lbl_area = self._make_value_row(g, "面积:")

        return group

    def _make_value_row(self, parent_layout, label_text: str) -> QLabel:
        h = QHBoxLayout()
        lbl = QLabel(label_text)
        lbl.setStyleSheet("color: #8B949E; font-size: 12px;")
        lbl.setFixedWidth(48)
        val = QLabel("—")
        val.setObjectName("labelValue")
        val.setStyleSheet("color: #39D353; font-size: 12px; font-weight: bold;")
        h.addWidget(lbl)
        h.addWidget(val)
        h.addStretch()
        parent_layout.addLayout(h)
        return val

    def _build_perf_group(self) -> QGroupBox:
        group = QGroupBox("性能指标")
        g = QVBoxLayout(group)
        g.setSpacing(4)

        self._lbl_fps = self._make_value_row(g, "FPS:")
        self._lbl_algo = self._make_value_row(g, "算法:")
        self._lbl_frame = self._make_value_row(g, "帧号:")
        self._lbl_count = self._make_value_row(g, "目标数:")

        return group

    def add_target(self, tid: int, label: str, color: Tuple):
        item_widget = TargetListItem(tid, label, color)
        item_widget.remove_requested.connect(self.remove_target)
        item_widget.reinit_requested.connect(self.reinit_target)

        item = QListWidgetItem(self._list)
        item.setSizeHint(item_widget.sizeHint())
        self._list.addItem(item)
        self._list.setItemWidget(item, item_widget)

        self._items[tid] = item
        self._item_widgets[tid] = item_widget

    def remove_target_item(self, tid: int):
        if tid in self._items:
            row = self._list.row(self._items[tid])
            self._list.takeItem(row)
            del self._items[tid]
            del self._item_widgets[tid]

    def clear_targets(self):
        self._list.clear()
        self._items.clear()
        self._item_widgets.clear()

    def update_target_status(self, tid: int, lost: bool):
        widget = self._item_widgets.get(tid)
        if widget:
            widget.set_lost(lost)

    def update_coord_info(
        self,
        tid: Optional[int],
        x: int, y: int, w: int, h: int,
        speed: float, total_dist: float,
    ):
        if tid is None:
            for lbl in [self._lbl_x, self._lbl_y, self._lbl_w, self._lbl_h,
                        self._lbl_speed, self._lbl_dist, self._lbl_area]:
                lbl.setText("—")
            return

        self._lbl_x.setText(str(x))
        self._lbl_y.setText(str(y))
        self._lbl_w.setText(str(w))
        self._lbl_h.setText(str(h))
        self._lbl_speed.setText(f"{speed:.1f} px/帧")
        self._lbl_dist.setText(f"{total_dist:.0f} px")
        self._lbl_area.setText(f"{w * h} px²")

    def update_perf(self, fps: float, algo: str, frame_no: int, target_count: int):
        fps_color = "#39D353" if fps >= 20 else "#FF6B35" if fps >= 10 else "#F85149"
        self._lbl_fps.setText(f"<span style='color:{fps_color}'>{fps:.1f}</span>")
        self._lbl_fps.setTextFormat(Qt.RichText)
        self._lbl_algo.setText(algo)
        self._lbl_frame.setText(str(frame_no))
        self._lbl_count.setText(str(target_count))
