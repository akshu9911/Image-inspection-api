"""All database queries. Nothing here knows about HTTP or YOLO."""

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import Detection, Inspection, utc_now

MAX_ID = 2**31 - 1  # largest PostgreSQL INTEGER; larger ids cannot exist


def save(db: Session, inspection: Inspection) -> Inspection:
    """Insert or update an inspection together with its detections.

    updated_at is set here because a change to a detection alone would not
    trigger an automatic timestamp on the inspection row.
    """
    inspection.updated_at = utc_now()
    if inspection.created_at is None:
        inspection.created_at = inspection.updated_at
    db.add(inspection)
    db.commit()
    db.refresh(inspection)
    return inspection


def get_inspection(db: Session, inspection_id: int) -> Inspection | None:
    if not 0 < inspection_id <= MAX_ID:
        return None
    return db.get(Inspection, inspection_id)


def get_detection(db: Session, detection_id: int) -> Detection | None:
    if not 0 < detection_id <= MAX_ID:
        return None
    return db.get(Detection, detection_id)


def list_inspections(
    db: Session,
    *,
    limit: int,
    offset: int,
    status: str | None = None,
    class_name: str | None = None,
    min_people: int | None = None,
    created_after: datetime | None = None,
) -> tuple[int, list[Inspection]]:
    """Return the number of matches and one page of them, newest first."""
    query = select(Inspection)
    if status is not None:
        query = query.where(Inspection.status == status)
    if class_name is not None:
        # EXISTS, not JOIN: an image with 3 cars must appear only once.
        query = query.where(
            Inspection.detections.any(Detection.class_name == class_name)
        )
    if min_people is not None:
        query = query.where(Inspection.people_count >= min_people)
    if created_after is not None:
        query = query.where(Inspection.created_at > created_after)

    total = db.scalar(select(func.count()).select_from(query.subquery()))
    page = query.order_by(Inspection.id.desc()).limit(limit).offset(offset)
    return total, list(db.scalars(page))


def delete_inspection(db: Session, inspection: Inspection) -> None:
    db.delete(inspection)
    db.commit()


def get_stats(db: Session) -> dict:
    total = db.scalar(select(func.count(Inspection.id)))
    needs_review = db.scalar(
        select(func.count(Inspection.id)).where(Inspection.status == "needs_review")
    )
    per_class = db.execute(
        select(Detection.class_name, func.count())
        .group_by(Detection.class_name)
        .order_by(func.count().desc(), Detection.class_name)
    )
    # AVG over zero rows is NULL, so an empty database gives None, not an error.
    # Human-corrected rows are left out: their score belongs to the old label.
    average = db.scalar(
        select(func.avg(Detection.confidence)).where(Detection.source == "model")
    )
    return {
        "total_inspections": total,
        "needs_review": needs_review,
        "detections_per_class": {name: count for name, count in per_class},
        "average_confidence": None if average is None else round(average, 4),
    }
