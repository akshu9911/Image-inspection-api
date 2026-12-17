"""The web page for people who do not want to use the API directly."""

from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import FileResponse

INDEX = Path(__file__).parent.parent / "static" / "index.html"

router = APIRouter()


@router.get("/", include_in_schema=False)
def read_page():
    return FileResponse(INDEX)
