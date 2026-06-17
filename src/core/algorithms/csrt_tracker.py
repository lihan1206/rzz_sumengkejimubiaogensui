from core.algorithms.base_tracker import TrackerBase
import cv2


class CsrtTracker(TrackerBase):
    """
    CSRT (Channel and Spatial Reliability Tracker)
    精度最高，但计算量比 KCF 大约 3 倍，适合对精度敏感的场景。
    """

    def _create_cv_tracker(self):
        return cv2.TrackerCSRT_create()

    @property
    def name(self) -> str:
        return "CSRT"

    @property
    def description(self) -> str:
        return "高精度，适合形变与旋转目标，速度中等"
