"""
轨迹数据模型 — 存储和分析目标运动历史。
速度用中心点位移估算，单位为像素/帧，足够用于定性分析。
"""

import math
from collections import deque
from typing import Deque, Dict, List, Optional, Tuple


class TrackPoint:
    __slots__ = ("frame_no", "x", "y", "w", "h", "conf", "cx", "cy")

    def __init__(self, frame_no: int, x: int, y: int, w: int, h: int, conf: float = 1.0):
        self.frame_no = frame_no
        self.x = x
        self.y = y
        self.w = w
        self.h = h
        self.conf = conf
        self.cx = x + w / 2
        self.cy = y + h / 2

    def as_tuple(self) -> Tuple:
        return (self.frame_no, self.x, self.y, self.w, self.h, self.conf)

    def rect(self) -> Tuple[int, int, int, int]:
        return (self.x, self.y, self.w, self.h)


class TargetTrajectory:
    def __init__(self, target_id: int, trail_length: int = 80):
        self.target_id = target_id
        self._trail_length = trail_length
        # deque 用于高效的头部删除
        self._points: Deque[TrackPoint] = deque(maxlen=trail_length)
        self._all_points: List[TrackPoint] = []  # 完整历史用于导出

    def add(self, point: TrackPoint):
        self._points.append(point)
        self._all_points.append(point)

    @property
    def latest(self) -> Optional[TrackPoint]:
        return self._points[-1] if self._points else None

    @property
    def trail_points(self) -> List[TrackPoint]:
        return list(self._points)

    @property
    def all_points(self) -> List[TrackPoint]:
        return self._all_points

    def current_speed(self) -> float:
        """像素/帧，用最近两个有效点估算"""
        pts = list(self._points)
        if len(pts) < 2:
            return 0.0
        p1, p2 = pts[-2], pts[-1]
        dx = p2.cx - p1.cx
        dy = p2.cy - p1.cy
        return math.sqrt(dx * dx + dy * dy)

    def average_speed(self, last_n: int = 10) -> float:
        pts = list(self._points)[-last_n:]
        if len(pts) < 2:
            return 0.0
        total = sum(
            math.sqrt((pts[i].cx - pts[i-1].cx)**2 + (pts[i].cy - pts[i-1].cy)**2)
            for i in range(1, len(pts))
        )
        return total / (len(pts) - 1)

    def total_distance(self) -> float:
        pts = self._all_points
        if len(pts) < 2:
            return 0.0
        return sum(
            math.sqrt((pts[i].cx - pts[i-1].cx)**2 + (pts[i].cy - pts[i-1].cy)**2)
            for i in range(1, len(pts))
        )

    def clear(self):
        self._points.clear()
        self._all_points.clear()

    def set_trail_length(self, length: int):
        self._trail_length = length
        new_q: Deque[TrackPoint] = deque(self._points, maxlen=length)
        self._points = new_q


class TrajectoryManager:
    """管理所有目标的轨迹实例"""

    def __init__(self, trail_length: int = 80):
        self._trajectories: Dict[int, TargetTrajectory] = {}
        self._trail_length = trail_length

    def get_or_create(self, target_id: int) -> TargetTrajectory:
        if target_id not in self._trajectories:
            self._trajectories[target_id] = TargetTrajectory(target_id, self._trail_length)
        return self._trajectories[target_id]

    def get(self, target_id: int) -> Optional[TargetTrajectory]:
        return self._trajectories.get(target_id)

    def remove(self, target_id: int):
        self._trajectories.pop(target_id, None)

    def clear_all(self):
        self._trajectories.clear()

    def all_export_data(self) -> Dict[int, List[Tuple]]:
        return {
            tid: [p.as_tuple() for p in traj.all_points]
            for tid, traj in self._trajectories.items()
        }

    def set_trail_length(self, length: int):
        self._trail_length = length
        for traj in self._trajectories.values():
            traj.set_trail_length(length)

    @property
    def target_ids(self) -> List[int]:
        return list(self._trajectories.keys())
