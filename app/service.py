"""Store a picture's facts and answer reports from them."""

from __future__ import annotations

import csv
import io
import logging
import uuid
from datetime import date, datetime, timezone
from pathlib import Path

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.config import settings
from app.extract import KINDS, PictureError, format_money, is_total_label, norm_label
from app.models import Capture, Fact
from app.photos import read_picture
from app.schemas import CapturePatch

logger = logging.getLogger("uvicorn.error")


def add_picture(db: Session, data: bytes, filename: str, collection: str = "") -> dict:
    group = _clean_collection(collection)
    read = read_picture(data, _safe_name(filename))
    relpath = _store_jpeg(read.image_jpeg) if read.image_jpeg else None
    capture = Capture(
        title=read.title,
        kind=read.kind if read.kind in KINDS else "note",
        collection=group,
        summary=read.summary,
        raw_text=read.raw_text,
        source_name=_safe_name(filename),
        byte_size=read.source_bytes or len(data),
        width=read.width,
        height=read.height,
        quality=read.quality,
        noted_on=_as_date(read.noted_on),
        noted_at=read.noted_at if read.noted_at and len(read.noted_at) == 5 else None,
        image_relpath=relpath,
    )
    try:
        db.add(capture)
        db.flush()
        for position, item in enumerate(read.facts):
            db.add(
                Fact(
                    capture_id=capture.id,
                    position=position,
                    label=item.label,
                    value_text=item.value_text,
                    value_number=item.value_number,
                    unit=item.unit,
                    kind=item.kind,
                    detail=item.detail,
                )
            )
        db.commit()
    except Exception:
        db.rollback()
        _unlink(relpath)
        raise
    db.refresh(capture)
    logger.info("Stored picture id=%s kind=%s facts=%s", capture.id, capture.kind, len(read.facts))
    return capture_detail(capture)


def list_captures(
    db: Session,
    *,
    q: str = "",
    kind: str = "",
    collection: str = "",
    limit: int = 50,
    offset: int = 0,
) -> dict:
    stmt = _filtered(q=q, kind=kind, collection=collection)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(Capture.created_at.desc(), Capture.id.desc()).limit(limit).offset(offset)).all()
    highlights = _highlights(db, [row.id for row in rows])
    counts = _fact_counts(db, [row.id for row in rows])
    return {
        "total": total,
        "kinds": _kind_counts(db),
        "collections": _collection_counts(db),
        "captures": [
            _card(row, fact_count=counts.get(row.id, 0), highlight=highlights.get(row.id))
            for row in rows
        ],
    }


def get_capture(db: Session, capture_id: int) -> Capture:
    capture = db.get(Capture, capture_id)
    if capture is None:
        raise PictureError("That picture isn't on this machine.")
    return capture


def capture_detail(capture: Capture) -> dict:
    facts = [_fact_out(fact) for fact in capture.facts]
    return {
        **_card(capture, fact_count=len(facts), highlight=_highlight_from(capture.facts)),
        "raw_text": capture.raw_text,
        "source_name": capture.source_name,
        "byte_size": capture.byte_size,
        "width": capture.width,
        "height": capture.height,
        "has_image": bool(capture.image_relpath),
        "facts": facts,
    }


def update_capture(db: Session, capture_id: int, patch: CapturePatch) -> dict:
    capture = get_capture(db, capture_id)
    if patch.title is not None:
        capture.title = patch.title
    if patch.kind is not None:
        capture.kind = patch.kind
    if patch.collection is not None:
        capture.collection = patch.collection
    db.commit()
    db.refresh(capture)
    return capture_detail(capture)


def delete_capture(db: Session, capture_id: int) -> None:
    capture = get_capture(db, capture_id)
    relpath = capture.image_relpath
    db.delete(capture)
    db.commit()
    _unlink(relpath)


def image_file(capture: Capture) -> Path | None:
    if not capture.image_relpath:
        return None
    root = (settings.data_dir / "images").resolve()
    path = (settings.data_dir / capture.image_relpath).resolve()
    if not path.is_relative_to(root):
        return None
    if not path.is_file():
        return None
    return path


