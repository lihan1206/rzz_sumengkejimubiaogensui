from core.algorithms.base_tracker import TrackerBase
import cv2


class BoostingTracker(TrackerBase):
    """
    Boosting (AdaBoost)
    经典算法，学习速度慢，精度一般，作为基准对比使用。
    新版 OpenCV 已将其移入 legacy 模块。
    """

    def _create_cv_tracker(self):
        return cv2.legacy.TrackerBoosting_create()

    @property
    def name(self) -> str:
        return "Boosting"

    @property
    def description(self) -> str:
        return "经典基准算法，精度一般，适合对比研究"
