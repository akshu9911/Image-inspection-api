"""Application start: create tables, load the model once, register routes."""

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.config import settings
from app.db.models import Base
from app.db.session import engine
from app.ml.detector import Detector
from app.routes import detections, inspections, page, system


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(engine)
    app.state.detector = Detector(settings.model_name, settings.nms_iou)
    yield
    engine.dispose()


app = FastAPI(
    title="Image Inspection API",
    description="Detects people and vehicles in floor images and stores the results.",
    version="1.0.0",
    lifespan=lifespan,
)


@app.exception_handler(RequestValidationError)
def invalid_request(_request: Request, error: RequestValidationError):
    """Return 422 without echoing the input.

    The default response repeats the input, which fails for values such as NaN
    that JSON cannot represent.
    """
    details = [{key: e[key] for key in ("type", "loc", "msg")} for e in error.errors()]
    return JSONResponse({"detail": details}, status_code=422)


app.include_router(inspections.router)
app.include_router(detections.router)
app.include_router(system.router)
app.include_router(page.router)
