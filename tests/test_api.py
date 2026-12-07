from dataclasses import replace
from datetime import date
from io import BytesIO

from PIL import Image

from app.extract import extract_document

TODAY = date(2026, 12, 7)
RECEIPT = """
BLUE BOTTLE COFFEE
12/07/2026 8:14 AM
Latte 5.50
Subtotal 6.25
Total $6.77
"""
SECOND = "CORNER CAFE\nTotal $10.00\n"


def _png() -> bytes:
    image = Image.new("RGB", (12, 12), "white")
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def _jpeg() -> bytes:
    image = Image.new("RGB", (12, 12), "white")
    buffer = BytesIO()
    image.save(buffer, format="JPEG")
    return buffer.getvalue()


def _install(monkeypatch, texts):
    cursor = {"n": 0}

    def fake(data, filename=""):
        text = texts[min(cursor["n"], len(texts) - 1)]
        cursor["n"] += 1
        found = extract_document(text, filename=filename, today=TODAY)
        return replace(found, image_jpeg=_jpeg(), width=12, height=12, quality=91, source_bytes=len(data))

    monkeypatch.setattr("app.service.read_picture", fake)


def test_health_and_home(client):
    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["app"] == "Pictures"
    assert health.json()["share_url"].endswith("/share")
    page = client.get("/")
    assert page.status_code == 200
    assert "Pictures" in page.text
    assert "/static/js/app.js" in page.text


def test_a_picture_is_filed_and_its_totals_add_up(client, monkeypatch):
    _install(monkeypatch, [RECEIPT, SECOND])
    first = client.post("/api/pictures", files={"picture": ("cafe.png", _png(), "image/png")}, data={"collection": "Coffee"})
    assert first.status_code == 201
    body = first.json()
    assert body["kind"] == "receipt"
    assert body["collection"] == "Coffee"
    assert body["noted_on"] == "2026-12-07"
    assert body["has_image"] is True
    assert any(fact["label"] == "Latte" and fact["value_number"] == 5.5 for fact in body["facts"])
    image = client.get(f"/api/captures/{body['id']}/image")
    assert image.status_code == 200
    assert image.content[:2] == b"\xff\xd8"

    second = client.post("/api/pictures", files={"picture": ("two.png", _png(), "image/png")}, data={"collection": "Coffee"})
    assert second.status_code == 201

    overview = client.get("/api/reports/overview", params={"collection": "Coffee"}).json()
    assert overview["captures"] == 2
    assert overview["money"]["by_unit"] == [{"unit": "USD", "count": 2, "sum": 16.77, "avg": 8.38}]
    series = client.get("/api/reports/series", params={"kind": "receipt"}).json()["series"]
    totals = next(item for item in series if item["label"] == "Total")
    assert totals["count"] == 2
    assert totals["sum"] == 16.77
    subtotal = next(item for item in series if item["label"] == "Subtotal")
    assert subtotal["sum"] == 6.25

    found = client.get("/api/captures", params={"q": "latte"})
    assert found.json()["total"] == 1
    assert found.json()["captures"][0]["highlight"] == "Total $6.77"

    saved = client.patch(f"/api/captures/{body['id']}", json={"title": "Morning coffee", "collection": "Cafe"})
    assert saved.status_code == 200
    assert saved.json()["title"] == "Morning coffee"
    assert saved.json()["collection"] == "Cafe"

    sheet = client.get("/api/export.csv")
    assert sheet.status_code == 200
    assert "Morning coffee" in sheet.text
    assert "Latte" in sheet.text
    exported = client.get("/api/export").json()
    assert len(exported["captures"]) == 2

    removed = client.delete(f"/api/captures/{body['id']}")
    assert removed.status_code == 204
    assert client.get(f"/api/captures/{body['id']}").status_code == 404
    assert client.get(f"/api/captures/{body['id']}/image").status_code == 404


def test_share_accepts_a_file_a_raw_body_and_html(client, monkeypatch):
    _install(monkeypatch, [RECEIPT])
    posted = client.post("/share", files={"picture": ("cafe.png", _png(), "image/png")}, params={"collection": "Coffee"})
    assert posted.status_code == 201
    assert posted.json()["collection"] == "Coffee"
    assert "fields" in posted.json()["message"]

    raw = client.post("/share", content=_png(), headers={"Content-Type": "image/png"})
    assert raw.status_code == 201
    assert raw.json()["kind"] == "receipt"

    page = client.post(
        "/share",
        files={"picture": ("cafe.png", _png(), "image/png")},
        headers={"Accept": "text/html"},
    )
    assert page.status_code == 201
    assert "Open what was read" in page.text


def test_bad_pictures_are_refused(client):
    refused = client.post("/api/pictures", files={"picture": ("notes.txt", b"hello", "text/plain")})
    assert refused.status_code == 422
    assert "picture" in refused.json()["detail"].lower()
    empty = client.post("/api/pictures", files={"picture": ("empty.png", b"", "image/png")})
    assert empty.status_code == 422
    missing = client.patch("/api/captures/99", json={"title": "Nope"})
    assert missing.status_code == 404
    bad_kind = client.post("/api/pictures", files={"picture": ("cafe.png", _png(), "image/png")})
    # A real tiny picture can be stored when tesseract is absent or present; only check the kind validator.
    if bad_kind.status_code == 201:
        rejected = client.patch(f"/api/captures/{bad_kind.json()['id']}", json={"kind": "nope"})
        assert rejected.status_code == 422
