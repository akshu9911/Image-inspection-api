"""Test setup: a temporary database and a fake detector, so tests are fast.

Set TEST_DATABASE_URL to run the same tests against PostgreSQL. Use an empty
database for that: its tables are dropped after every test.
"""

import io
import os
import tempfile
from pathlib import Path

# Settings are read on import, so these must be set before importing the app.
TEMP = Path(tempfile.mkdtemp(prefix="inspection-tests-"))
os.environ["DATABASE_URL"] = (
    os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{TEMP}/test.db"
)
os.environ["UPLOAD_DIR"] = str(TEMP / "uploads")
os.environ["MAX_PEOPLE"] = "5"
os.environ["DEFAULT_CONF"] = "0.25"

import pytest
from fastapi.testclient import TestClient
from PIL import Image

import app.main
from app.config import settings
from app.db.models import Base
from app.db.session import engine
from app.ml.detector import Box


class FakeDetector:
    """Returns the boxes a test puts in `boxes`, filtered by confidence."""

    name = "fake"

    def __init__(self, *_):
        self.boxes = [
            Box("person", 0.9, 10, 10, 50, 90),
            Box("person", 0.4, 100, 10, 140, 90),
        ]

    def detect(self, image, conf):
        return [box for box in self.boxes if box.confidence >= conf], 12.5


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(app.main, "Detector", FakeDetector)
    with TestClient(app.main.app) as test_client:
        yield test_client
    Base.metadata.drop_all(engine)


@pytest.fixture
def detector(client):
    return app.main.app.state.detector


@pytest.fixture
def uploads():
    """List the image files currently on disk."""
    return lambda: list(settings.upload_dir.glob("*"))


def picture(format="JPEG", size=(200, 100)) -> bytes:
    output = io.BytesIO()
    Image.new("RGB", size, "gray").save(output, format=format)
    return output.getvalue()


@pytest.fixture
def upload(client):
    """Post an image and return the response."""

    def send(data=None, name="floor.jpg", **form):
        data = picture() if data is None else data
        return client.post("/inspections", files={"file": (name, data)}, data=form)

    return send