def overview(db: Session, *, kind: str = "", collection: str = "") -> dict:
    captures = db.scalars(_filtered(kind=kind, collection=collection).order_by(Capture.id)).all()
    ids = [capture.id for capture in captures]
    facts = []
    if ids:
        facts = db.scalars(select(Fact).where(Fact.capture_id.in_(ids))).all()
    by_kind: dict[str, int] = {}
    for capture in captures:
        by_kind[capture.kind] = by_kind.get(capture.kind, 0) + 1
    by_collection: dict[str, int] = {}
    for capture in captures:
        name = capture.collection or ""
        by_collection[name] = by_collection.get(name, 0) + 1
    chosen: dict[int, Fact] = {}
    totals = [
        fact
        for fact in facts
        if fact.kind == "money" and fact.value_number is not None and is_total_label(fact.label)
    ]
    for fact in sorted(totals, key=lambda item: (item.capture_id, item.position)):
        chosen[fact.capture_id] = fact
    by_unit: dict[str, list[float]] = {}
    for fact in chosen.values():
        by_unit.setdefault(fact.unit or "USD", []).append(float(fact.value_number or 0))
    money_out = []
    for unit, values in sorted(by_unit.items()):
        money_out.append(
            {
                "unit": unit,
                "count": len(values),
                "sum": round(sum(values), 2),
                "avg": round(sum(values) / len(values), 2),
            }
        )
    recent = []
    ordered = sorted(captures, key=lambda item: (item.created_at, item.id), reverse=True)[:8]
    highlights = _highlights(db, [item.id for item in ordered])
    counts = _fact_counts(db, [item.id for item in ordered])
    for capture in ordered:
        recent.append(_card(capture, fact_count=counts.get(capture.id, 0), highlight=highlights.get(capture.id)))
    return {
        "captures": len(captures),
        "facts": len(facts),
        "by_kind": [{"kind": name, "count": count} for name, count in sorted(by_kind.items(), key=lambda item: (-item[1], item[0]))],
        "by_collection": [
            {"collection": name, "count": count}
            for name, count in sorted(by_collection.items(), key=lambda item: (-item[1], item[0]))
            if name
        ],
        "collections": _collection_counts(db),
        "money": {"mixed": len(money_out) > 1, "by_unit": money_out},
        "recent": recent,
    }


def series_for(db: Session, *, kind: str = "", collection: str = "") -> dict:
    captures = db.scalars(_filtered(kind=kind, collection=collection)).all()
    if not captures:
        return {"series": []}
    by_id = {capture.id: capture for capture in captures}
    facts = db.scalars(
        select(Fact).where(Fact.capture_id.in_(list(by_id)), Fact.value_number.is_not(None))
    ).all()
    groups: dict[tuple[str, str, str], list[Fact]] = {}
    for fact in facts:
        key = (norm_label(fact.label) or "value", fact.unit or "", fact.kind)
        groups.setdefault(key, []).append(fact)
    series = []
    for (label_key, unit, fact_kind), items in groups.items():
        labels = [item.label for item in items if item.label]
        display = max(set(labels), key=labels.count) if labels else label_key
        values = [float(item.value_number) for item in items if item.value_number is not None]
        if not values:
            continue
        points = []
        for item in items:
            capture = by_id[item.capture_id]
            points.append(
                {
                    "capture_id": capture.id,
                    "title": capture.title,
                    "when": _when(capture),
                    "value": _round_for(fact_kind, float(item.value_number or 0)),
                    "text": _display(item),
                    "unit": item.unit or "",
                }
            )
        points.sort(key=lambda point: (point["when"], point["capture_id"]))
        series.append(
            {
                "label": display,
                "unit": unit,
                "kind": fact_kind,
                "count": len(values),
                "sum": _round_for(fact_kind, sum(values)),
                "avg": _round_for(fact_kind, sum(values) / len(values)),
                "min": _round_for(fact_kind, min(values)),
                "max": _round_for(fact_kind, max(values)),
                "points": points[-60:],
            }
        )
    series.sort(key=lambda item: (-item["count"], -abs(item["sum"]), item["label"].lower()))
    return {"series": series[:80]}


def export_payload(db: Session) -> dict:
    captures = db.scalars(select(Capture).order_by(Capture.id)).all()
    return {"app": "Pictures", "captures": [capture_detail(capture) for capture in captures]}


def export_csv(db: Session) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        ["capture_id", "when", "title", "kind", "collection", "label", "value", "number", "unit", "fact_kind"]
    )
    captures = db.scalars(select(Capture).order_by(Capture.id)).all()
    for capture in captures:
        for fact in capture.facts:
            writer.writerow(
                [
                    capture.id,
                    _when(capture),
                    _csv_safe(capture.title),
                    capture.kind,
                    _csv_safe(capture.collection),
                    _csv_safe(fact.label),
                    _csv_safe(fact.value_text),
                    "" if fact.value_number is None else fact.value_number,
                    fact.unit or "",
                    fact.kind,
                ]
            )
    return buffer.getvalue()


def _filtered(*, q: str = "", kind: str = "", collection: str = ""):
    stmt = select(Capture)
    if kind:
        stmt = stmt.where(Capture.kind == kind)
    if collection:
        stmt = stmt.where(func.lower(Capture.collection) == collection.strip().lower())
    needle = q.strip()[:200]
    if needle:
        like = f"%{_escape_like(needle)}%"
        fact_ids = select(Fact.capture_id).where(
            or_(Fact.label.ilike(like, escape="\\"), Fact.value_text.ilike(like, escape="\\"))
        )
        stmt = stmt.where(
            or_(
                Capture.title.ilike(like, escape="\\"),
                Capture.summary.ilike(like, escape="\\"),
                Capture.raw_text.ilike(like, escape="\\"),
                Capture.collection.ilike(like, escape="\\"),
                Capture.id.in_(fact_ids),
            )
        )
    return stmt


