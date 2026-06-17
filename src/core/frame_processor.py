"""
帧处理与渲染 — 在帧上绘制目标框、轨迹、标签等视觉元素。
颜色方案统一在此处管理，方便未来调整。
"""

import math
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np

from core.trajectory import TrackPoint


def draw_tracking_results(
    frame: np.ndarray,
    results: Dict[int, Dict],
    trajectories: Dict[int, List[TrackPoint]],
    show_label: bool = True,
    show_trail: bool = True,
) -> np.ndarray:
    """在帧上绘制所有目标的跟踪结果"""
    out = frame.copy()

    if show_trail:
        _draw_trails(out, trajectories, results)

    for tid, info in results.items():
        color = info["color"]
        label = info["label"]
        ok = info["ok"]
        lost = info.get("lost", False)
        bbox = info.get("bbox")

        if bbox:
            x, y, w, h = bbox
            # 丢失时用橙色虚线框表示不确定
            box_color = (0, 100, 255) if lost else color
            _draw_rounded_rect(out, x, y, w, h, box_color, 2)

            if show_label:
                _draw_target_label(out, x, y, label, tid, color, lost)

    return out


def _draw_trails(
    frame: np.ndarray,
    trajectories: Dict[int, List[TrackPoint]],
    results: Dict[int, Dict],
):
    for tid, points in trajectories.items():
        if len(points) < 2:
            continue
        color = results.get(tid, {}).get("color", (0, 212, 255))
        n = len(points)
        for i in range(1, n):
            # 越近的轨迹点越亮，营造渐隐效果
            alpha = i / n
            intensity = int(255 * alpha)
            c = tuple(int(ch * alpha) for ch in color)
            thickness = max(1, int(2 * alpha))
            p1 = (int(points[i-1].cx), int(points[i-1].cy))
            p2 = (int(points[i].cx), int(points[i].cy))
            cv2.line(frame, p1, p2, c, thickness, cv2.LINE_AA)

        # 最新位置画个小圆点
        latest = points[-1]
        cv2.circle(frame, (int(latest.cx), int(latest.cy)), 3, color, -1, cv2.LINE_AA)


def _draw_rounded_rect(
    img: np.ndarray,
    x: int, y: int, w: int, h: int,
    color: Tuple, thickness: int = 2,
):
    """四角绘制 L 形角标，比完整矩形更清爽"""
    corner = min(20, w // 4, h // 4)
    pts = [
        # 左上
        ((x, y + corner), (x, y), (x + corner, y)),
        # 右上
        ((x + w - corner, y), (x + w, y), (x + w, y + corner)),
        # 右下
        ((x + w, y + h - corner), (x + w, y + h), (x + w - corner, y + h)),
        # 左下
        ((x + corner, y + h), (x, y + h), (x, y + h - corner)),
    ]
    for p1, p2, p3 in pts:
        cv2.line(img, p1, p2, color, thickness, cv2.LINE_AA)
        cv2.line(img, p2, p3, color, thickness, cv2.LINE_AA)


def _draw_target_label(
    img: np.ndarray,
    x: int, y: int,
    label: str, tid: int,
    color: Tuple, lost: bool,
):
    text = f"#{tid} {label}"
    if lost:
        text += " [丢失]"

    font = cv2.FONT_HERSHEY_SIMPLEX
    scale = 0.5
    thick = 1
    (tw, th), baseline = cv2.getTextSize(text, font, scale, thick)

    # 标签背景放在框上方，如果空间不够则放框内
    ty = y - 6 if y > th + 10 else y + th + 6
    tx = x

    # 半透明背景
    overlay = img.copy()
    cv2.rectangle(overlay, (tx - 2, ty - th - 4), (tx + tw + 2, ty + 2),
                  (0, 0, 0), -1)
    cv2.addWeighted(overlay, 0.6, img, 0.4, 0, img)

    cv2.putText(img, text, (tx, ty), font, scale, color, thick, cv2.LINE_AA)


def frame_to_qimage_data(frame: np.ndarray) -> Tuple[bytes, int, int]:
    """将 BGR numpy 帧转为 Qt 可以显示的 RGB bytes"""
    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    h, w = rgb.shape[:2]
    return rgb.tobytes(), w, h


def resize_frame_keep_ratio(frame: np.ndarray, max_w: int, max_h: int) -> np.ndarray:
    """等比缩放帧到显示区域，超出则缩小，不足则不放大"""
    h, w = frame.shape[:2]
    if w <= max_w and h <= max_h:
        return frame
    ratio = min(max_w / w, max_h / h)
    new_w = int(w * ratio)
    new_h = int(h * ratio)
    return cv2.resize(frame, (new_w, new_h), interpolation=cv2.INTER_LINEAR)
