from pathlib import Path

from app.images import decode
from app.ml.detector import Detector


def test_health(client):
    assert client.get("/health").json() == {
        "status": "ok",
        "model_name": "fake",
        "default_conf": 0.25,
        "max_people": 5,
    }


def test_stats_on_an_empty_database(client):
    response = client.get("/stats")
    assert response.status_code == 200
    assert response.json() == {
        "total_inspections": 0,
        "needs_review": 0,
        "detections_per_class": {},
        "average_confidence": None,
    }


def test_stats_json_and_csv(client, upload):
    upload()
    body = client.get("/stats").json()
    assert body["total_inspections"] == 1
    assert body["detections_per_class"] == {"person": 2}
    assert body["average_confidence"] == 0.65

    response = client.get("/stats", params={"format": "csv"})
    assert response.headers["content-type"].startswith("text/csv")
    assert response.text.splitlines() == [
        "metric,value",
        "total_inspections,1",
        "needs_review,0",
        "average_confidence,0.65",
        "detections: person,2",
    ]


def test_real_model_finds_people():
    """The only test that runs YOLO. It downloads the weights if missing."""
    sample = Path(__file__).parent.parent / "data/samples/09_site_two_workers.jpg"
    boxes, inference_ms = Detector("yolo11n.pt", iou=0.45).detect(
        decode(sample.read_bytes()), conf=0.5
    )
    assert [box.class_name for box in boxes].count("person") >= 2
    assert inference_ms > 0


def test_web_page_is_served(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "Choose a photo" in response.text