def _card(capture: Capture, *, fact_count: int, highlight: str | None) -> dict:
    return {
        "id": capture.id,
        "title": capture.title,
        "kind": capture.kind,
        "collection": capture.collection,
        "summary": capture.summary,
        "fact_count": fact_count,
        "quality": capture.quality,
        "created_at": _iso(capture.created_at),
        "noted_on": capture.noted_on.isoformat() if capture.noted_on else None,
        "noted_at": capture.noted_at,
        "highlight": highlight,
    }


def _fact_out(fact: Fact) -> dict:
    return {
        "id": fact.id,
        "label": fact.label,
        "value": _display(fact),
        "value_text": fact.value_text,
        "value_number": fact.value_number,
        "unit": fact.unit,
        "kind": fact.kind,
        "detail": fact.detail,
    }


def _display(fact: Fact) -> str:
    if fact.kind == "money":
        return format_money(fact.value_number, fact.unit) or fact.value_text
    if fact.kind == "percent" and fact.value_number is not None:
        return f"{_trim(fact.value_number)}%"
    if fact.kind == "measure" and fact.value_number is not None:
        unit = fact.unit or ""
        return f"{_trim(fact.value_number)} {unit}".strip()
    if fact.kind == "ratio":
        return fact.value_text
    return fact.value_text


def _highlight_from(facts: list[Fact]) -> str | None:
    totals = [fact for fact in facts if fact.kind == "money" and is_total_label(fact.label)]
    chosen = totals[-1] if totals else next((fact for fact in facts if fact.kind == "money"), None)
    if chosen is None:
        return None
    return f"{chosen.label} {_display(chosen)}".strip()


def _highlights(db: Session, ids: list[int]) -> dict[int, str]:
    if not ids:
        return {}
    facts = db.scalars(select(Fact).where(Fact.capture_id.in_(ids), Fact.kind == "money").order_by(Fact.position)).all()
    grouped: dict[int, list[Fact]] = {}
    for fact in facts:
        grouped.setdefault(fact.capture_id, []).append(fact)
    return {capture_id: text for capture_id, items in grouped.items() if (text := _highlight_from(items))}


def _fact_counts(db: Session, ids: list[int]) -> dict[int, int]:
    if not ids:
        return {}
    rows = db.execute(
        select(Fact.capture_id, func.count(Fact.id)).where(Fact.capture_id.in_(ids)).group_by(Fact.capture_id)
    ).all()
    return {capture_id: count for capture_id, count in rows}


def _kind_counts(db: Session) -> list[dict]:
    rows = db.execute(select(Capture.kind, func.count(Capture.id)).group_by(Capture.kind)).all()
    return [{"kind": kind, "count": count} for kind, count in sorted(rows, key=lambda item: (-item[1], item[0]))]


def _collection_counts(db: Session) -> list[dict]:
    rows = db.execute(
        select(Capture.collection, func.count(Capture.id)).where(Capture.collection != "").group_by(Capture.collection)
    ).all()
    return [
        {"collection": name, "count": count}
        for name, count in sorted(rows, key=lambda item: (-item[1], item[0].lower()))
    ]


def _store_jpeg(payload: bytes) -> str:
    folder = settings.data_dir / "images"
    folder.mkdir(parents=True, exist_ok=True)
    relpath = f"images/{uuid.uuid4().hex}.jpg"
    path = settings.data_dir / relpath
    path.write_bytes(payload)
    return relpath


def _unlink(relpath: str | None) -> None:
    if not relpath:
        return
    root = (settings.data_dir / "images").resolve()
    path = (settings.data_dir / relpath).resolve()
    if path.is_relative_to(root) and path.is_file():
        path.unlink()


def _clean_collection(value: str) -> str:
    value = " ".join((value or "").split())
    if len(value) > 60:
        raise PictureError("Keep the group name under 60 characters.")
    return value


def _safe_name(filename: str) -> str:
    name = (filename or "").replace("\\", "/").rsplit("/", 1)[-1].strip()
    name = "".join(character for character in name if character.isprintable())
    return name[:120]


def _as_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def _iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.isoformat()


def _when(capture: Capture) -> str:
    if capture.noted_on:
        clock = f" {capture.noted_at}" if capture.noted_at else ""
        return f"{capture.noted_on.isoformat()}{clock}"
    created = capture.created_at
    if created is None:
        return ""
    return created.date().isoformat()


def _round_for(kind: str, number: float) -> float:
    if kind == "money":
        return round(number, 2)
    return round(number, 4)


def _trim(number: float) -> str:
    if float(number).is_integer():
        return str(int(number))
    return f"{number:.4f}".rstrip("0").rstrip(".")


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _csv_safe(value: str) -> str:
    if value and value[0] in "=+-@":
        return "'" + value
    return value
