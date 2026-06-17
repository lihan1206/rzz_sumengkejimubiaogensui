from core.algorithms.base_tracker import TrackerBase
import cv2


class MosseTracker(TrackerBase):
    """
    MOSSE (Minimum Output Sum of Squared Error)
    速度极快（>100fps），精度较低，适合对实时性要求极高的场景。
    """

    def _create_cv_tracker(self):
        return cv2.legacy.TrackerMOSSE_create()

    @property
    def name(self) -> str:
        return "MOSSE"

    @property
    def description(self) -> str:
        return "极速 (>100fps)，精度较低，适合实时性优先场景"
