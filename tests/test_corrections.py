import pytest

from app.ml.detector import Box


def test_correcting_a_detection(client, upload):
    created = upload().json()
    detection = created["detections"][0]
    response = client.patch(
        f"/detections/{detection['id']}", json={"class_name": " Truck "}
    )
    assert response.status_code == 200
    assert response.json()["class_name"] == "truck"
    assert response.json()["source"] == "human"

    after = client.get(f"/inspections/{created['id']}").json()
    assert after["people_count"] == 1
    assert after["status"] == "needs_review"  # now a person and a truck
    assert after["updated_at"] > created["updated_at"]


@pytest.mark.parametrize(
    "changes",
    [{}, {"class_name": ""}, {"class_name": None}, {"x1": 60}, {"source": "model"}],
)
def test_bad_correction_changes_nothing(client, upload, changes):
    created = upload().json()
    key = created["detections"][0]["id"]
    assert client.patch(f"/detections/{key}", json=changes).status_code == 422
    assert client.get(f"/inspections/{created['id']}").json() == created


def test_deleting_a_detection_recounts_people(client, upload):
    created = upload().json()
    key = created["detections"][0]["id"]
    assert client.delete(f"/detections/{key}").status_code == 204
    after = client.get(f"/inspections/{created['id']}").json()
    assert after["people_count"] == 1
    assert len(after["detections"]) == 1
    assert after["updated_at"] > created["updated_at"]


def test_correction_keeps_reviewed_status(client, upload):
    created = upload().json()
    url = f"/inspections/{created['id']}"
    client.put(url, json={"status": "reviewed"})
    key = created["detections"][0]["id"]
    client.patch(f"/detections/{key}", json={"class_name": "truck"})
    assert client.get(url).json()["status"] == "reviewed"


def test_reanalyze_keeps_human_boxes_without_duplicates(client, upload, detector):
    created = upload().json()
    url = f"/inspections/{created['id']}"
    corrected, other = created["detections"]
    client.patch(f"/detections/{corrected['id']}", json={"class_name": "forklift"})
    client.put(url, json={"status": "reviewed"})

    detector.boxes.append(Box("car", 0.35, 150, 10, 190, 90))
    response = client.post(f"{url}/reanalyze", json={"conf": 0.3})
    body = response.json()
    assert response.status_code == 200
    assert body["conf_threshold"] == 0.3

    found = {(item["class_name"], item["source"]) for item in body["detections"]}
    assert found == {("forklift", "human"), ("person", "model"), ("car", "model")}
    assert len(body["detections"]) == 3  # no second box on the forklift
    ids = [item["id"] for item in body["detections"]]
    assert corrected["id"] in ids and other["id"] not in ids
    assert body["people_count"] == 1
    assert body["status"] == "needs_review"  # reviewed no longer applies
