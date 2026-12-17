"""Endpoints under /inspections."""

from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, Query, Response, UploadFile
from fastapi.responses import FileResponse

from app import images
from app.config import settings
from app.db import crud
from app.db.models import Detection, Inspection
from app.ml import rules
from app.routes.common import DB, FoundInspection, Model, apply_rule, load_image
from app.schemas.inspection import (
    CameraName,
    ClassName,
    Confidence,
    InspectionOut,
    InspectionPage,
    InspectionUpdate,
    Notes,
    ReanalyzeRequest,
    Status,
    UTCInput,
)

router = APIRouter(prefix="/inspections", tags=["inspections"])

# Handlers are plain "def": FastAPI runs them in threads, so a slow YOLO call
# does not block other requests.


@router.post("", status_code=201, response_model=InspectionOut)
def create_inspection(
    db: DB,
    detector: Model,
    file: Annotated[UploadFile, File(description="JPEG or PNG, up to 5 MB")],
    conf: Annotated[Confidence | None, Form()] = None,
    camera_name: Annotated[CameraName | None, Form()] = None,
    notes: Annotated[Notes | None, Form()] = None,
):
    """Upload an image, run YOLO and store the result."""
    data = file.file.read(images.MAX_BYTES + 1)
    try:
        image, extension = images.validate(data)
    except images.UnsupportedType as error:
        raise HTTPException(415, str(error))
    except images.InvalidImage as error:
        raise HTTPException(422, str(error))

    conf = settings.default_conf if conf is None else conf
    stored_name = images.store(data, extension, settings.upload_dir)
    try:
        boxes, inference_ms = detector.detect(image, conf)
        inspection = Inspection(
            filename=Path(file.filename or "upload").name.replace("\x00", "")[:255],
            stored_name=stored_name,
            camera_name=camera_name,
            notes=notes,
            conf_threshold=conf,
            model_name=detector.name,
            inference_ms=inference_ms,
            detections=[Detection(**vars(box), source="model") for box in boxes],
        )
        apply_rule(inspection, keep_reviewed=False)
        return crud.save(db, inspection)
    except Exception:
        # Do not leave an image on disk that no record points to.
        (settings.upload_dir / stored_name).unlink(missing_ok=True)
        raise


@router.get("", response_model=InspectionPage)
def list_inspections(
    db: DB,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0, le=crud.MAX_ID)] = 0,
    status: Status | None = None,
    class_name: Annotated[ClassName | None, Query()] = None,
    min_people: Annotated[int | None, Query(ge=0, le=crud.MAX_ID)] = None,
    created_after: Annotated[
        UTCInput | None, Query(description="ISO 8601; UTC if no timezone is given")
    ] = None,
):
    """List inspections, newest first. Filters are combined with AND."""
    total, items = crud.list_inspections(
        db,
        limit=limit,
        offset=offset,
        status=status,
        class_name=class_name,
        min_people=min_people,
        created_after=created_after,
    )
    return {"total": total, "limit": limit, "offset": offset, "items": items}


@router.get("/{inspection_id}", response_model=InspectionOut)
def read_inspection(inspection: FoundInspection):
    """Return one inspection with all its detections."""
    return inspection


@router.get(
    "/{inspection_id}/image",
    response_class=Response,
    responses={200: {"content": {"image/jpeg": {}, "image/png": {}}}},
)
def read_image(inspection: FoundInspection, annotated: bool = False):
    """Return the original image, or a JPEG with boxes when annotated=true."""
    image = load_image(inspection)
    # SQLite can reuse the id of a deleted record, and corrections change the
    # boxes, so browsers must not show a stored copy without asking again.
    headers = {"Cache-Control": "no-cache"}
    if annotated:
        drawn = images.draw_boxes(image, inspection.detections)
        return Response(drawn, media_type="image/jpeg", headers=headers)
    return FileResponse(settings.upload_dir / inspection.stored_name, headers=headers)


@router.put("/{inspection_id}", response_model=InspectionOut)
def update_inspection(db: DB, inspection: FoundInspection, changes: InspectionUpdate):
    """Update camera_name, notes or status."""
    for field, value in changes.model_dump(exclude_unset=True).items():
        setattr(inspection, field, value)
    return crud.save(db, inspection)


@router.post("/{inspection_id}/reanalyze", response_model=InspectionOut)
def reanalyze_inspection(
    db: DB, detector: Model, inspection: FoundInspection, body: ReanalyzeRequest
):
    """Run the model again. Human-corrected detections are kept."""
    boxes, inference_ms = detector.detect(load_image(inspection), body.conf)

    human = [item for item in inspection.detections if item.source == "human"]
    new_boxes = rules.drop_already_corrected(boxes, human)
    inspection.detections = human + [
        Detection(**vars(box), source="model") for box in new_boxes
    ]
    inspection.conf_threshold = body.conf
    inspection.model_name = detector.name
    inspection.inference_ms = inference_ms
    # The results changed, so an earlier "reviewed" no longer applies.
    apply_rule(inspection, keep_reviewed=False)
    return crud.save(db, inspection)


@router.delete("/{inspection_id}", status_code=204)
def delete_inspection(db: DB, inspection: FoundInspection) -> None:
    """Delete the record, its detections and the image file."""
    path = settings.upload_dir / inspection.stored_name
    crud.delete_inspection(db, inspection)
    path.unlink(missing_ok=True)
