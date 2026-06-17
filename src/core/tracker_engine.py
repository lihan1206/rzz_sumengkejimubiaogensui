"""
追踪引擎 — 管理多个目标的跟踪器实例，协调帧更新和结果汇总。
每个目标独立维护一个 TrackerBase 实例，互不干扰。
"""

from typing import Dict, List, Optional, Tuple, Type

import numpy as np

from core.algorithms.base_tracker import TrackerBase
from core.algorithms.csrt_tracker import CsrtTracker
from core.algorithms.kcf_tracker import KcfTracker
from core.algorithms.mosse_tracker import MosseTracker
from core.algorithms.mil_tracker import MilTracker
from core.algorithms.boosting_tracker import BoostingTracker
from core.trajectory import TrackPoint, TrajectoryManager
from utils.logger import logger


# 算法注册表，保持有序以便 UI 按此顺序列出
ALGORITHM_MAP: Dict[str, Type[TrackerBase]] = {
    "CSRT": CsrtTracker,
    "KCF": KcfTracker,
    "MOSSE": MosseTracker,
    "MIL": MilTracker,
    "Boosting": BoostingTracker,
}

# 目标颜色表（BGR），最多 8 个目标
TARGET_COLORS = [
    (0, 212, 255),   # 青蓝
    (57, 211, 83),   # 绿
    (255, 107, 53),  # 橙
    (255, 59, 105),  # 红
    (180, 100, 255), # 紫
    (255, 200, 0),   # 黄
    (0, 150, 255),   # 蓝
    (0, 255, 200),   # 青绿
]

MAX_TARGETS = 8


class TargetState:
    __slots__ = ("tracker", "color", "label", "active", "bbox")

    def __init__(self, tracker: TrackerBase, color: Tuple, label: str):
        self.tracker = tracker
        self.color = color
        self.label = label
        self.active = True
        self.bbox: Optional[Tuple[int, int, int, int]] = None


class TrackerEngine:
    def __init__(self, algorithm_name: str = "CSRT", trail_length: int = 80):
        self._algo_name = algorithm_name
        self._targets: Dict[int, TargetState] = {}
        self._next_id = 1
        self.trajectory_mgr = TrajectoryManager(trail_length)
        self._frame_count = 0

    def set_algorithm(self, name: str):
        if name not in ALGORITHM_MAP:
            raise ValueError(f"未知算法: {name}")
        # 切换算法时清空所有目标，因为不同算法的内部状态不兼容
        if name != self._algo_name:
            self.clear_all_targets()
        self._algo_name = name

    @property
    def algorithm_name(self) -> str:
        return self._algo_name

    @property
    def target_count(self) -> int:
        return len(self._targets)

    def add_target(self, frame: np.ndarray, bbox: Tuple[int, int, int, int], label: str = "") -> Optional[int]:
        if len(self._targets) >= MAX_TARGETS:
            logger.warn(f"已达到最大目标数 {MAX_TARGETS}，无法继续添加")
            return None

        tid = self._next_id
        self._next_id += 1

        color = TARGET_COLORS[(tid - 1) % len(TARGET_COLORS)]
        tracker_cls = ALGORITHM_MAP[self._algo_name]
        tracker = tracker_cls()

        if not tracker.init(frame, bbox):
            logger.warn(f"目标 #{tid} 初始化失败，可能是选区过小或区域无效")
            return None

        display_label = label or f"目标 {tid}"
        state = TargetState(tracker, color, display_label)
        state.bbox = bbox
        self._targets[tid] = state

        traj = self.trajectory_mgr.get_or_create(tid)
        x, y, w, h = bbox
        traj.add(TrackPoint(self._frame_count, x, y, w, h))

        logger.track(f"目标 #{tid} [{display_label}] 已初始化，算法: {self._algo_name}，位置: {bbox}")
        return tid

    def reinit_target(self, tid: int, frame: np.ndarray, bbox: Tuple[int, int, int, int]) -> bool:
        if tid not in self._targets:
            return False
        state = self._targets[tid]
        tracker_cls = ALGORITHM_MAP[self._algo_name]
        state.tracker = tracker_cls()
        ok = state.tracker.init(frame, bbox)
        if ok:
            state.bbox = bbox
            state.active = True
            logger.track(f"目标 #{tid} [{state.label}] 已重新初始化，位置: {bbox}")
        return ok

    def remove_target(self, tid: int):
        if tid in self._targets:
            label = self._targets[tid].label
            del self._targets[tid]
            logger.track(f"目标 #{tid} [{label}] 已移除")

    def clear_all_targets(self):
        self._targets.clear()
        self.trajectory_mgr.clear_all()
        self._next_id = 1
        self._frame_count = 0

    def update(self, frame: np.ndarray) -> Dict[int, Dict]:
        """
        处理一帧，返回各目标的跟踪结果。
        返回格式: {tid: {"bbox": (x,y,w,h), "ok": bool, "color": (b,g,r), "label": str}}
        """
        self._frame_count += 1
        results = {}

        for tid, state in list(self._targets.items()):
            if not state.active:
                continue

            ok, bbox = state.tracker.update(frame)

            if ok:
                state.bbox = bbox
                x, y, w, h = bbox
                traj = self.trajectory_mgr.get_or_create(tid)
                traj.add(TrackPoint(self._frame_count, x, y, w, h))

                if state.tracker.is_lost:
                    # 刚恢复
                    logger.track(f"目标 #{tid} [{state.label}] 已重新捕获，帧: {self._frame_count}")
            else:
                if state.tracker.is_lost and not self._just_logged_lost(tid):
                    logger.track(f"目标 #{tid} [{state.label}] 跟踪丢失，帧: {self._frame_count}")

            results[tid] = {
                "bbox": state.bbox if ok else None,
                "ok": ok,
                "color": state.color,
                "label": state.label,
                "lost": state.tracker.is_lost,
            }

        return results

    def _just_logged_lost(self, tid: int) -> bool:
        """防止连续丢失时每帧都刷日志，仅在刚丢失时记录一次"""
        state = self._targets.get(tid)
        if not state:
            return True
        return state.tracker._lost_count != state.tracker.lost_threshold

    def get_target_color(self, tid: int) -> Optional[Tuple]:
        state = self._targets.get(tid)
        return state.color if state else None

    def get_target_label(self, tid: int) -> str:
        state = self._targets.get(tid)
        return state.label if state else ""

    def set_target_label(self, tid: int, label: str):
        if tid in self._targets:
            self._targets[tid].label = label

    def get_all_targets(self) -> Dict[int, TargetState]:
        return dict(self._targets)

    @property
    def frame_count(self) -> int:
        return self._frame_count

    def set_trail_length(self, length: int):
        self.trajectory_mgr.set_trail_length(length)
