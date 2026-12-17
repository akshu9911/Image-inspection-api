"""Endpoints under /detections: human corrections."""

from fastapi import APIRouter, HTTPException

from app.db import crud
from app.routes.common import DB, FoundDetection, apply_rule
from app.schemas.inspection import DetectionOut, DetectionUpdate

router = APIRouter(prefix="/detections", tags=["detections"])


@router.patch("/{detection_id}", response_model=DetectionOut)
def correct_detection(db: DB, detection: FoundDetection, changes: DetectionUpdate):
    """Correct the class or box. The detection becomes source = human."""
    for field, value in changes.model_dump(exclude_unset=True).items():
        setattr(detection, field, value)
    if detection.x2 <= detection.x1 or detection.y2 <= detection.y1:
        raise HTTPException(422, "The box needs x2 > x1 and y2 > y1.")
    detection.source = "human"
    apply_rule(detection.inspection, keep_reviewed=True)
    crud.save(db, detection.inspection)
    return detection


@router.delete("/{detection_id}", status_code=204)
def delete_detection(db: DB, detection: FoundDetection) -> None:
    """Remove a false positive and recount the people."""
    inspection = detection.inspection
    inspection.detections.remove(detection)
    apply_rule(inspection, keep_reviewed=True)
    crud.save(db, inspection)
