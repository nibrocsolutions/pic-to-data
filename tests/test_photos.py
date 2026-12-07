from io import BytesIO

import pytest
from PIL import Image, ImageDraw, ImageFont

from app.extract import PictureError
from app.photos import read_picture, text_from_ocr_data


def _png() -> bytes:
    image = Image.new("RGB", (8, 8), "white")
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def test_wide_gaps_stay_wide_and_lines_break():
    data = {
        "text": ["Hello", "world", "Next"],
        "conf": ["90", "80", "70"],
        "left": [10, 200, 10],
        "width": [40, 50, 40],
        "block_num": [1, 1, 1],
        "par_num": [1, 1, 1],
        "line_num": [1, 1, 2],
    }
    text, quality = text_from_ocr_data(data)
    assert text == "Hello  world\nNext"
    assert quality == 80


def test_empty_garbage_and_oversize_pictures(monkeypatch):
    with pytest.raises(PictureError, match="empty"):
        read_picture(b"")
    with pytest.raises(PictureError, match="isn't a picture"):
        read_picture(b"this is not a picture")
    monkeypatch.setattr("app.photos.MAX_BYTES", 8)
    with pytest.raises(PictureError, match="too large"):
        read_picture(b"123456789")


def test_read_picture_stores_a_jpeg_and_the_ocr_text(monkeypatch):
    monkeypatch.setattr("app.photos._recognize", lambda image: ("Cafe\nTotal $6.77\n", 88))
    result = read_picture(_png(), "IMG_1000.png")
    assert result.quality == 88
    assert result.image_jpeg[:2] == b"\xff\xd8"
    assert result.width == 8
    assert any(fact.kind == "money" and fact.value_number == 6.77 for fact in result.facts)


def _poster(lines: list[str]) -> bytes:
    font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 64)
    image = Image.new("RGB", (1600, 80 + 90 * len(lines)), "white")
    draw = ImageDraw.Draw(image)
    for index, line in enumerate(lines):
        draw.text((50, 40 + index * 90), line, fill="black", font=font)
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def test_tesseract_reads_a_total_off_a_picture():
    pytest.importorskip("pytesseract")
    import shutil

    if shutil.which("tesseract") is None:
        pytest.skip("tesseract is not installed")
    result = read_picture(_poster(["BLUE BOTTLE", "Total $12.50"]))
    assert result.kind == "receipt"
    assert any(fact.kind == "money" and fact.value_number == 12.50 for fact in result.facts)
