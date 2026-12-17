"""Wrapper around the YOLO model. Only this file knows about Ultralytics."""

import threading
import time
from dataclasses import dataclass
from pathlib import Path

from PIL import Image
from ultralytics import YOLO


@dataclass
class Box:
    class_name: str
    confidence: float
    x1: float
    y1: float
    x2: float
    y2: float


class Detector:
    def __init__(self, weights: str, iou: float):
        self.name = Path(weights).stem
        self.iou = iou
        self._model = YOLO(weights)
        # Ultralytics models are not thread-safe, and FastAPI uses threads.
        self._lock = threading.Lock()
        # The first run is slow; do it now so it does not distort timings.
        self.detect(Image.new("RGB", (640, 640)), conf=0.5)

    def detect(self, image: Image.Image, conf: float) -> tuple[list[Box], float]:
        """Return the detected boxes and the time taken in milliseconds.

        The time covers preprocessing, the network and NMS.
        """
        with self._lock:
            start = time.perf_counter()
            result = self._model.predict(
                image, conf=conf, iou=self.iou, device="cpu", verbose=False
            )[0]
            elapsed_ms = (time.perf_counter() - start) * 1000

        boxes = []
        for xyxy, score, class_id in zip(
            result.boxes.xyxy.tolist(),
            result.boxes.conf.tolist(),
            result.boxes.cls.tolist(),
        ):
            x1, y1, x2, y2 = (round(value, 1) for value in xyxy)
            name = result.names[int(class_id)]
            boxes.append(Box(name, round(score, 4), x1, y1, x2, y2))
        return boxes, round(elapsed_ms, 1)
