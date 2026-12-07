"""Turn the text of any picture into facts a report can use."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime, timedelta

KINDS = ("receipt", "invoice", "statement", "label", "form", "table", "card", "note", "photo")

TOTAL_LABELS = frozenset(
    {
        "total",
        "grand total",
        "amount due",
        "total due",
        "balance due",
        "amount",
        "total amount",
        "payment due",
        "new balance",
    }
)

MONEY_WORDS = frozenset(
    {"subtotal", "tax", "tip", "price", "cost", "fee", "balance", "tender", "payment", "discount", "paid", "change"}
)

COUNT_WORDS = frozenset(
    {
        "qty",
        "quantity",
        "count",
        "age",
        "score",
        "points",
        "days",
        "pages",
        "items",
        "servings",
        "steps",
        "reps",
        "sets",
        "calories",
        "calorie",
    }
)

ID_WORDS = frozenset(
    {
        "number",
        "no",
        "id",
        "account",
        "invoice",
        "order",
        "check",
        "zip",
        "code",
        "ref",
        "confirmation",
        "reference",
        "po",
        "ssn",
        "ein",
        "policy",
        "member",
        "auth",
        "authorization",
    }
)

CARD_WORDS = frozenset({"visa", "mastercard", "amex", "discover", "card", "ending"})

STOPWORDS = frozenset(
    {"is", "was", "the", "a", "an", "of", "for", "and", "or", "to", "at", "in", "on", "by", "with", "from"}
)

UNIT_NAMES = {
    "cal": "cal",
    "calorie": "cal",
    "calories": "cal",
    "kcal": "kcal",
    "mg": "mg",
    "mcg": "mcg",
    "g": "g",
    "kg": "kg",
    "lb": "lb",
    "lbs": "lb",
    "oz": "oz",
    "ml": "ml",
    "km": "km",
    "mi": "mi",
    "mile": "mi",
    "miles": "mi",
    "min": "min",
    "mins": "min",
    "minute": "min",
    "minutes": "min",
    "hr": "hr",
    "hrs": "hr",
    "hour": "hr",
    "hours": "hr",
    "mph": "mph",
    "bpm": "bpm",
    "mmhg": "mmHg",
    "cup": "cup",
    "cups": "cup",
    "glass": "glass",
    "glasses": "glass",
    "serving": "serving",
    "servings": "serving",
    "iu": "IU",
}

_SPACED_UNITS = (
    "calories|calorie|kcal|milligrams|milligram|kilograms|kilogram|pounds|pound|"
    "ounces|ounce|miles|mile|kilometers|kilometer|minutes|minute|hours|hour|"
    "glasses|glass|servings|serving|cups|cup|mcg|mg|kg|lb|lbs|oz|ml|km|mi|"
    "mins|min|hrs|hr|mph|bpm|mmhg|iu|cal|g"
)
_ATTACHED_UNITS = "kcal|mcg|mg|kg|lb|oz|ml|km|mi|cal|g"

MEASURE_LINE = re.compile(
    rf"^(?P<label>[A-Za-z][A-Za-z0-9 /&.'()-]{{0,40}}?)\s+(?P<num>\d+(?:\.\d+)?)\s*(?P<unit>{_SPACED_UNITS})$",
    re.I,
)
DEGREE_LINE = re.compile(
    r"^(?P<label>[A-Za-z][A-Za-z ]{0,30}?)\s*(?P<num>-?\d+(?:\.\d+)?)\s*°\s*(?P<scale>[fc])$",
    re.I,
)
GLOBAL_MEASURE = re.compile(
    rf"(?<![\w.])(?P<num>\d+(?:\.\d+)?)\s*(?P<unit>{_SPACED_UNITS})\b"
    rf"|(?<![\w.])(?P<num2>\d+(?:\.\d+)?)(?P<unit2>{_ATTACHED_UNITS})\b",
    re.I,
)
KV_LINE = re.compile(r"^(?P<label>[A-Za-z][A-Za-z0-9 #/&.'()-]{0,40}?)\s*[:|]\s*(?P<value>.+)$")
GAP_LINE = re.compile(r"^(?P<label>[A-Za-z][A-Za-z0-9 #/&.'()-]{0,40}?)\s{{2,}}(?P<value>\S(?:.*\S)?)$")
BARE_PRICE = re.compile(
    r"^(?P<label>[A-Za-z][A-Za-z0-9 &'./%-]{0,40}?)\s+(?P<num>\d{1,6}(?:,\d{3})*\.\d{2})$"
)
INT_LINE = re.compile(r"^(?P<label>[A-Za-z][A-Za-z ]{0,40}?)\s*[#:]?\s*(?P<num>\d{1,12})$")
PERCENT_VALUE = re.compile(r"^(?P<num>\d+(?:\.\d+)?)\s*%$")
PERCENT_ANY = re.compile(
    r"(?:(?P<label>[A-Za-z][A-Za-z][A-Za-z ]{0,24}?)\s+)?(?P<num>\d+(?:\.\d+)?)\s*%"
)
EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
URL_RE = re.compile(r"(?i)\b(?:https?://|www\.)[^\s<>'\"]+")
PHONE_RE = re.compile(r"(?<!\d)(?:\+?1[\s.-]?)?(?:\(\d{3}\)|\d{3})[\s.-]\d{3}[\s.-]\d{4}(?!\d)")
PHONE_COMPACT = re.compile(r"(?<!\w)\+\d{11,15}(?!\d)")
BP_RE = re.compile(r"\b(?:bp|blood pressure)\b\s*[:|]?\s*(\d{2,3})\s*/\s*(\d{2,3})\b", re.I)
RATIO_VALUE = re.compile(r"^(\d{2,3})\s*/\s*(\d{2,3})$")
_AMOUNT = r"\d{1,3}(?:[.,]\d{3})+(?:[.,]\d{2})?|\d+[.,]\d{2}|\d+"
MONEY_RE = re.compile(
    rf"(?<![\w/])(\()?\s*(-)?\s*([$€£])\s*({_AMOUNT})\s*(\))?(?![\w])"
)
MONEY_CODE = re.compile(
    r"(?<![\w/])(-)?\s*(\d{1,3}(?:,\d{3})*\.\d{2}|\d+\.\d{2})\s*(USD|EUR|GBP|dollars?)\b",
    re.I,
)
_MERIDIAN = r"(?:AM|PM|A\.M\.|P\.M\.)"
TIME_RE = re.compile(rf"\b(\d{{1,2}}):(\d{{2}})(?::(\d{{2}}))?\s*({_MERIDIAN})?\b", re.I)
_MONTHS = {
    "jan": 1,
    "feb": 2,
    "mar": 3,
    "apr": 4,
    "may": 5,
    "jun": 6,
    "jul": 7,
    "aug": 8,
    "sep": 9,
    "oct": 10,
    "nov": 11,
    "dec": 12,
}
_MONTH = (
    r"jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|"
    r"jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?"
)
_WEEKDAY = r"(?:mon|tue|tues|wed|thu|thur|thurs|fri|sat|sun)[a-z]*"
NAMED_DATE = re.compile(
    rf"\b(?:{_WEEKDAY}[,.]?\s+)?({_MONTH})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?(?:[,.]?\s+((?:19|20)\d{{2}}))?\b",
    re.I,
)
ISO_DATE = re.compile(r"\b((?:19|20)\d{2})-(\d{2})-(\d{2})\b")
SLASH_DATE = re.compile(r"\b(\d{1,2})/(\d{1,2})/((?:19|20)\d{2}|\d{2})\b")

MAX_TEXT = 80_000
MAX_FACTS = 200
SYMBOLS = {"$": "USD", "€": "EUR", "£": "GBP"}
CODES = {"usd": "USD", "eur": "EUR", "gbp": "GBP", "dollar": "USD", "dollars": "USD"}


class PictureError(Exception):
    pass


@dataclass
class ReadFact:
    label: str
    value_text: str
    value_number: float | None
    unit: str | None
    kind: str
    detail: str


@dataclass
class ReadPicture:
    title: str
    kind: str
    summary: str
    raw_text: str
    noted_on: str | None
    noted_at: str | None
    facts: list[ReadFact]
    quality: int = 0
    width: int = 0
    height: int = 0
    image_jpeg: bytes = b""
    source_bytes: int = 0


def norm_label(label: str) -> str:
    text = label.lower().replace("&", " and ")
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def is_total_label(label: str) -> bool:
    return norm_label(label) in TOTAL_LABELS


def format_money(number: float | None, unit: str | None) -> str:
    if number is None:
        return ""
    symbol = {"USD": "$", "EUR": "€", "GBP": "£"}.get(unit or "", "")
    sign = "-" if number < 0 else ""
    return f"{sign}{symbol}{abs(number):,.2f}"


def extract_document(
    text: str,
    *,
    filename: str = "",
    exif_when: datetime | None = None,
    today: date | None = None,
) -> ReadPicture:
    today = today or date.today()
    raw = _clean_text(text)[:MAX_TEXT]
    lines = [_squash(line) for line in raw.splitlines()]
    lines = [line for line in lines if line]
    money_context = _document_has_money(raw)
    table_facts, used, table_rows = _read_tables(lines, money_context, today)
    facts: list[ReadFact] = list(table_facts)
    for index, line in enumerate(lines):
        if index in used:
            continue
        found = _read_line(line, money_context, today)
        if found:
            facts.extend(found)
            used.add(index)
    facts.extend(_scan_rest(raw, facts, money_context, today))
    typed = [item for item in facts if item.kind != "text"]
    if len(typed) < 5:
        facts.extend(_leftover(lines, used))
    facts = _dedupe(facts)[:MAX_FACTS]
    kind = _classify(raw, facts, table_rows)
    title = _title(lines, filename, kind)
    facts = [
        item
        for item in facts
        if not (item.kind == "text" and norm_label(item.value_text) == norm_label(title))
    ]
    noted_on, noted_at = _choose_when(facts, exif_when, today)
    summary = _summary(title, kind, facts, raw)
    return ReadPicture(
        title=title,
        kind=kind,
        summary=summary,
        raw_text=raw,
        noted_on=noted_on,
        noted_at=noted_at,
        facts=facts,
    )


def _clean_text(text: str) -> str:
    text = unicodedata.normalize("NFKC", text or "")
    text = text.replace("\x0c", "\n").replace("\u00a0", " ")
    return text.strip()


def _squash(line: str) -> str:
    return re.sub(r"[ \t]+", lambda match: "  " if len(match.group(0)) > 1 or "\t" in match.group(0) else " ", line).strip()


def _document_has_money(text: str) -> bool:
    if re.search(r"[$€£]", text):
        return True
    if re.search(r"\b(USD|EUR|GBP)\b", text):
        return True
    return bool(re.search(r"\b(subtotal|amount due|grand total|sales tax)\b", text, re.I))


def _fact(
    label: str,
    value_text: str,
    value_number: float | None,
    unit: str | None,
    kind: str,
    detail: str,
) -> ReadFact:
    label = _clip(_clean_label(label) or _fallback_label(kind), 80)
    value_text = _clip(value_text.strip(), 300)
    detail = _clip(_squash(detail), 200)
    if value_number is not None:
        value_number = round(float(value_number), 4)
    return ReadFact(label, value_text, value_number, unit, kind, detail)


def _fallback_label(kind: str) -> str:
    return {
        "money": "Amount",
        "percent": "Percent",
        "date": "Date",
        "time": "Time",
        "email": "Email",
        "phone": "Phone",
        "url": "Link",
        "measure": "Measure",
        "ratio": "Blood pressure",
        "text": "Text",
        "pair": "Field",
    }.get(kind, "Field")


def _clean_label(label: str) -> str:
    label = label.strip(" :|-\t#")
    label = re.sub(r"\s+", " ", label)
    return label.strip()


def _clip(value: str, limit: int) -> str:
    value = value.strip()
    if len(value) <= limit:
        return value
    return value[: limit - 1].rstrip() + "…"


def _read_tables(lines: list[str], money_context: bool, today: date) -> tuple[list[ReadFact], set[int], int]:
    parsed: list[tuple[int, list[str] | None]] = [(index, _table_cells(line)) for index, line in enumerate(lines)]
    facts: list[ReadFact] = []
    used: set[int] = set()
    table_rows = 0
    index = 0
    while index < len(parsed):
        cells = parsed[index][1]
        if not cells:
            index += 1
            continue
        end = index + 1
        while end < len(parsed) and parsed[end][1] and len(parsed[end][1]) == len(cells):
            if parsed[end][0] != parsed[end - 1][0] + 1:
                break
            end += 1
        run = parsed[index:end]
        rows = [row for _, row in run if row]
        if len(run) >= 2 and _is_table(rows):
            header = None
            data = run
            if _is_header(rows[0]):
                header = rows[0]
                data = run[1:]
            if data:
                table_rows += len(data)
                for row_index, row in data:
                    if not row:
                        continue
                    detail = "  ".join(row)
                    for column, cell in enumerate(row):
                        label = header[column] if header and column < len(header) else f"Column {column + 1}"
                        if not cell or norm_label(cell) == norm_label(label):
                            continue
                        facts.append(_interpret(label, cell, money_context, detail, today))
                    used.add(row_index)
                if header is not None:
                    used.add(run[0][0])
            index = end
            continue
        index += 1
    return facts, used, table_rows


def _table_cells(line: str) -> list[str] | None:
    """Prefer wide gaps so 'New York' stays one cell, and fall back to words."""
    if "\t" in line or re.search(r"\s{2,}", line):
        parts = [part.strip() for part in re.split(r"\t+|\s{2,}", line) if part.strip()]
        if len(parts) >= 3:
            return parts
    words = line.split()
    if len(words) >= 3:
        return words
    return None


def _is_header(cells: list[str]) -> bool:
    words = sum(1 for cell in cells if re.search(r"[A-Za-z]", cell) and not re.search(r"\d", cell))
    return words > len(cells) / 2


def _plain_cell(cell: str) -> bool:
    """A table cell that is a number, not a date, a time, or a word."""
    return bool(re.fullmatch(r"-?[\$€£]?\d{1,3}(?:[.,]\d{3})*(?:[.,]\d+)?%?|-?\d+(?:[.,]\d+)?%?", cell.strip()))


def _is_table(rows: list[list[str]]) -> bool:
    data = rows[1:] if _is_header(rows[0]) else rows
    if len(data) < 2:
        return False
    numbered = sum(1 for row in data if sum(1 for cell in row if _plain_cell(cell)) >= 2)
    return numbered >= 2


def _read_line(line: str, money_context: bool, today: date) -> list[ReadFact]:
    found: list[ReadFact] = []
    pressure = BP_RE.search(line)
    if pressure and _plausible_bp(int(pressure.group(1)), int(pressure.group(2))):
        found.append(_pressure(line, int(pressure.group(1)), int(pressure.group(2))))
        return found

    paired = KV_LINE.match(line) or GAP_LINE.match(line)
    if paired:
        return [_interpret(paired.group("label"), paired.group("value"), money_context, line, today)]

    degree = DEGREE_LINE.match(line)
    if degree:
        return [_degree(degree.group("label"), degree.group("num"), degree.group("scale"), line)]

    measured = MEASURE_LINE.match(line)
    if measured:
        return [_measure(measured.group("label"), measured.group("num"), measured.group("unit"), line)]

    amounts = _currency_amounts(line)
    if amounts:
        return [_amount_fact(line, item) for item in amounts]

    bare = BARE_PRICE.match(line)
    if bare:
        return [_interpret(bare.group("label"), bare.group("num"), money_context, line, today)]

    percent = PERCENT_VALUE.fullmatch(line.strip())
    if percent is None and re.fullmatch(r"[A-Za-z][A-Za-z ]{0,24}?\s+\d+(?:\.\d+)?\s*%", line):
        percent = PERCENT_ANY.search(line)
    if percent and _line_is_percent(line):
        label = percent.groupdict().get("label") or "Percent"
        return [_percent(label, percent.group("num"), line)]

    dates = _find_dates(line, today)
    times = _find_times(line)
    if (dates or times) and _mostly_when(line, dates, times):
        found.extend(_date_fact(item[0], line) for item in dates)
        found.extend(_time_fact(item[0], line) for item in times)
        if found:
            return found

    integer = INT_LINE.match(line)
    if integer:
        return [_interpret(integer.group("label"), integer.group("num"), False, line, today)]

    if _line_is_contact(line):
        found.extend(_contacts_in(line))
        if found:
            return found
    return []


def _line_is_percent(line: str) -> bool:
    leftover = PERCENT_ANY.sub(" ", line)
    return not re.search(r"\d", leftover)


def _mostly_when(line: str, dates: list[tuple[str, int, int]], times: list[tuple[str, int, int]]) -> bool:
    if re.search(r"/\s*(mi|mile|miles|km|hr|h)\b", line, re.I):
        return False
    cleaned = line
    for _, start, end in sorted(dates + times, key=lambda item: item[1], reverse=True):
        cleaned = cleaned[:start] + " " + cleaned[end:]
    if re.search(r"\d", cleaned):
        return False
    leftover = re.sub(r"[^A-Za-z]+", "", cleaned)
    return len(leftover) <= 12


def _line_is_contact(line: str) -> bool:
    cleaned = EMAIL_RE.sub(" ", line)
    cleaned = URL_RE.sub(" ", cleaned)
    cleaned = PHONE_RE.sub(" ", cleaned)
    cleaned = PHONE_COMPACT.sub(" ", cleaned)
    return not re.search(r"[A-Za-z0-9]", cleaned)


def _interpret(label: str, value: str, money_context: bool, detail: str, today: date) -> ReadFact:
    value = value.strip()
    label = _clean_label(label)
    email = EMAIL_RE.fullmatch(value)
    if email:
        return _fact(label or "Email", email.group(0), None, None, "email", detail)
    url = _clean_url(value)
    if url and URL_RE.fullmatch(value.strip()):
        return _fact(label or "Link", url, None, None, "url", detail)
    phone = PHONE_RE.fullmatch(value) or PHONE_COMPACT.fullmatch(value)
    if phone:
        return _fact(label or "Phone", _squash(phone.group(0)), None, None, "phone", detail)
    ratio = RATIO_VALUE.match(value)
    if ratio and _pressure_label(label) and _plausible_bp(int(ratio.group(1)), int(ratio.group(2))):
        return _pressure(detail, int(ratio.group(1)), int(ratio.group(2)), label or "Blood pressure")
    degree = re.fullmatch(r"(-?\d+(?:\.\d+)?)\s*°\s*([fc])", value, re.I)
    if degree:
        return _degree(label, degree.group(1), degree.group(2), detail)
    measured = re.fullmatch(rf"(\d+(?:\.\d+)?)\s*({_SPACED_UNITS}|{_ATTACHED_UNITS})", value, re.I)
    if measured:
        return _measure(label, measured.group(1), measured.group(2), detail)
    amounts = _currency_amounts(value)
    if len(amounts) == 1:
        leftover = value[: amounts[0]["start"]] + value[amounts[0]["end"] :]
        if not re.search(r"[A-Za-z0-9]", leftover):
            amount = amounts[0]
            shown = format_money(amount["number"], amount["unit"])
            return _fact(label or "Amount", shown, amount["number"], amount["unit"], "money", detail)
    percent = PERCENT_VALUE.fullmatch(value)
    if percent:
        return _percent(label or "Percent", percent.group("num"), detail)
    dated = _find_dates(value, today)
    if len(dated) == 1 and _mostly_when(value, dated, []):
        return _date_fact(dated[0][0], detail, label or "Date")
    timed = _find_times(value)
    if len(timed) == 1 and _mostly_when(value, [], timed):
        return _time_fact(timed[0][0], detail, label or "Time")
    price = _plain_price(value)
    if price is not None and (money_context or _label_is_money(label)):
        return _fact(label or "Amount", format_money(price, "USD"), price, "USD", "money", detail)
    number = _plain_number(value)
    if number is not None and norm_label(label) in {"calories", "calorie", "energy"}:
        return _measure(label or "Calories", _trim_number(abs(number)), "cal", detail)
    if number is not None:
        kept = _numeric_value(label, number)
        shown = _trim_number(number)
        return _fact(label or "Field", shown, kept, None, "pair", detail)
    return _fact(label or "Field", value, None, None, "pair", detail)


def _label_is_money(label: str) -> bool:
    words = set(norm_label(label).split())
    return bool(words & MONEY_WORDS) or is_total_label(label)


def _pressure_label(label: str) -> bool:
    words = set(norm_label(label).split())
    return bool(words & {"bp", "blood", "pressure"}) and "vapor" not in words


def _plausible_bp(systolic: int, diastolic: int) -> bool:
    return 70 <= systolic <= 250 and 40 <= diastolic <= 150 and systolic > diastolic


def _pressure(detail: str, systolic: int, diastolic: int, label: str = "Blood pressure") -> ReadFact:
    return _fact(label, f"{systolic}/{diastolic}", float(systolic), "mmHg", "ratio", detail)


def _degree(label: str, raw: str, scale: str, detail: str) -> ReadFact:
    number = float(raw)
    unit = "°F" if scale.lower() == "f" else "°C"
    return _fact(label or "Temperature", _trim_number(number), number, unit, "measure", detail)


def _measure(label: str, raw: str, unit_raw: str, detail: str) -> ReadFact:
    number = float(raw)
    unit = UNIT_NAMES.get(unit_raw.lower(), unit_raw)
    if unit_raw.lower() in {"milligram", "milligrams"}:
        unit = "mg"
    elif unit_raw.lower() in {"kilogram", "kilograms"}:
        unit = "kg"
    elif unit_raw.lower() in {"pound", "pounds"}:
        unit = "lb"
    elif unit_raw.lower() in {"ounce", "ounces"}:
        unit = "oz"
    elif unit_raw.lower() in {"mile", "miles"}:
        unit = "mi"
    elif unit_raw.lower() in {"kilometer", "kilometers"}:
        unit = "km"
    return _fact(label or unit, _trim_number(number), number, unit, "measure", detail)


def _percent(label: str, raw: str, detail: str) -> ReadFact:
    number = float(raw)
    return _fact(label or "Percent", _trim_number(number), number, "%", "percent", detail)


def _date_fact(iso: str, detail: str, label: str = "Date") -> ReadFact:
    return _fact(label, iso, None, None, "date", detail)


def _time_fact(clock: str, detail: str, label: str = "Time") -> ReadFact:
    return _fact(label, clock, None, None, "time", detail)


def _plain_price(value: str) -> float | None:
    text = value.strip()
    if not re.fullmatch(r"-?\d{1,3}(?:,\d{3})*\.\d{2}|-?\d+\.\d{2}", text):
        return None
    number = _parse_localized(text.lstrip("-"))
    if number is None:
        return None
    return -number if text.startswith("-") else number


def _plain_number(value: str) -> float | None:
    text = value.strip().replace(",", "")
    if not re.fullmatch(r"-?\d+(?:\.\d+)?", text):
        return None
    try:
        return float(text)
    except ValueError:
        return None


def _numeric_value(label: str, number: float) -> float | None:
    words = set(norm_label(label).split())
    if words & ID_WORDS or words & CARD_WORDS:
        return None
    if abs(number) >= 10000 and not (words & COUNT_WORDS):
        return None
    if float(number).is_integer() and abs(number) >= 1000 and not (words & COUNT_WORDS):
        return None
    if abs(number) > 1_000_000_000:
        return None
    return number


def _currency_amounts(text: str) -> list[dict]:
    found = []
    for match in MONEY_RE.finditer(text):
        number = _parse_localized(match.group(4))
        if number is None:
            continue
        if match.group(2) or (match.group(1) and match.group(5)):
            number = -abs(number)
        found.append(
            {
                "number": number,
                "unit": SYMBOLS[match.group(3)],
                "start": match.start(),
                "end": match.end(),
            }
        )
    for match in MONEY_CODE.finditer(text):
        if any(item["start"] <= match.start() < item["end"] for item in found):
            continue
        number = _parse_localized(match.group(2))
        if number is None:
            continue
        if match.group(1):
            number = -abs(number)
        found.append(
            {
                "number": number,
                "unit": CODES[match.group(3).lower()],
                "start": match.start(),
                "end": match.end(),
            }
        )
    found.sort(key=lambda item: item["start"])
    return found


def _parse_localized(raw: str) -> float | None:
    text = raw.strip()
    if not text:
        return None
    if "," in text and "." in text:
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    elif "," in text:
        tail = text.split(",")[-1]
        text = text.replace(",", ".") if len(tail) == 2 else text.replace(",", "")
    elif re.fullmatch(r"\d{1,3}(\.\d{3})+", text):
        text = text.replace(".", "")
    try:
        number = float(text)
    except ValueError:
        return None
    if abs(number) > 1_000_000_000:
        return None
    return number


def _amount_fact(line: str, amount: dict) -> ReadFact:
    label = _label_before(line[: amount["start"]]) or "Amount"
    number = amount["number"]
    return _fact(label, format_money(number, amount["unit"]), number, amount["unit"], "money", line)


def _label_before(text: str) -> str:
    words = re.findall(r"[A-Za-z][A-Za-z'/&-]*", text)
    while words and words[-1].lower() in STOPWORDS:
        words.pop()
    if not words:
        return ""
    return " ".join(words[-4:])


def _find_dates(text: str, today: date) -> list[tuple[str, int, int]]:
    found: list[tuple[str, int, int]] = []
    seen: set[str] = set()

    def add(iso: str | None, start: int, end: int) -> None:
        if iso and iso not in seen:
            seen.add(iso)
            found.append((iso, start, end))

    lowered = text.lower()
    if re.search(r"\byesterday\b", lowered):
        match = re.search(r"\byesterday\b", lowered)
        if match:
            add((today - timedelta(days=1)).isoformat(), match.start(), match.end())
    if re.search(r"\btoday\b", lowered):
        match = re.search(r"\btoday\b", lowered)
        if match:
            add(today.isoformat(), match.start(), match.end())
    for match in NAMED_DATE.finditer(text):
        year = int(match.group(3)) if match.group(3) else None
        add(_resolve_date(year, _MONTHS[match.group(1).lower()[:3]], int(match.group(2)), today), match.start(), match.end())
    for match in ISO_DATE.finditer(text):
        add(_resolve_date(int(match.group(1)), int(match.group(2)), int(match.group(3)), today), match.start(), match.end())
    for match in SLASH_DATE.finditer(text):
        year = int(match.group(3))
        if year < 100:
            year += 2000
        add(_resolve_date(year, int(match.group(1)), int(match.group(2)), today), match.start(), match.end())
    return found


def _resolve_date(year: int | None, month: int, day: int, today: date) -> str | None:
    if year is not None:
        found = _real_date(year, month, day)
        if found is None or found.year < 2015 or found.year > 2100:
            return None
        return found.isoformat()
    found = _real_date(today.year, month, day)
    latest = today + timedelta(days=1)
    if found is not None and found > latest:
        found = _real_date(today.year - 1, month, day)
    if found is None or found < date(2015, 1, 1) or found > latest:
        return None
    return found.isoformat()


def _real_date(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _find_times(text: str) -> list[tuple[str, int, int]]:
    cleaned = re.sub(r"\b\d{1,2}:\d{2}\s*/\s*(?:mi|mile|miles|km|hr|h)\b", " ", text, flags=re.I)
    found: list[tuple[str, int, int]] = []
    seen: set[str] = set()
    for match in TIME_RE.finditer(cleaned):
        clock = _to_hhmm(int(match.group(1)), int(match.group(2)), match.group(4))
        if clock and clock not in seen:
            seen.add(clock)
            found.append((clock, match.start(), match.end()))
    return found


def _to_hhmm(hour: int, minute: int, meridian: str | None) -> str | None:
    if not 0 <= minute <= 59:
        return None
    if meridian:
        period = meridian.replace(".", "").upper()
        if period not in {"AM", "PM"} or not 1 <= hour <= 12:
            return None
        if period == "AM":
            hour = 0 if hour == 12 else hour
        else:
            hour = 12 if hour == 12 else hour + 12
    elif not 0 <= hour <= 23:
        return None
    return f"{hour:02d}:{minute:02d}"


def _scan_rest(text: str, facts: list[ReadFact], money_context: bool, today: date) -> list[ReadFact]:
    extra: list[ReadFact] = []
    known_dates = {item.value_text for item in facts if item.kind == "date"}
    for line in text.splitlines():
        found = _find_dates(line, today)
        if not found:
            continue
        clocks = _find_times(line)
        for iso, start, end in found:
            if iso in known_dates:
                continue
            explicit_year = bool(re.search(r"(?:19|20)\d{2}", line[start:end]))
            if not explicit_year and not _mostly_when(line, found, clocks):
                continue
            known_dates.add(iso)
            extra.append(_date_fact(iso, line))
    known_times = {item.value_text for item in facts if item.kind == "time"}
    for match in TIME_RE.finditer(text):
        if not match.group(4):
            continue
        clock = _to_hhmm(int(match.group(1)), int(match.group(2)), match.group(4))
        if clock and clock not in known_times:
            known_times.add(clock)
            window = text[max(0, match.start() - 40) : match.end() + 12]
            extra.append(_time_fact(clock, window))
    extra.extend(_new_contacts(text, facts))
    known_measures = {(norm_label(item.label), item.value_text, item.unit) for item in facts if item.kind == "measure"}
    for match in GLOBAL_MEASURE.finditer(text):
        raw = match.group("num") or match.group("num2")
        unit_raw = match.group("unit") or match.group("unit2")
        if raw is None or unit_raw is None:
            continue
        label = _label_before(text[max(0, match.start() - 40) : match.start()]) or unit_raw
        window = text[max(0, match.start() - 40) : match.end()]
        made = _measure(label, raw, unit_raw, window)
        key = (norm_label(made.label), made.value_text, made.unit)
        if key in known_measures:
            continue
        known_measures.add(key)
        extra.append(made)
    known_pct = {item.value_text for item in facts if item.kind == "percent"}
    for match in PERCENT_ANY.finditer(text):
        shown = _trim_number(float(match.group("num")))
        if shown in known_pct:
            continue
        known_pct.add(shown)
        extra.append(_percent(match.group("label") or "Percent", match.group("num"), match.group(0)))
    for match in BP_RE.finditer(text):
        systolic, diastolic = int(match.group(1)), int(match.group(2))
        shown = f"{systolic}/{diastolic}"
        if any(item.kind == "ratio" and item.value_text == shown for item in facts):
            continue
        if _plausible_bp(systolic, diastolic):
            extra.append(_pressure(match.group(0), systolic, diastolic))
    if money_context or _document_has_money(text):
        known_money = {(round(item.value_number or 0, 2), item.unit) for item in facts if item.kind == "money"}
        for amount in _currency_amounts(text):
            key = (round(amount["number"], 2), amount["unit"])
            if key in known_money:
                continue
            known_money.add(key)
            window_start = max(0, amount["start"] - 40)
            window = text[window_start : amount["end"]]
            local = {
                **amount,
                "start": amount["start"] - window_start,
                "end": amount["end"] - window_start,
            }
            extra.append(_amount_fact(window, local))
    return extra


def _contacts_in(text: str) -> list[ReadFact]:
    found = []
    for match in EMAIL_RE.finditer(text):
        found.append(_fact("Email", match.group(0), None, None, "email", match.group(0)))
    for match in URL_RE.finditer(text):
        url = _clean_url(match.group(0))
        if url:
            found.append(_fact("Link", url, None, None, "url", match.group(0)))
    for match in list(PHONE_RE.finditer(text)) + list(PHONE_COMPACT.finditer(text)):
        found.append(_fact("Phone", _squash(match.group(0)), None, None, "phone", match.group(0)))
    return found


def _new_contacts(text: str, facts: list[ReadFact]) -> list[ReadFact]:
    known = {(item.kind, item.value_text.lower()) for item in facts}
    extra = []
    for item in _contacts_in(text):
        key = (item.kind, item.value_text.lower())
        if key in known:
            continue
        known.add(key)
        extra.append(item)
    return extra


def _clean_url(value: str) -> str:
    return value.strip().rstrip(".,);]")


def _leftover(lines: list[str], used: set[int]) -> list[ReadFact]:
    extra = []
    for index, line in enumerate(lines):
        if index in used:
            continue
        letters = sum(character.isalpha() for character in line)
        if letters < 3 or len(line) > 180:
            continue
        if norm_label(line) in TOTAL_LABELS:
            continue
        extra.append(_fact("Text", line, None, None, "text", line))
        if len(extra) >= 40:
            break
    return extra


def _dedupe(facts: list[ReadFact]) -> list[ReadFact]:
    kept: list[ReadFact] = []
    seen: set[tuple] = set()
    for item in facts:
        number = None if item.value_number is None else round(item.value_number, 4)
        key = (item.kind, norm_label(item.label), item.value_text.lower(), item.unit or "", number)
        if key in seen:
            continue
        seen.add(key)
        kept.append(item)
    return kept


def _classify(text: str, facts: list[ReadFact], table_rows: int) -> str:
    blob = text.lower()
    letters = sum(character.isalnum() for character in text)
    typed = [item for item in facts if item.kind != "text"]
    if letters < 8 and not typed:
        return "photo"

    def has(*words: str) -> bool:
        return any(word in blob for word in words)

    invoice = 4 if has("invoice", "amount due", "bill to", "remit to", "purchase order") else 0
    statement = 4 if has("statement", "previous balance", "minimum payment", "account summary", "new balance") else 0
    label = 4 if has("nutrition", "ingredients", "serving size", "daily value", "% dv") else 0
    measure_labels = {norm_label(item.label) for item in facts if item.kind == "measure"}
    if {"calories", "protein"} & measure_labels or "sodium" in measure_labels or "total fat" in measure_labels:
        label = max(label, 4)
    emails = sum(item.kind == "email" for item in facts)
    phones = sum(item.kind == "phone" for item in facts)
    card = 0
    if emails and phones and letters < 700:
        card = 5
    elif emails and letters < 320 and invoice == 0:
        card = 2
    receipt = 0
    if has("subtotal", "cashier", "change due", "receipt", "visa", "mastercard", "amex", "tender"):
        receipt += 3
    if any(item.kind == "money" and is_total_label(item.label) for item in facts):
        receipt += 2
    if invoice < 4 and statement < 4 and any(item.kind == "money" and is_total_label(item.label) for item in facts):
        receipt += 4
    pairs = sum(item.kind in {"pair", "measure", "date", "money", "ratio", "percent"} for item in facts)
    form = 0
    if pairs >= 3 and has("name", "address", "signature", "date of birth", "dob", "phone", "email"):
        form += 3
    if pairs >= 4:
        form += 2
    table = 3 + min(table_rows, 4) if table_rows >= 2 else 0

    if invoice >= 4:
        return "invoice"
    if statement >= 4:
        return "statement"
    if label >= 4:
        return "label"
    if card >= 4 and receipt < 4:
        return "card"
    if receipt >= 4:
        return "receipt"
    if table >= 3 and table >= form:
        return "table"
    if form >= 3 or card >= 4:
        return "form" if form >= card else "card"
    if typed:
        words = len(text.split())
        return "note" if words >= 25 else "form" if pairs else "note"
    words = len(text.split())
    if words >= 8:
        return "note"
    return "photo"


def _title(lines: list[str], filename: str, kind: str) -> str:
    skip = TOTAL_LABELS | {"subtotal", "tax", "date", "qty", "quantity", "price", "item", "description", "amount"}
    for line in lines:
        letters = sum(character.isalpha() for character in line)
        if letters < 3 or len(line) > 60:
            continue
        if norm_label(line) in skip:
            continue
        if _find_dates(line, date.today()) and _mostly_when(line, _find_dates(line, date.today()), _find_times(line)):
            continue
        if _currency_amounts(line) and not re.search(r"[A-Za-z]{3,}", re.sub(r"[$€£]\s*\d[\d.,]*", " ", line)):
            continue
        return _clip(line, 80)
    fallback = _filename_title(filename)
    if fallback:
        return fallback
    if kind == "photo":
        return "Picture"
    return "Picture"


def _filename_title(filename: str) -> str | None:
    stem = filename.rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
    if "." in stem:
        stem = stem.rsplit(".", 1)[0]
    stem = re.sub(r"[_\-]+", " ", stem)
    stem = re.sub(r"\s+", " ", stem).strip()
    if not stem or len(stem) > 80:
        return None
    if re.fullmatch(r"(img|image|photo|picture|scan)(?:\s+\d+)?", stem, re.I):
        return None
    if not any(character.isalpha() for character in stem):
        return None
    return stem


def _choose_when(
    facts: list[ReadFact], exif_when: datetime | None, today: date
) -> tuple[str | None, str | None]:
    noted_on = next((item.value_text for item in facts if item.kind == "date"), None)
    noted_at = next((item.value_text for item in facts if item.kind == "time"), None)
    if noted_on:
        return noted_on, noted_at
    if exif_when is None:
        return None, None
    day = exif_when.date()
    latest = today + timedelta(days=1)
    if date(2015, 1, 1) <= day <= latest:
        return day.isoformat(), f"{exif_when.hour:02d}:{exif_when.minute:02d}"
    return None, None


def _summary(title: str, kind: str, facts: list[ReadFact], raw: str) -> str:
    if kind == "photo" and not raw.strip():
        return "No text found in this picture."
    noun = {
        "receipt": "receipt",
        "invoice": "invoice",
        "statement": "statement",
        "label": "label",
        "form": "form",
        "table": "table",
        "card": "card",
        "note": "note",
        "photo": "picture",
    }[kind]
    typed = [item for item in facts if item.kind != "text"]
    if not typed and not raw.strip():
        return "No text found in this picture."
    if not typed:
        count = sum(item.kind == "text" for item in facts) or len([line for line in raw.splitlines() if line.strip()])
        body = f"{count} line{'s' if count != 1 else ''} of text"
    else:
        body = f"{len(typed)} field{'s' if len(typed) != 1 else ''}"
    total = next((item for item in reversed(typed) if item.kind == "money" and is_total_label(item.label)), None)
    extra = ""
    if total is not None and total.value_number is not None:
        extra = f", total {format_money(total.value_number, total.unit)}"
    if kind == "photo":
        return _clip("No text found in this picture.", 240)
    return _clip(f"{title}. {body}{extra}, read as a {noun}.", 240)


def _trim_number(number: float) -> str:
    if float(number).is_integer():
        return str(int(number))
    text = f"{number:.4f}".rstrip("0").rstrip(".")
    return text
