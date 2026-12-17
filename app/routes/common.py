"""Helpers shared by the endpoint handlers."""

from typing import Annotated

from fastapi import Depends, HTTPException, Request
from PIL import Image
from sqlalchemy.orm import Session

from app import images
from app.config import settings
from app.db import crud
from app.db.models import Detection, Inspection
from app.db.session import get_db
from app.ml import rules
from app.ml.detector import Detector


def get_detector(request: Request) -> Detector:
    return request.app.state.detector  # loaded once, in app/main.py


DB = Annotated[Session, Depends(get_db)]
Model = Annotated[Detector, Depends(get_detector)]


def inspection_or_404(db: DB, inspection_id: int) -> Inspection:
    inspection = crud.get_inspection(db, inspection_id)
    if inspection is None:
        raise HTTPException(404, f"Inspection {inspection_id} not found.")
    return inspection


def detection_or_404(db: DB, detection_id: int) -> Detection:
    detection = crud.get_detection(db, detection_id)
    if detection is None:
        raise HTTPException(404, f"Detection {detection_id} not found.")
    return detection


def load_image(inspection: Inspection) -> Image.Image:
    path = settings.upload_dir / inspection.stored_name
    if not path.is_file():
        raise HTTPException(404, "The image file is missing from disk.")
    return images.decode(path.read_bytes())


def apply_rule(inspection: Inspection, keep_reviewed: bool) -> None:
    """Recount people and set the status from the current detections."""
    count, status = rules.assess(
        (item.class_name for item in inspection.detections), settings.max_people
    )
    inspection.people_count = count
    if not (keep_reviewed and inspection.status == "reviewed"):
        inspection.status = status


FoundInspection = Annotated[Inspection, Depends(inspection_or_404)]
FoundDetection = Annotated[Detection, Depends(detection_or_404)]
