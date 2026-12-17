import io

import pytest
from PIL import Image

from app.ml.detector import Box
from tests.conftest import picture


def test_create_saves_inspection_detections_and_file(upload, uploads):
    before = len(uploads())
    response = upload(camera_name="Gate 1")
    body = response.json()
    assert response.status_code == 201
    assert body["filename"] == "floor.jpg"
    assert body["camera_name"] == "Gate 1"
    assert body["people_count"] == 2
    assert body["status"] == "new"
    assert body["conf_threshold"] == 0.25
    assert body["inference_ms"] == 12.5
    assert body["created_at"] == body["updated_at"]
    assert [item["source"] for item in body["detections"]] == ["model", "model"]
    assert len(uploads()) == before + 1


def test_create_uses_the_given_conf(upload):
    body = upload(conf=0.5).json()
    assert body["conf_threshold"] == 0.5
    assert body["people_count"] == 1


def test_create_accepts_png(upload):
    assert upload(picture("PNG"), "floor.png").status_code == 201


def test_person_and_vehicle_needs_review(upload, detector):
    detector.boxes.append(Box("truck", 0.8, 60, 10, 90, 90))
    assert upload().json()["status"] == "needs_review"


@pytest.mark.parametrize(
    "data, expected",
    [
        (b"plain text", 415),
        (picture("GIF"), 415),
        (b"", 422),
        (picture()[:200], 422),  # truncated JPEG
        (b"\x89PNG\r\n\x1a\n" + b"junk" * 50, 422),
        (b"\xff\xd8\xff" + b"0" * 5 * 1024 * 1024, 422),  # over 5 MB
    ],
)
def test_bad_files_are_rejected_and_not_stored(client, upload, uploads, data, expected):
    before = len(uploads())
    assert upload(data).status_code == expected
    assert len(uploads()) == before
    assert client.get("/inspections").json()["total"] == 0


def test_file_is_removed_when_the_model_fails(upload, uploads, detector, monkeypatch):
    def fail(*_):
        raise RuntimeError("model failed")

    monkeypatch.setattr(detector, "detect", fail)
    before = len(uploads())
    with pytest.raises(RuntimeError):
        upload()
    assert len(uploads()) == before


@pytest.mark.parametrize("conf", ["0", "-1", "1.5", "nan", "abc"])
def test_bad_conf_is_rejected(client, upload, conf):
    assert upload(conf=conf).status_code == 422
    key = upload().json()["id"]
    response = client.post(f"/inspections/{key}/reanalyze", json={"conf": conf})
    assert response.status_code == 422


def test_nan_in_json_is_rejected(client, upload):
    key = upload().json()["id"]
    response = client.post(
        f"/inspections/{key}/reanalyze",
        content='{"conf": NaN}',
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 422


def test_read_one(client, upload):
    created = upload().json()
    assert client.get(f"/inspections/{created['id']}").json() == created


def test_list_pagination_and_filters(client, upload, detector):
    first = upload().json()
    detector.boxes = [Box("car", 0.9, 0, 0, 20, 20), Box("car", 0.8, 30, 0, 50, 20)]
    second = upload().json()

    def ids(**params):
        body = client.get("/inspections", params=params).json()
        assert body["total"] >= len(body["items"])
        return [item["id"] for item in body["items"]]

    assert ids() == [second["id"], first["id"]]
    assert ids(limit=1, offset=1) == [first["id"]]
    assert ids(class_name="Car") == [second["id"]]  # two cars, listed once
    assert ids(min_people=1) == [first["id"]]
    assert ids(status="needs_review") == []
    assert ids(created_after=first["created_at"]) == [second["id"]]
    assert ids(status="new", class_name="person") == [first["id"]]


@pytest.mark.parametrize(
    "params",
    [
        {"limit": 0},
        {"limit": 101},
        {"offset": -1},
        {"status": "bad"},
        {"created_after": "yesterday"},
        {"created_after": "9999-12-31T23:59:59-10:00"},  # overflows in UTC
    ],
)
def test_bad_list_parameters(client, params):
    assert client.get("/inspections", params=params).status_code == 422


def test_image_original_and_annotated(client, upload):
    data = picture("PNG")
    key = upload(data, "floor.png").json()["id"]

    original = client.get(f"/inspections/{key}/image")
    assert original.content == data
    assert original.headers["content-type"] == "image/png"
    assert original.headers["cache-control"] == "no-cache"  # ids can be reused

    annotated = client.get(f"/inspections/{key}/image", params={"annotated": True})
    assert annotated.headers["content-type"] == "image/jpeg"
    assert annotated.headers["cache-control"] == "no-cache"
    assert Image.open(io.BytesIO(annotated.content)).size == (200, 100)
    assert annotated.content != data


def test_update(client, upload):
    created = upload(camera_name="Gate 1").json()
    url = f"/inspections/{created['id']}"
    body = client.put(url, json={"notes": "checked", "status": "reviewed"}).json()
    assert (body["notes"], body["status"]) == ("checked", "reviewed")
    assert body["camera_name"] == "Gate 1"
    assert body["updated_at"] > created["updated_at"]


@pytest.mark.parametrize(
    "changes", [{}, {"status": "done"}, {"status": None}, {"people_count": 9}]
)
def test_bad_update(client, upload, changes):
    key = upload().json()["id"]
    assert client.put(f"/inspections/{key}", json=changes).status_code == 422


def test_delete_removes_record_detections_and_file(client, upload, uploads):
    before = len(uploads())
    created = upload().json()
    response = client.delete(f"/inspections/{created['id']}")
    assert response.status_code == 204
    assert response.content == b""
    assert client.get(f"/inspections/{created['id']}").status_code == 404
    detection = created["detections"][0]["id"]
    assert client.delete(f"/detections/{detection}").status_code == 404
    assert len(uploads()) == before


@pytest.mark.parametrize("key", [0, 999, 10**30])
@pytest.mark.parametrize(
    "method, path, body",
    [
        ("GET", "/inspections/{}", None),
        ("GET", "/inspections/{}/image", None),
        ("PUT", "/inspections/{}", {"notes": "x"}),
        ("POST", "/inspections/{}/reanalyze", {"conf": 0.5}),
        ("DELETE", "/inspections/{}", None),
        ("PATCH", "/detections/{}", {"class_name": "car"}),
        ("DELETE", "/detections/{}", None),
    ],
)
def test_unknown_ids_return_404(client, method, path, body, key):
    assert client.request(method, path.format(key), json=body).status_code == 404
