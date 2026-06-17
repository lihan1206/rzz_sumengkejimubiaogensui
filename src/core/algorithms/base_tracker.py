"""
跟踪算法基类 — 定义统一接口，各算法封装自己的初始化和参数细节。
"""

from abc import ABC, abstractmethod
from typing import Optional, Tuple

import cv2
import numpy as np


class TrackerBase(ABC):
    """
    所有跟踪器的基类。
    子类只需实现 _create_cv_tracker 返回 OpenCV tracker 实例。
    """

    def __init__(self):
        self._tracker = None
        self._initialized = False
        self._lost_count = 0
        # 连续丢失超过此帧数才标记为真正丢失，减少短暂遮挡误报
        self.lost_threshold = 5

    def init(self, frame: np.ndarray, bbox: Tuple[int, int, int, int]) -> bool:
        self._tracker = self._create_cv_tracker()
        ok = self._tracker.init(frame, bbox)
        self._initialized = ok
        self._lost_count = 0
        return ok

    def update(self, frame: np.ndarray) -> Tuple[bool, Tuple[int, int, int, int]]:
        if not self._initialized or self._tracker is None:
            return False, (0, 0, 0, 0)
        ok, bbox = self._tracker.update(frame)
        if ok:
            self._lost_count = 0
            x, y, w, h = [int(v) for v in bbox]
            return True, (x, y, w, h)
        else:
            self._lost_count += 1
            return False, (0, 0, 0, 0)

    @property
    def is_lost(self) -> bool:
        return self._lost_count >= self.lost_threshold

    @property
    def is_initialized(self) -> bool:
        return self._initialized

    @abstractmethod
    def _create_cv_tracker(self):
        pass

    @property
    @abstractmethod
    def name(self) -> str:
        pass

    @property
    def description(self) -> str:
        return ""

    def reset(self):
        self._tracker = None
        self._initialized = False
        self._lost_count = 0
