"""
导出功能 — CSV / 视频 / 截图 / 轨迹图像
各导出方法互相独立，出错不影响其他功能。
"""

import csv
import os
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np

from utils.logger import logger


def export_trajectory_csv(
    trajectory_data: Dict[int, List[Tuple]],
    output_path: str,
) -> bool:
    """
    trajectory_data: {target_id: [(frame_no, x, y, w, h, conf), ...]}
    CSV 按帧号升序排列，多目标交错写入。
    """
    try:
        rows = []
        for tid, points in trajectory_data.items():
            for p in points:
                rows.append((p[0], tid, p[1], p[2], p[3], p[4], round(p[5], 4) if len(p) > 5 else 1.0))
        rows.sort(key=lambda r: (r[0], r[1]))

        with open(output_path, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f)
            writer.writerow(["帧号", "目标ID", "X", "Y", "宽", "高", "置信度"])
            writer.writerows(rows)
        logger.info(f"轨迹数据已导出: {output_path}")
        return True
    except OSError as e:
        logger.error(f"CSV 导出失败: {e}")
        return False


def export_screenshot(frame: np.ndarray, output_path: str) -> bool:
    try:
        cv2.imwrite(output_path, frame)
        logger.info(f"截图已保存: {output_path}")
        return True
    except Exception as e:
        logger.error(f"截图保存失败: {e}")
        return False


def export_trajectory_image(
    background: np.ndarray,
    trajectory_data: Dict[int, List[Tuple]],
    colors: Dict[int, Tuple[int, int, int]],
    output_path: str,
) -> bool:
    """在第一帧背景上叠加所有目标的完整轨迹"""
    try:
        canvas = background.copy()
        for tid, points in trajectory_data.items():
            color = colors.get(tid, (0, 212, 255))
            coords = [(int(p[1] + p[3] / 2), int(p[2] + p[4] / 2)) for p in points]
            for i in range(1, len(coords)):
                alpha = max(0.3, i / len(coords))
                cv2.line(canvas, coords[i - 1], coords[i], color, 2, cv2.LINE_AA)
            if coords:
                cv2.circle(canvas, coords[-1], 5, color, -1, cv2.LINE_AA)
        cv2.imwrite(output_path, canvas)
        logger.info(f"轨迹图像已导出: {output_path}")
        return True
    except Exception as e:
        logger.error(f"轨迹图像导出失败: {e}")
        return False


class VideoExporter:
    """逐帧写入带目标框的视频，支持中途中断"""

    def __init__(self, output_path: str, fps: float, frame_size: Tuple[int, int]):
        fourcc = cv2.VideoWriter_fourcc(*"mp4v")
        self._writer = cv2.VideoWriter(output_path, fourcc, fps, frame_size)
        self._path = output_path
        self._count = 0
        if not self._writer.isOpened():
            raise IOError(f"无法创建视频文件: {output_path}")

    def write(self, frame: np.ndarray):
        self._writer.write(frame)
        self._count += 1

    def close(self):
        self._writer.release()
        logger.info(f"视频已导出 ({self._count} 帧): {self._path}")

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
