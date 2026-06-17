from core.algorithms.base_tracker import TrackerBase
import cv2


class MilTracker(TrackerBase):
    """
    MIL (Multiple Instance Learning)
    对短暂遮挡有一定鲁棒性，速度中等，但在完全遮挡时仍会漂移。
    """

    def _create_cv_tracker(self):
        return cv2.TrackerMIL_create()

    @property
    def name(self) -> str:
        return "MIL"

    @property
    def description(self) -> str:
        return "对短暂遮挡鲁棒，速度中等"
