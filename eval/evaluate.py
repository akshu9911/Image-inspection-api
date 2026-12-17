"""Compare the model's people counts with data/ground_truth.csv.

Run from the project root:  python -m eval.evaluate
"""

import csv
from pathlib import Path
from types import SimpleNamespace

from app import images
from app.config import settings
from app.ml.detector import Detector
from app.ml.rules import PERSON

ROOT = Path(__file__).resolve().parent.parent
SAMPLES = ROOT / "data" / "samples"
OUTPUTS = ROOT / "eval" / "outputs"
THRESHOLDS = (0.25, 0.50, 0.70)
# Picked by hand from per_image.csv to show three different causes.
FAILURE_CASES = (
    "03_warehouse_pallet_floor.jpg",  # people too small
    "16_site_rebar_team.jpg",  # hidden and crouching people
    "07_warehouse_two_forklifts.jpg",  # one person counted twice
)


def load_ground_truth() -> dict[str, int]:
    with open(ROOT / "data" / "ground_truth.csv", newline="") as file:
        return {row["filename"]: int(row["people_count"]) for row in csv.DictReader(file)}


def summarise(truth: list[int], predicted: list[int]) -> dict:
    """Counting metrics for one confidence threshold."""
    errors = [p - t for t, p in zip(truth, predicted)]
    return {
        "mae": sum(abs(e) for e in errors) / len(errors),
        "exact": sum(e == 0 for e in errors) / len(errors),
        # Net difference per image. A miss and a false alarm in the same image
        # cancel out, so these are lower bounds, not true error counts.
        "missed": sum(-e for e in errors if e < 0),
        "extra": sum(e for e in errors if e > 0),
        "predicted": sum(predicted),
    }


def main() -> None:
    OUTPUTS.mkdir(exist_ok=True)
    truth = load_ground_truth()
    detector = Detector(settings.model_name, settings.nms_iou)

    counts = {conf: {} for conf in THRESHOLDS}
    people = {}  # person boxes at the lowest threshold, for the failure images
    times = []
    for name in truth:
        image = images.decode((SAMPLES / name).read_bytes())
        for conf in THRESHOLDS:
            boxes, inference_ms = detector.detect(image, conf)
            times.append(inference_ms)
            found = [box for box in boxes if box.class_name == PERSON]
            counts[conf][name] = len(found)
            if conf == THRESHOLDS[0]:
                people[name] = found

    lines = [
        f"Model {detector.name}, NMS IoU {settings.nms_iou}, {len(truth)} images, "
        f"{sum(truth.values())} people in the ground truth.",
        "",
        "| conf | MAE | Exact match | People predicted | Missed (net) | Extra (net) |",
        "|---|---|---|---|---|---|",
    ]
    for conf in THRESHOLDS:
        m = summarise(list(truth.values()), [counts[conf][name] for name in truth])
        lines.append(
            f"| {conf:.2f} | {m['mae']:.2f} | {m['exact']:.1%} | {m['predicted']} "
            f"| {m['missed']} | {m['extra']} |"
        )
    lines += ["", f"Average inference time: {sum(times) / len(times):.0f} ms per image."]
    report = "\n".join(lines)
    print(report)
    (OUTPUTS / "results.md").write_text(report + "\n")

    with open(OUTPUTS / "per_image.csv", "w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["filename", "truth", *(f"conf_{c:.2f}" for c in THRESHOLDS)])
        for name, count in truth.items():
            writer.writerow([name, count, *(counts[c][name] for c in THRESHOLDS)])

    for name in FAILURE_CASES:
        image = images.decode((SAMPLES / name).read_bytes())
        boxes = [SimpleNamespace(**vars(box), source="model") for box in people[name]]
        (OUTPUTS / f"failure_{name}").write_bytes(images.draw_boxes(image, boxes))


if __name__ == "__main__":
    main()
