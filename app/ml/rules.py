"""Business rules applied to detections. Plain Python, no model or database."""

from collections.abc import Iterable

PERSON = "person"
VEHICLES = {"car", "truck", "bus", "motorcycle"}  # COCO class names

# A new model box overlapping a human-corrected box this much is the same object.
SAME_OBJECT_IOU = 0.5


def assess(class_names: Iterable[str], max_people: int) -> tuple[int, str]:
    """Return (people_count, status) for the classes found in one image."""
    names = [name.lower() for name in class_names]
    people = names.count(PERSON)
    has_vehicle = any(name in VEHICLES for name in names)
    if people > max_people or (people > 0 and has_vehicle):
        return people, "needs_review"
    return people, "new"


def iou(a, b) -> float:
    """Intersection over union of two objects with x1, y1, x2, y2."""
    width = min(a.x2, b.x2) - max(a.x1, b.x1)
    height = min(a.y2, b.y2) - max(a.y1, b.y1)
    if width <= 0 or height <= 0:
        return 0.0
    overlap = width * height
    area_a = (a.x2 - a.x1) * (a.y2 - a.y1)
    area_b = (b.x2 - b.x1) * (b.y2 - b.y1)
    return overlap / (area_a + area_b - overlap)


def drop_already_corrected(new_boxes: list, human_boxes: list) -> list:
    """Remove new model boxes that repeat an object a human already corrected.

    Classes are ignored on purpose: the human may have changed the class.
    """
    return [
        box
        for box in new_boxes
        if all(iou(box, human) < SAME_OBJECT_IOU for human in human_boxes)
    ]
