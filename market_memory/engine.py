"""One exact reporting context per series. Dates are SEC filing dates."""
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from itertools import groupby
import operator
import re

OPERATORS = {"gte": operator.ge, "gt": operator.gt, "lte": operator.le, "lt": operator.lt}
FORMS = {"10-K", "10-K/A", "10-Q", "10-Q/A"}


def day(text):
    if not isinstance(text, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", text):
        raise ValueError("Use a calendar date in YYYY-MM-DD format.")
    return date.fromisoformat(text)


def number(text):
    """Restrict user input to plain decimals and preserve the precision of SEC values."""
    if not isinstance(text, (int, Decimal, str)) or isinstance(text, bool):
        raise ValueError("Expected a decimal value.")
    raw = str(text)
    if isinstance(text, Decimal):
        if not text.is_finite() or abs(text.as_tuple().exponent) > 100:
            raise ValueError("Unsupported SEC value.")
        raw = format(text, "f")
    if len(raw) > 128 or not re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)", raw):
        raise ValueError("Enter a decimal number without commas or currency symbols.")
    return Decimal(raw)


@dataclass(frozen=True)
class Context:
    cik: int
    taxonomy: str
    tag: str
    unit: str
    start: date | None
    end: date

    @property
    def days(self):
        return (self.end - self.start).days + 1 if self.start else None


@dataclass(frozen=True, order=True)
class Observation:
    filed: date
    accn: str
    form: str
    value: Decimal


def collect(documents):
    """Group Company Concept records. Never join on the filing's fiscal year or frame."""
    groups = {}
    metadata = {}
    for doc in documents:
        if not re.fullmatch(r"[0-9]{1,10}", str(doc["cik"])) or int(doc["cik"]) == 0:
            raise ValueError("Invalid issuer CIK.")
        cik = int(doc["cik"])
        for unit, rows in doc["units"].items():
            for row in rows:
                form = row["form"]
                if form not in FORMS:
                    continue
                start = day(row["start"]) if "start" in row else None
                end, filed = day(row["end"]), day(row["filed"])
                if (start and start > end) or end > filed or filed == date.max:
                    raise ValueError("Invalid reporting period or filing date.")
                accn = row["accn"]
                if not re.fullmatch(r"[0-9]{10}-[0-9]{2}-[0-9]{6}", accn):
                    raise ValueError("Invalid SEC accession.")
                if metadata.setdefault((cik, accn), (form, filed)) != (form, filed):
                    raise ValueError("Conflicting form or date for one accession.")
                key = Context(cik, doc["taxonomy"], doc["tag"], unit, start, end)
                entry = Observation(filed, accn, form, number(row["val"]))
                groups.setdefault(key, set()).add(entry)
    return {key: sorted(values) for key, values in groups.items()}


def audit(series, cutoff, op, threshold):
    """Return both endpoints and every intermediate day, even a temporary change."""
    cutoff = day(cutoff)
    if op not in OPERATORS:
        raise ValueError("Unknown comparison.")
    limit = number(threshold)
    timeline = []
    before = None
    for filed, batch in groupby(sorted(set(series)), key=lambda row: row.filed):
        rows = list(batch)
        values = {row.value for row in rows}
        value = values.pop() if len(values) == 1 else None
        passed = OPERATORS[op](value, limit) if value is not None else None
        previous = timeline[-1] if timeline else None
        changed = None
        if previous and previous["passed"] is not None and passed is not None:
            changed = previous["passed"] != passed
        event = {
            "filed": filed.isoformat(),
            "eligible": (filed + timedelta(days=1)).isoformat(),
            "included": filed < cutoff,
            "value": format(value, "f") if value is not None else None,
            "passed": passed,
            "flip": changed,
            "sources": [
                {"accn": row.accn, "form": row.form, "value": format(row.value, "f")}
                for row in rows
            ],
        }
        timeline.append(event)
        if event["included"]:
            before = event

    latest = timeline[-1] if timeline else None
    if not latest:
        status = "empty"
    elif not before:
        status = "missing"
    elif before["value"] is None or latest["value"] is None:
        status = "ambiguous"
    elif before is latest:
        status = "no_later"
    elif before["passed"] != latest["passed"]:
        status = "flipped"
    elif Decimal(before["value"]) != Decimal(latest["value"]):
        status = "changed"
    else:
        status = "same"
    return {"before": before, "latest": latest, "status": status, "timeline": timeline}
