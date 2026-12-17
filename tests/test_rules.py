import pytest

from app.ml.detector import Box
from app.ml.rules import assess, iou


@pytest.mark.parametrize(
    "names, expected",
    [
        ([], (0, "new")),
        (["person"] * 5, (5, "new")),  # the limit itself is allowed
        (["person"] * 6, (6, "needs_review")),
        (["Person", "TRUCK"], (1, "needs_review")),
        (["person", "motorcycle"], (1, "needs_review")),
        (["person", "bicycle"], (1, "new")),  # not a vehicle in the spec
        (["car", "bus"], (0, "new")),
    ],
)
def test_assess(names, expected):
    assert assess(names, max_people=5) == expected


def test_iou():
    a = Box("person", 1, 0, 0, 10, 10)
    assert iou(a, a) == 1
    assert iou(a, Box("person", 1, 5, 0, 15, 10)) == pytest.approx(1 / 3)
    assert iou(a, Box("person", 1, 20, 20, 30, 30)) == 0
