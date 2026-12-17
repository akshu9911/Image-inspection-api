"""Request and response models."""

from datetime import datetime, timezone
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

Status = Literal["new", "needs_review", "reviewed"]
Source = Literal["model", "human"]

# PostgreSQL cannot store NUL characters, so they are rejected as bad input.
NO_NUL = r"^[^\x00]*$"
CameraName = Annotated[str, StringConstraints(max_length=100, pattern=NO_NUL)]
Notes = Annotated[str, StringConstraints(max_length=5000, pattern=NO_NUL)]
ClassName = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        to_lower=True,
        min_length=1,
        max_length=50,
        pattern=NO_NUL,
    ),
]
Confidence = Annotated[float, Field(gt=0, le=1)]
Coordinate = Annotated[float, Field(ge=0, le=100_000)]



def to_utc(value: datetime) -> datetime:
    """Convert to UTC; a value without a timezone is taken as UTC."""
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    try:
        return value.astimezone(timezone.utc)
    except OverflowError:
        raise ValueError("The date is out of range.")


UTCInput = Annotated[datetime, AfterValidator(to_utc)]


# ---------- requests ----------


class InspectionUpdate(BaseModel):
    """Editable fields. Fields that are left out keep their current value."""

    model_config = ConfigDict(extra="forbid")

    camera_name: CameraName | None = None
    notes: Notes | None = None
    status: Status | None = None

    @model_validator(mode="after")
    def check_fields(self):
        if not self.model_fields_set:
            raise ValueError("Send at least one field.")
        if "status" in self.model_fields_set and self.status is None:
            raise ValueError("status cannot be null.")
        return self


class DetectionUpdate(BaseModel):
    """A human correction: the class, the box, or both."""

    model_config = ConfigDict(extra="forbid")

    class_name: ClassName | None = None
    x1: Coordinate | None = None
    y1: Coordinate | None = None
    x2: Coordinate | None = None
    y2: Coordinate | None = None

    @model_validator(mode="after")
    def check_fields(self):
        if not self.model_fields_set:
            raise ValueError("Send at least one field.")
        if any(getattr(self, name) is None for name in self.model_fields_set):
            raise ValueError("Fields cannot be null.")
        return self


class ReanalyzeRequest(BaseModel):
    conf: Confidence


# ---------- responses ----------


class DetectionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    inspection_id: int
    class_name: str
    confidence: float
    x1: float
    y1: float
    x2: float
    y2: float
    source: Source


class InspectionSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    filename: str
    camera_name: str | None
    status: Status
    notes: str | None
    people_count: int
    conf_threshold: float
    model_name: str
    inference_ms: float
    created_at: datetime
    updated_at: datetime


class InspectionOut(InspectionSummary):
    detections: list[DetectionOut]


class InspectionPage(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[InspectionSummary]


class Stats(BaseModel):
    total_inspections: int
    needs_review: int
    detections_per_class: dict[str, int]
    average_confidence: float | None


class Health(BaseModel):
    status: str
    model_name: str
    default_conf: float
    max_people: int
