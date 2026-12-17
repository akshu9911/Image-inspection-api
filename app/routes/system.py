"""Summary and health endpoints."""

import csv
import io
from typing import Literal

from fastapi import APIRouter, HTTPException, Response
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.config import settings
from app.db import crud
from app.routes.common import DB, Model
from app.schemas.inspection import Health, Stats

router = APIRouter(tags=["system"])


@router.get(
    "/stats",
    response_model=Stats,
    responses={200: {"content": {"text/csv": {}}}},
)
def read_stats(db: DB, format: Literal["json", "csv"] = "json"):
    """Return the summary as JSON, or as a CSV download with format=csv."""
    stats = crud.get_stats(db)
    if format == "json":
        return stats

    per_class = stats.pop("detections_per_class")
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["metric", "value"])
    writer.writerows(stats.items())
    writer.writerows((f"detections: {name}", n) for name, n in per_class.items())
    return Response(
        output.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="stats.csv"'},
    )


@router.get("/health", response_model=Health)
def read_health(db: DB, detector: Model):
    """Report the loaded model and active settings, or 503 without a database."""
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError:
        raise HTTPException(503, "The database is unreachable.")
    return {
        "status": "ok",
        "model_name": detector.name,
        "default_conf": settings.default_conf,
        "max_people": settings.max_people,
    }
