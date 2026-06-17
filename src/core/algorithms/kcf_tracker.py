from core.algorithms.base_tracker import TrackerBase
import cv2


class KcfTracker(TrackerBase):
    """
    KCF (Kernelized Correlation Filters)
    速度快，内存占用低，适合快速移动的小目标，对形变敏感。
    """

    def _create_cv_tracker(self):
        return cv2.TrackerKCF_create()

    @property
    def name(self) -> str:
        return "KCF"

    @property
    def description(self) -> str:
        return "高速，适合小目标快速运动，对形变适应性弱"
