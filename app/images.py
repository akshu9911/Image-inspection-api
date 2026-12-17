"""Image validation, storage on disk and drawing. No HTTP, database or YOLO."""

import io
import uuid
from pathlib import Path

from PIL import Image, ImageDraw, ImageOps

MAX_BYTES = 5 * 1024 * 1024
MAX_PIXELS = 50_000_000  # a tiny file can decode to a huge image

SIGNATURES = {b"\xff\xd8\xff": ".jpg", b"\x89PNG\r\n\x1a\n": ".png"}


class UnsupportedType(Exception):
    """The file is not a JPEG or PNG."""


class InvalidImage(Exception):
    """The file is too large, empty or corrupt."""


def validate(data: bytes) -> tuple[Image.Image, str]:
    """Return the decoded image and its extension, or raise.

    The type comes from the file's first bytes, because the filename and
    Content-Type header are chosen by the client and can be wrong.
    """
    if not data:
        raise InvalidImage("The file is empty.")
    if len(data) > MAX_BYTES:
        raise InvalidImage("The file is larger than 5 MB.")
    for signature, extension in SIGNATURES.items():
        if data.startswith(signature):
            return decode(data), extension
    raise UnsupportedType("Only JPEG and PNG images are accepted.")


def decode(data: bytes) -> Image.Image:
    try:
        image = Image.open(io.BytesIO(data), formats=["JPEG", "PNG"])
        if image.width * image.height > MAX_PIXELS:
            raise InvalidImage("The image has too many pixels.")
        # Phones store rotation as metadata; apply it so boxes match the view.
        return ImageOps.exif_transpose(image).convert("RGB")
    except InvalidImage:
        raise
    except Exception as error:  # Pillow raises many types for damaged files
        raise InvalidImage("The image is corrupt and cannot be read.") from error


def store(data: bytes, extension: str, folder: Path) -> str:
    """Save under a random name, so clients cannot choose a path on disk."""
    folder.mkdir(parents=True, exist_ok=True)
    name = f"{uuid.uuid4().hex}{extension}"
    (folder / name).write_bytes(data)
    return name


def draw_boxes(image: Image.Image, detections) -> bytes:
    """Return a JPEG with boxes: green from the model, orange from a human."""
    draw = ImageDraw.Draw(image)
    line = max(2, image.width // 400)
    size = max(12, image.width // 60)
    for item in detections:
        colour = "orange" if item.source == "human" else "lime"
        draw.rectangle((item.x1, item.y1, item.x2, item.y2), outline=colour, width=line)
        label = f"{item.class_name} {item.confidence:.2f}"
        position = (item.x1, max(0, item.y1 - size - 2))
        draw.rectangle(draw.textbbox(position, label, font_size=size), fill=colour)
        draw.text(position, label, fill="black", font_size=size)
    output = io.BytesIO()
    image.save(output, format="JPEG", quality=90)
    return output.getvalue()
