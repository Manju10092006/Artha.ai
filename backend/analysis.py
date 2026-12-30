"""Strict CSV ingestion and immutable snapshots used by the workspace API."""

import csv
from copy import deepcopy
from dataclasses import dataclass
from datetime import date, datetime
from functools import lru_cache
from hashlib import sha256
from io import StringIO
from pathlib import Path
import re
from threading import Lock
from types import MappingProxyType

from .analytical_plan import _aggregate, execute, number, validate
from .question import defaults, plan_question


MAX_BYTES = 8 * 1024 * 1024
MAX_ROWS = 100_000
MAX_CELLS = 1_000_000
_IDENTIFIER = re.compile(
    r"(?:^|[\W_])(?:id|identifier|uuid|sku|code|zip|postal|postcode|phone|serial|isbn|ssn)(?:$|[\W_])",
    re.I,
)
_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}(?:[ T][0-9]{2}:[0-9]{2}(?::[0-9]{2}(?:\.[0-9]{1,6})?)?(?:Z|[+-][0-9]{2}:[0-9]{2})?)?")
_LOCAL_DATE = re.compile(r"([0-9]{1,2})([-/])([0-9]{1,2})\2([0-9]{4})")


def _read_csv(raw):
    if not isinstance(raw, bytes) or not 0 < len(raw) <= MAX_BYTES:
        raise ValueError("Choose a non-empty CSV up to 8 MiB.")
    # Filenames are not format evidence: an ASCII PDF can look like a one-column CSV.
    # Do not manufacture rows from PDF objects or pretend OCR/table extraction exists.
    if re.match(rb"%PDF-[0-9]+\.[0-9]+(?:\r\n|\r|\n|$)", raw.removeprefix(b"\xef\xbb\xbf")):
        raise ValueError("PDF import is not supported. Export the verified table as CSV or XLSX.")
    if b"\x00" in raw:
        raise ValueError("Binary data found. Save as UTF-8 CSV.")
    try:
        stream = StringIO(raw.decode("utf-8-sig"), newline="")
    except UnicodeError:
        raise ValueError("Save your CSV as UTF-8 and upload it again.") from None

    def lines():
        for line in stream:
            if len(line) > 16_384:
                raise ValueError("A CSV line exceeds 16,384 characters.")
            yield line

    reader = csv.reader(lines(), strict=True)
    rows = []
    try:
        names = next(reader, [])
        if not 1 <= len(names) <= 100:
            raise ValueError("Provide one header row with 1 to 100 columns.")
        if any(not n.strip() or len(n) > 96 or not n.isprintable() for n in names):
            raise ValueError("Use non-empty printable column names up to 96 characters.")
        if len({n.strip().casefold() for n in names}) != len(names):
            raise ValueError("Duplicate headers found. Give each column a unique name.")
        for row in reader:
            if not row:
                continue
            if len(row) != len(names):
                raise ValueError(f"Check the column count at line {reader.line_num}.")
            if len(rows) >= min(MAX_ROWS, MAX_CELLS // len(names)):
                raise ValueError("Limit the CSV to 100,000 rows and 1,000,000 cells.")
            if any(len(c) > 4096 for c in row) or sum(map(len, row)) > 16_384:
                raise ValueError("Limit cells to 4,096 characters and records to 16,384.")
            rows.append(tuple(row))
    except csv.Error:
        raise ValueError(f"Check CSV quoting and field sizes near line {reader.line_num}.") from None
    if not rows:
        raise ValueError("Add at least one data row under the headers.")
    return names, tuple(rows)


def _parse_dates(values):
    """Infer a single date convention across every nonblank cell or decline."""
    if not values:
        return
    try:
        if all(_DATE.fullmatch(v) for v in values):
            return {v: datetime.fromisoformat(v).date().isoformat() for v in values}
        parts = {}
        day_first = month_first = False
        for v in values:
            match = _LOCAL_DATE.fullmatch(v)
            if not match:
                return
            a, b, year = map(int, match.group(1, 3, 4))
            day_first |= a > 12
            month_first |= b > 12
            parts[v] = a, b, year
        if day_first == month_first:
            return
        return {
            v: date(y, b, a).isoformat() if day_first else date(y, a, b).isoformat()
            for v, (a, b, y) in parts.items()
        }
    except ValueError:
        return


def _parse_numbers(values):
    result, unit = {}, None
    for v in values:
        pair = number(v)
        if not pair or (unit is not None and pair[1] != unit):
            return None, ""
        result[v], unit = pair
    return result or None, unit or ""


@dataclass(frozen=True)
class Column:
    name: str
    role: str
    raw: tuple
    values: tuple
    unit: str
    distinct: int

    def info(self):
        examples = []
        for v in self.raw:
            if v and v not in examples:
                examples.append(v)
                if len(examples) == 3:
                    break
        profile = dict(name=self.name, role=self.role, missing=self.values.count(None),
                       distinct=self.distinct, examples=[v[:96] for v in examples])
        if self.role == "measure":
            present = [v for v in self.values if v is not None]
            profile.update(min=float(min(present)), max=float(max(present)),
                           mean=float(_aggregate("mean", present)), unit=self.unit)
        return profile


def _build_column(name, raw, role):
    stripped = tuple(v.strip() or None for v in raw)
    unique = set(stripped) - {None}
    unit = ""
    parsed = None
    if role is None:
        separated = re.sub(r"(?<=[a-z])(?=[A-Z])", "_", name)
        if _IDENTIFIER.search(separated) or re.fullmatch(r"\s*(?:s|sr)\s*\.?\s*no\.?\s*", name, re.I) or any(re.fullmatch(r"0[0-9]+", v) for v in unique):
            role = "identifier"
    if role in (None, "date"):
        parsed = _parse_dates(unique)
        if parsed:
            role = "date"
        elif role == "date":
            raise ValueError("Use valid unambiguous dates before setting this date role.")
    if role is None and name.casefold().strip() in {"year", "month", "quarter", "day"}:
        role = "category"
    if role in (None, "measure"):
        parsed, unit = _parse_numbers(unique)
        if parsed:
            role = "measure"
        elif role == "measure":
            raise ValueError("Use consistent numbers with the same unit for this measure.")
    if role is None:
        role = "category" if unique and len(unique) <= 250 and max(map(len, unique)) <= 96 else "text"
    if role not in ("identifier", "category", "measure", "text", "date"):
        raise ValueError("Choose a supported field role.")
    typed = tuple(parsed.get(v) for v in stripped) if parsed else stripped
    return Column(name, role, stripped, typed, unit, len(set(typed) - {None}))


@dataclass(frozen=True)
class Dataset:
    _rows: tuple
    _fields: MappingProxyType
    _profile: dict

    def profile(self):
        return deepcopy(self._profile)

    def preview(self, offset=0, limit=25, search="", missing=None):
        if type(offset) is not int or offset < 0 or type(limit) is not int or not 1 <= limit <= 100:
            raise ValueError("Use a nonnegative offset and a page size from 1 to 100.")
        if not isinstance(search, str) or len(search) > 128:
            raise ValueError("Search with at most 128 characters.")
        if missing is not None and (not isinstance(missing, str) or missing not in self._fields):
            raise ValueError("Choose an existing column to check for blanks.")
        key = search.strip().casefold()
        if not key and missing is None:
            return dict(rows=list(map(list, self._rows[offset:offset + limit])), total=len(self._rows))
        selected, count = [], 0
        blanks = self._fields[missing].values if missing is not None else None
        for i, row in enumerate(self._rows):
            if blanks is not None and blanks[i] is not None:
                continue
            if key and not any(key in v.casefold() for v in row):
                continue
            if offset <= count < offset + limit:
                selected.append(list(row))
            count += 1
        return dict(rows=selected, total=count)

    def analyze(self, question=None, plan=None, previous=None):
        if question is not None:
            if plan is not None:
                raise ValueError("Supply either a question or a plan.")
            context = validate(self._fields, previous) if previous is not None else None
            plan = plan_question(self._fields, question, context)
        elif plan is None:
            plan = self._profile["defaultPlan"]
        return self._run(validate(self._fields, plan))

    def _run(self, plan):
        return execute(self._fields, plan, len(self._rows))


def parse(raw: bytes, roles=None) -> Dataset:
    names, rows = _read_csv(raw)
    roles = {} if roles is None else roles
    if not isinstance(roles, dict) or not roles.keys() <= set(names) or None in roles.values():
        raise ValueError("Choose roles for existing columns.")
    fields = {name: _build_column(name, (row[i] for row in rows), roles.get(name))
              for i, name in enumerate(names)}
    plan, suggestions = defaults(fields)
    profile = dict(rows=len(rows), duplicates=len(rows) - len(set(rows)),
                   columns=[col.info() for col in fields.values()],
                   suggestions=suggestions, defaultPlan=validate(fields, plan))
    return Dataset(rows, MappingProxyType(fields), profile)


_sample_lock = Lock()
_result_lock = Lock()


class _PublicSample(Dataset):
    def _run(self, plan):
        if plan["filters"]:
            return super()._run(plan)
        # Only validated enums, sample column names and the bounded result size.
        # Serialize misses across requests and return a fresh response tree.
        with _result_lock:
            return deepcopy(_sample_result(plan["op"], plan["measure"], plan["group"],
                                           plan["grain"], plan["sort"], plan["limit"]))


@lru_cache(maxsize=64)
def _sample_result(op, measure, group, grain, sort, limit):
    return Dataset._run(sample(), dict(op=op, measure=measure, group=group, grain=grain,
                                       sort=sort, limit=limit, filters=[]))


@lru_cache(maxsize=1)
def _load_sample():
    # Only this checked-in snapshot has a known browser export trailer.
    raw = (Path(__file__).resolve().parents[1] / "data" / "marketing_data.csv").read_bytes()
    raw = raw.replace(b"\r\n", b"\n")
    if sha256(raw).hexdigest() == "daa75aef324d1d46387aba90e6ffc2572626da5f603a984cba5c817c4e2f77d3":
        raw = raw.partition(b"</pre>")[0]
    data = parse(raw)
    return _PublicSample(data._rows, data._fields, data._profile)


def sample() -> Dataset:
    with _sample_lock:
        return _load_sample()
