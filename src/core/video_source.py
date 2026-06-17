"""
视频源抽象层 — 统一视频文件、图像序列、摄像头的帧读取接口。
用抽象基类而非条件分支，是因为三种来源的生命周期管理差异太大。
"""

import os
import re
import time
from abc import ABC, abstractmethod
from pathlib import Path
from typing import List, Optional, Tuple

import cv2
import numpy as np


class VideoSourceBase(ABC):
    @abstractmethod
    def read(self) -> Tuple[bool, Optional[np.ndarray]]:
        """读取下一帧，返回 (成功标志, 帧数据)"""

    @abstractmethod
    def seek(self, frame_index: int):
        """跳转到指定帧（摄像头不支持）"""

    @abstractmethod
    def release(self):
        pass

    @property
    @abstractmethod
    def total_frames(self) -> int:
        """总帧数，实时源返回 -1"""

    @property
    @abstractmethod
    def current_frame(self) -> int:
        pass

    @property
    @abstractmethod
    def fps(self) -> float:
        pass

    @property
    @abstractmethod
    def frame_size(self) -> Tuple[int, int]:
        """(width, height)"""

    @property
    def is_live(self) -> bool:
        return self.total_frames < 0

    def rewind(self):
        self.seek(0)


class FileVideoSource(VideoSourceBase):
    """本地视频文件"""

    def __init__(self, path: str):
        self._cap = cv2.VideoCapture(path)
        if not self._cap.isOpened():
            raise IOError(f"无法打开视频文件: {path}")
        self._path = path
        self._total = int(self._cap.get(cv2.CAP_PROP_FRAME_COUNT))
        self._fps = self._cap.get(cv2.CAP_PROP_FPS) or 25.0
        self._w = int(self._cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        self._h = int(self._cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        self._current = 0

    def read(self) -> Tuple[bool, Optional[np.ndarray]]:
        ok, frame = self._cap.read()
        if ok:
            self._current += 1
        return ok, frame

    def seek(self, frame_index: int):
        self._cap.set(cv2.CAP_PROP_POS_FRAMES, frame_index)
        self._current = frame_index

    def release(self):
        self._cap.release()

    @property
    def total_frames(self) -> int:
        return self._total

    @property
    def current_frame(self) -> int:
        return self._current

    @property
    def fps(self) -> float:
        return self._fps

    @property
    def frame_size(self) -> Tuple[int, int]:
        return (self._w, self._h)


class ImageSequenceSource(VideoSourceBase):
    """图像序列目录，按文件名自然排序"""

    _IMG_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".tiff", ".tif"}

    def __init__(self, directory: str, fps: float = 25.0):
        files = sorted(
            [f for f in Path(directory).iterdir()
             if f.suffix.lower() in self._IMG_EXTS],
            key=lambda p: self._natural_key(p.name)
        )
        if not files:
            raise IOError(f"目录中没有找到图像文件: {directory}")
        self._files: List[Path] = files
        self._fps = fps
        self._current = 0
        # 读取第一帧确认尺寸
        first = cv2.imread(str(self._files[0]))
        if first is None:
            raise IOError("无法读取图像序列第一帧")
        self._h, self._w = first.shape[:2]

    @staticmethod
    def _natural_key(s: str) -> List:
        """数字部分按数值排序，而非字母顺序，避免 frame_2 排在 frame_10 后面"""
        parts = re.split(r"(\d+)", s)
        return [int(p) if p.isdigit() else p.lower() for p in parts]

    def read(self) -> Tuple[bool, Optional[np.ndarray]]:
        if self._current >= len(self._files):
            return False, None
        frame = cv2.imread(str(self._files[self._current]))
        if frame is None:
            return False, None
        self._current += 1
        return True, frame

    def seek(self, frame_index: int):
        self._current = max(0, min(frame_index, len(self._files) - 1))

    def release(self):
        pass

    @property
    def total_frames(self) -> int:
        return len(self._files)

    @property
    def current_frame(self) -> int:
        return self._current

    @property
    def fps(self) -> float:
        return self._fps

    @property
    def frame_size(self) -> Tuple[int, int]:
        return (self._w, self._h)


class SingleImageSource(VideoSourceBase):
    """单张静态图像，无限循环读取同一帧"""

    def __init__(self, path: str):
        frame = cv2.imread(path)
        if frame is None:
            raise IOError(f"无法读取图像: {path}")
        self._frame = frame
        self._h, self._w = frame.shape[:2]
        self._read = False

    def read(self) -> Tuple[bool, Optional[np.ndarray]]:
        return True, self._frame.copy()

    def seek(self, frame_index: int):
        pass

    def release(self):
        pass

    @property
    def total_frames(self) -> int:
        return 1

    @property
    def current_frame(self) -> int:
        return 0

    @property
    def fps(self) -> float:
        return 1.0

    @property
    def frame_size(self) -> Tuple[int, int]:
        return (self._w, self._h)


class CameraSource(VideoSourceBase):
    """摄像头实时流"""

    def __init__(self, index: int = 0):
        self._cap = cv2.VideoCapture(index, cv2.CAP_DSHOW)
        if not self._cap.isOpened():
            # DSHOW 失败时尝试默认后端
            self._cap = cv2.VideoCapture(index)
        if not self._cap.isOpened():
            raise IOError(f"无法打开摄像头 #{index}，请检查摄像头连接")
        # 尽量请求高分辨率
        self._cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
        self._cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
        self._w = int(self._cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        self._h = int(self._cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        self._fps = self._cap.get(cv2.CAP_PROP_FPS) or 30.0
        self._current = 0

    def read(self) -> Tuple[bool, Optional[np.ndarray]]:
        ok, frame = self._cap.read()
        if ok:
            self._current += 1
        return ok, frame

    def seek(self, frame_index: int):
        pass  # 实时流不支持

    def release(self):
        self._cap.release()

    @property
    def total_frames(self) -> int:
        return -1

    @property
    def current_frame(self) -> int:
        return self._current

    @property
    def fps(self) -> float:
        return self._fps

    @property
    def frame_size(self) -> Tuple[int, int]:
        return (self._w, self._h)


def detect_cameras(max_check: int = 5) -> List[int]:
    """枚举可用摄像头索引，仅检查前 max_check 个避免等待太久"""
    available = []
    for i in range(max_check):
        cap = cv2.VideoCapture(i, cv2.CAP_DSHOW)
        if cap.isOpened():
            available.append(i)
            cap.release()
    return available
