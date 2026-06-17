"""
视频画布控件 — 负责显示视频帧和响应 ROI 绘制操作。
鼠标绘制 ROI 时需要在显示坐标和视频原始坐标之间换算，
因为画布通常经过等比缩放，坐标比例不是 1:1。
"""

from typing import Optional, Tuple

import numpy as np
from PyQt5.QtCore import QPoint, QRect, QSize, Qt, pyqtSignal
from PyQt5.QtGui import QColor, QCursor, QImage, QPainter, QPen, QPixmap
from PyQt5.QtWidgets import QLabel, QSizePolicy, QWidget


class CanvasWidget(QWidget):
    # 用户完成一次 ROI 框选时发射，参数为视频原始坐标 (x, y, w, h)
    roi_selected = pyqtSignal(int, int, int, int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(480, 320)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setStyleSheet("background-color: #010409;")
        self.setCursor(Qt.CrossCursor)

        self._pixmap: Optional[QPixmap] = None
        self._frame_size: Tuple[int, int] = (1, 1)  # 原始视频尺寸 (w, h)
        self._display_rect = QRect()  # 当前帧在 Widget 中的实际显示矩形

        # ROI 绘制状态
        self._drawing = False
        self._draw_enabled = False
        self._roi_start: Optional[QPoint] = None
        self._roi_current: Optional[QPoint] = None

        # 提示文字
        self._hint = "请打开视频或摄像头"

    def set_frame(self, rgb_bytes: bytes, w: int, h: int):
        """接收来自视频线程的 RGB 数据，转为 QPixmap 并刷新"""
        img = QImage(rgb_bytes, w, h, w * 3, QImage.Format_RGB888)
        self._pixmap = QPixmap.fromImage(img)
        self._frame_size = (w, h)
        self._update_display_rect()
        self.update()

    def set_hint(self, text: str):
        self._hint = text
        self._pixmap = None
        self.update()

    def enable_drawing(self, enabled: bool):
        self._draw_enabled = enabled
        if enabled:
            self.setCursor(Qt.CrossCursor)
        else:
            self.setCursor(Qt.ArrowCursor)
            self._drawing = False
            self._roi_start = None
            self._roi_current = None
            self.update()

    def _update_display_rect(self):
        if self._pixmap is None:
            return
        pw, ph = self._pixmap.width(), self._pixmap.height()
        ww, wh = self.width(), self.height()
        if pw <= 0 or ph <= 0:
            return
        ratio = min(ww / pw, wh / ph)
        nw = int(pw * ratio)
        nh = int(ph * ratio)
        ox = (ww - nw) // 2
        oy = (wh - nh) // 2
        self._display_rect = QRect(ox, oy, nw, nh)

    def _widget_to_video(self, pt: QPoint) -> Tuple[int, int]:
        """把 Widget 坐标转换为原始视频坐标"""
        dr = self._display_rect
        if dr.width() <= 0 or dr.height() <= 0:
            return (0, 0)
        rx = (pt.x() - dr.x()) / dr.width()
        ry = (pt.y() - dr.y()) / dr.height()
        vx = int(rx * self._frame_size[0])
        vy = int(ry * self._frame_size[1])
        vx = max(0, min(vx, self._frame_size[0] - 1))
        vy = max(0, min(vy, self._frame_size[1] - 1))
        return (vx, vy)

    def mousePressEvent(self, event):
        if self._draw_enabled and event.button() == Qt.LeftButton:
            if self._display_rect.contains(event.pos()):
                self._drawing = True
                self._roi_start = event.pos()
                self._roi_current = event.pos()

    def mouseMoveEvent(self, event):
        if self._drawing:
            self._roi_current = event.pos()
            self.update()

    def mouseReleaseEvent(self, event):
        if self._drawing and event.button() == Qt.LeftButton:
            self._drawing = False
            if self._roi_start and self._roi_current:
                p1 = self._roi_start
                p2 = self._roi_current
                # 转为视频坐标
                vx1, vy1 = self._widget_to_video(p1)
                vx2, vy2 = self._widget_to_video(p2)
                x = min(vx1, vx2)
                y = min(vy1, vy2)
                w = abs(vx2 - vx1)
                h = abs(vy2 - vy1)
                # 过滤过小的框，防止误操作
                if w > 10 and h > 10:
                    self.roi_selected.emit(x, y, w, h)
            self._roi_start = None
            self._roi_current = None
            self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.fillRect(self.rect(), QColor("#010409"))

        if self._pixmap:
            painter.drawPixmap(self._display_rect, self._pixmap)
            self._draw_roi_overlay(painter)
        else:
            self._draw_placeholder(painter)

    def _draw_roi_overlay(self, painter: QPainter):
        if not self._drawing or not self._roi_start or not self._roi_current:
            return
        p1, p2 = self._roi_start, self._roi_current
        rect = QRect(
            min(p1.x(), p2.x()), min(p1.y(), p2.y()),
            abs(p2.x() - p1.x()), abs(p2.y() - p1.y()),
        )
        # 半透明填充
        painter.fillRect(rect, QColor(0, 212, 255, 40))
        # 边框
        pen = QPen(QColor(0, 212, 255), 1, Qt.DashLine)
        painter.setPen(pen)
        painter.drawRect(rect)
        # 四角加粗
        pen2 = QPen(QColor(0, 212, 255), 2, Qt.SolidLine)
        painter.setPen(pen2)
        corner = 10
        for cx, cy in [(rect.left(), rect.top()), (rect.right(), rect.top()),
                       (rect.left(), rect.bottom()), (rect.right(), rect.bottom())]:
            dx = 1 if cx == rect.left() else -1
            dy = 1 if cy == rect.top() else -1
            painter.drawLine(cx, cy, cx + dx * corner, cy)
            painter.drawLine(cx, cy, cx, cy + dy * corner)

    def _draw_placeholder(self, painter: QPainter):
        from PyQt5.QtGui import QFont
        painter.setPen(QColor("#30363D"))
        font = QFont("Microsoft YaHei UI", 14)
        painter.setFont(font)
        painter.drawText(self.rect(), Qt.AlignCenter, self._hint)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._update_display_rect()
