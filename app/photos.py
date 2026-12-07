"""Open a picture and read its text. The stored copy is a modest JPEG."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime
from io import BytesIO

import pytesseract
from PIL import Image, ImageOps, UnidentifiedImageError
from PIL.Image import DecompressionBombError
from pytesseract import TesseractError, TesseractNotFoundError

from app.extract import PictureError, extract_document

try:
    from pillow_heif import register_heif_opener

    register_heif_opener()
except Exception:
    pass

Image.MAX_IMAGE_PIXELS = 24_000_000
MAX_BYTES = 12_000_000


def read_picture(data: bytes, filename: str = ""):
    if len(data) > MAX_BYTES:
        raise PictureError("That picture is too large.")
    if not data:
        raise PictureError("Pictures received an empty picture.")
    try:
        image = Image.open(BytesIO(data))
        image.load()
    except (UnidentifiedImageError, DecompressionBombError, OSError) as exc:
        raise PictureError("That file isn't a picture this app can open.") from exc
    captured = _exif_time(image)
    image = ImageOps.exif_transpose(image) or image
    width, height = image.size
    jpeg = _jpeg(image)
    text, quality = _recognize(image)
    found = extract_document(text, filename=filename, exif_when=captured)
    return replace(
        found,
        quality=quality,
        width=width,
        height=height,
        image_jpeg=jpeg,
        source_bytes=len(data),
    )


def text_from_ocr_data(data: dict) -> tuple[str, int]:
    """Rebuild lines from one Tesseract word pass, keeping wide gaps."""
    count = len(data.get("text", []))
    rows: list[dict] = []
    confidences: list[float] = []
    for index in range(count):
        word = str(data["text"][index] or "").strip()
        if not word:
            continue
        try:
            confidence = float(data["conf"][index])
        except (TypeError, ValueError):
            confidence = -1
        if confidence < 0:
            continue
        confidences.append(confidence)
        rows.append(
            {
                "text": word,
                "left": int(data["left"][index]),
                "width": int(data["width"][index]),
                "key": (
                    int(data["block_num"][index]),
                    int(data["par_num"][index]),
                    int(data["line_num"][index]),
                ),
            }
        )
    lines: list[list[dict]] = []
    current: list[dict] = []
    current_key = None
    for row in rows:
        if row["key"] != current_key:
            if current:
                lines.append(current)
            current = [row]
            current_key = row["key"]
        else:
            current.append(row)
    if current:
        lines.append(current)
    rendered = []
    for line in lines:
        parts = [line[0]["text"]]
        for previous, word in zip(line, line[1:]):
            gap = word["left"] - (previous["left"] + previous["width"])
            char_width = max(previous["width"] / max(len(previous["text"]), 1), 1)
            parts.append("  " if gap > char_width * 1.4 else " ")
            parts.append(word["text"])
        rendered.append("".join(parts))
    quality = round(sum(confidences) / len(confidences)) if confidences else 0
    return "\n".join(rendered), max(0, min(100, quality))


def _recognize(image: Image.Image) -> tuple[str, int]:
    rgb = image.convert("RGB")
    longest = max(rgb.size)
    if longest > 2400:
        rgb.thumbnail((2400, 2400), Image.Resampling.LANCZOS)
    elif 0 < longest < 1400:
        rgb = rgb.resize((rgb.width * 2, rgb.height * 2), Image.Resampling.LANCZOS)
    gray = ImageOps.autocontrast(ImageOps.grayscale(rgb))
    try:
        data = pytesseract.image_to_data(gray, config="--psm 6", output_type=pytesseract.Output.DICT)
    except TesseractNotFoundError as exc:
        raise PictureError("This machine can't read pictures yet.") from exc
    except TesseractError as exc:
        raise PictureError("That picture couldn't be read.") from exc
    return text_from_ocr_data(data)


def _jpeg(image: Image.Image) -> bytes:
    rgb = image.convert("RGB")
    if max(rgb.size) > 2000:
        rgb.thumbnail((2000, 2000), Image.Resampling.LANCZOS)
    buffer = BytesIO()
    rgb.save(buffer, format="JPEG", quality=85, optimize=True)
    return buffer.getvalue()


def _exif_time(image: Image.Image) -> datetime | None:
    try:
        raw = image.getexif().get(36867) or image.getexif().get(306)
    except Exception:
        return None
    if not isinstance(raw, str):
        return None
    try:
        return datetime.strptime(raw.strip(), "%Y:%m:%d %H:%M:%S")
    except ValueError:
        return None
