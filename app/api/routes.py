import logging

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, Response, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.extract import KINDS, PictureError
from app.photos import MAX_BYTES
from app.schemas import CapturePatch
from app.service import (
    add_picture,
    capture_detail,
    delete_capture,
    export_csv,
    export_payload,
    get_capture,
    image_file,
    list_captures,
    overview,
    series_for,
    update_capture,
)
from app.share import share_message, share_page

router = APIRouter()
logger = logging.getLogger("uvicorn.error")


def _status_for(exc: PictureError) -> int:
    if "isn't on this machine" in str(exc):
        return 404
    return 422


def _refuse(detail: str, *, as_html: bool, status: int = 422) -> Response:
    logger.warning("Picture refused: %s", detail)
    if as_html:
        return HTMLResponse(share_page(detail, ok=False), status_code=status)
    raise HTTPException(status_code=status, detail=detail)


def _wants_html(request: Request) -> bool:
    return "text/html" in request.headers.get("accept", "")


@router.get("/api/health")
def health() -> dict:
    return {"status": "ok", "app": "Pictures", "share_url": f"{settings.public_base}/share"}


@router.get("/api/captures")
def get_captures(
    q: str = "",
    kind: str = "",
    collection: str = "",
    limit: int = 50,
    offset: int = 0,
    db: Session = Depends(get_db),
) -> dict:
    if kind and kind not in KINDS:
        raise HTTPException(status_code=422, detail="Pick a picture type Pictures knows.")
    limit = min(max(limit, 1), 200)
    offset = max(offset, 0)
    return list_captures(db, q=q, kind=kind, collection=collection, limit=limit, offset=offset)


@router.get("/api/captures/{capture_id}")
def get_one(capture_id: int, db: Session = Depends(get_db)) -> dict:
    try:
        capture = get_capture(db, capture_id)
    except PictureError as exc:
        raise HTTPException(status_code=_status_for(exc), detail=str(exc)) from exc
    return capture_detail(capture)


@router.patch("/api/captures/{capture_id}")
def patch_one(capture_id: int, payload: CapturePatch, db: Session = Depends(get_db)) -> dict:
    try:
        return update_capture(db, capture_id, payload)
    except PictureError as exc:
        raise HTTPException(status_code=_status_for(exc), detail=str(exc)) from exc


@router.delete("/api/captures/{capture_id}", status_code=204)
def delete_one(capture_id: int, db: Session = Depends(get_db)) -> Response:
    try:
        delete_capture(db, capture_id)
    except PictureError as exc:
        raise HTTPException(status_code=_status_for(exc), detail=str(exc)) from exc
    return Response(status_code=204)


@router.get("/api/captures/{capture_id}/image")
def capture_image(capture_id: int, db: Session = Depends(get_db)) -> FileResponse:
    try:
        capture = get_capture(db, capture_id)
    except PictureError as exc:
        raise HTTPException(status_code=_status_for(exc), detail=str(exc)) from exc
    path = image_file(capture)
    if path is None:
        raise HTTPException(status_code=404, detail="That picture file is gone.")
    return FileResponse(path, media_type="image/jpeg")


@router.post("/api/pictures", status_code=201)
async def post_picture(
    request: Request,
    picture: UploadFile = File(...),
    collection: str = Form(""),
    db: Session = Depends(get_db),
) -> dict:
    _reject_huge(request)
    data = await picture.read()
    try:
        return add_picture(db, data, picture.filename or "", collection)
    except PictureError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/share")
async def share(request: Request, collection: str = Query(""), db: Session = Depends(get_db)) -> Response:
    _reject_huge(request)
    as_html = _wants_html(request)
    try:
        data, filename, group = await _incoming_picture(request, collection)
        result = add_picture(db, data, filename, group)
    except PictureError as exc:
        return _refuse(str(exc), as_html=as_html, status=_status_for(exc))
    message = share_message(result)
    if as_html:
        return HTMLResponse(share_page(message, ok=True, capture_id=result["id"]), status_code=201)
    return JSONResponse({**result, "message": message}, status_code=201)


@router.get("/api/reports/overview")
def report_overview(kind: str = "", collection: str = "", db: Session = Depends(get_db)) -> dict:
    if kind and kind not in KINDS:
        raise HTTPException(status_code=422, detail="Pick a picture type Pictures knows.")
    return overview(db, kind=kind, collection=collection)


@router.get("/api/reports/series")
def report_series(kind: str = "", collection: str = "", db: Session = Depends(get_db)) -> dict:
    if kind and kind not in KINDS:
        raise HTTPException(status_code=422, detail="Pick a picture type Pictures knows.")
    return series_for(db, kind=kind, collection=collection)


@router.get("/api/export")
def export_json(db: Session = Depends(get_db)) -> JSONResponse:
    return JSONResponse(
        export_payload(db),
        headers={"Content-Disposition": 'attachment; filename="pictures.json"'},
    )


@router.get("/api/export.csv")
def export_spreadsheet(db: Session = Depends(get_db)) -> Response:
    return Response(
        export_csv(db),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="pictures.csv"'},
    )


def _reject_huge(request: Request) -> None:
    raw = request.headers.get("content-length", "")
    if raw.isdigit() and int(raw) > MAX_BYTES + 2_000_000:
        raise HTTPException(status_code=422, detail="That picture is too large.")


async def _incoming_picture(request: Request, collection: str) -> tuple[bytes, str, str]:
    """Accept the picture however a shortcut or the share sheet sends it."""
    content_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    group = collection
    if content_type.startswith("image/") or content_type == "application/octet-stream":
        data = await request.body()
        if not data:
            raise PictureError("Pictures received an empty picture.")
        return data, "picture", group
    form = await request.form()
    uploads = []
    texts: dict[str, str] = {}
    for key, value in form.multi_items():
        if isinstance(value, str):
            texts.setdefault(key.lower(), value)
            continue
        if hasattr(value, "read"):
            uploads.append((key.lower(), value))
    chosen = None
    for key, upload in uploads:
        if key in {"picture", "file", "image", "photo"}:
            chosen = upload
            break
    if chosen is None and uploads:
        chosen = uploads[0][1]
    if chosen is None:
        raise PictureError("Pictures didn't receive a picture. Send a file named picture.")
    data = await chosen.read()
    if not data:
        raise PictureError("Pictures received an empty picture.")
    if not group:
        group = texts.get("collection", "")
    filename = getattr(chosen, "filename", "") or "picture"
    return data, filename, group
