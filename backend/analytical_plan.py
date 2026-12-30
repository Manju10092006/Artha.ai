"""Small, closed analytics algebra. Every input path uses the same validator."""

from collections import defaultdict
from datetime import date
from decimal import Decimal, localcontext
import re
from statistics import median, quantiles
from time import monotonic


OPS = dict(count="Row count", distinct="Distinct", mean="Average", outliers="Outliers in",
           median="Median", sum="Total", min="Minimum", max="Maximum")
PLAN_KEYS = {"op", "measure", "group", "grain", "sort", "limit", "filters"}
FILTER_KEYS = {"op", "column", "value"}


_NUMBER = re.compile(
    r"([+-]?)([$₹€£]?)([+-]?)"
    r"((?:(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]*)?|\.[0-9]+)(?:[Ee][+-]?[0-9]{1,2})?)(%?)"
)


def number(value):
    """Keep at most 15 significant digits and 10 fractional places per cell."""
    if len(value) > 48:
        return
    if value.isascii() and value.isdigit() and len(value) <= 15:
        return int(value), ""
    match = _NUMBER.fullmatch(value)
    if not match:
        return
    first, currency, second, digits, percent = match.groups()
    if (currency and percent) or (second and (first or not currency)):
        return
    val = Decimal((first or second) + digits.replace(",", ""))
    if len(val.as_tuple().digits) > 15 or val.adjusted() > 14 or val.as_tuple().exponent < -10:
        return
    return val, currency or percent


def _check_filter(fields, item):
    if not isinstance(item, dict) or item.keys() - FILTER_KEYS:
        raise ValueError("Use a column, comparison and value in each filter.")
    name, op, value = item.get("column"), item.get("op"), item.get("value", "")
    if not isinstance(name, str) or name not in fields:
        raise ValueError("Choose a filter column from this dataset.")
    if op not in ("eq", "ne", "gt", "lt", "contains", "missing"):
        raise ValueError("Choose a supported comparison.")
    if not isinstance(value, str) or len(value) > 256 or (op != "missing" and not value.strip()):
        raise ValueError("Enter a filter value up to 256 characters.")
    if op in ("gt", "lt") and fields[name].role not in ("measure", "date"):
        raise ValueError("Use greater or less than with a measure or date.")
    return dict(column=name, op=op, value=value.strip() if op != "missing" else "")


def validate(fields, plan):
    if not isinstance(plan, dict) or plan.keys() - PLAN_KEYS:
        raise ValueError("Use only fields from the analysis builder.")
    op, measure, group = plan.get("op"), plan.get("measure"), plan.get("group")
    if not isinstance(op, str) or op not in OPS:
        raise ValueError("Choose a supported aggregation.")
    for name in (measure, group):
        if name is not None and (not isinstance(name, str) or name not in fields):
            raise ValueError("Choose columns from the current dataset.")
    if op == "count" and measure is not None:
        raise ValueError("Count rows without a measure or count distinct values.")
    if op != "count" and measure is None:
        raise ValueError("Which column should I calculate?")
    if op not in ("distinct", "count") and fields[measure].role != "measure":
        raise ValueError("Use a numeric measure. Check mixed values, units and the column role.")
    if measure and measure == group:
        raise ValueError("Choose a different column to group by.")
    is_time = group and fields[group].role == "date"
    grain = plan.get("grain", "month" if is_time and fields[group].distinct > 31 else "day")
    sort = plan.get("sort", "natural" if is_time else "desc")
    if grain not in ("day", "month", "year") or sort not in ("asc", "desc", "natural"):
        raise ValueError("Use a supported time interval and sort order.")
    limit = plan.get("limit", 12)
    if type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError("Show between 1 and 100 groups.")
    filters = plan.get("filters", [])
    if not isinstance(filters, list) or len(filters) > 4:
        raise ValueError("Use up to four filters.")
    return dict(op=op, measure=measure, group=group, grain=grain, sort=sort, limit=limit,
                filters=[_check_filter(fields, item) for item in filters])


def _predicate(col, rule):
    op, value = rule["op"], rule["value"]
    if op == "ne":
        values, match = _predicate(col, dict(rule,op="eq"))
        return values, lambda x: x is not None and not match(x)
    if op == "missing":
        return col.values, lambda x: x is None
    if op == "contains":
        key = value.casefold()
        return col.raw, lambda x: x is not None and key in x.casefold()
    if col.role == "measure":
        pair = number(value)
        if not pair or pair[1] not in ("", col.unit):
            raise ValueError("Use a numeric filter in the same unit as the column.")
        key = pair[0]
    elif col.role == "date":
        try:
            key = date.fromisoformat(value).isoformat()
        except ValueError:
            raise ValueError("Enter the date as YYYY-MM-DD.") from None
    else:
        return col.values, lambda x: x == value
    if op == "gt":
        return col.values, lambda x: x is not None and x > key
    if op == "lt":
        return col.values, lambda x: x is not None and x < key
    return col.values, lambda x: x == key


def _outliers(groups, unit):
    """Tukey inner fences with inclusive sample quartiles (R7)."""
    results, fences, tails = [], {}, {}
    skipped = 0
    for key, values in groups.items():
        if len(values) < 8:
            results.append((key, None))
            skipped += len(values)
            continue
        q1, _, q3 = quantiles(map(Decimal, values), method="inclusive")
        spread = Decimal("1.5") * (q3 - q1)
        low, high = q1 - spread, q3 + spread
        below = sum(x < low for x in values)
        above = sum(x > high for x in values)
        results.append((key, below + above))
        tails[key] = (below, above, min(values) if below else None, max(values) if above else None)
        fences[key] = (low, high)
    if not fences:
        raise ValueError("Outlier screening needs at least 8 nonblank measurements in a group.")
    notes = [
        "Each group uses inclusive quartiles. Values below Q1 − 1.5 × IQR or above Q3 + 1.5 × IQR "
        "are flagged for review. They may be valid observations."
    ]
    if len(fences) < len(groups):
        notes.append(f"Skipped {len(groups) - len(fences)} groups below 8 measurements. A dash means insufficient data.")
    if len(fences) <= 5:
        for key, (low, high) in fences.items():
            notes.append(f"{key} · lower fence {_fmt(low, unit)}, upper fence {_fmt(high, unit)}.")
            below, above, lowest, highest = tails[key]
            notes.append(f"{key}: {below:,} below the lower fence; {above:,} above the upper fence.")
            if below:
                notes.append(f"{key}: lowest flagged value {_fmt(lowest, unit)}.")
            if above:
                notes.append(f"{key}: highest flagged value {_fmt(highest, unit)}.")
    if any(low == high for low, high in fences.values()):
        notes.append("Where the IQR is zero, every value different from the common quartile is flagged.")
    return results, notes, skipped


def _aggregate(op, values):
    if op == "count":
        return len(values)
    if op == "distinct":
        return len(set(values))
    if not values:
        return None
    # Bounded cells have at most 15 significant digits and 10 fractional
    # places; 100,000 rows can need up to 30 digits before cancellation.
    # A private 40-digit context also leaves guard digits for means.
    with localcontext() as ctx:
        ctx.prec = 40
        if op == "mean":
            return Decimal(sum(values)) / len(values)
        return {"sum": sum, "min": min, "max": max, "median": median}[op](values)


def _fmt(value, unit):
    if value is None:
        return "no value"
    # Keep small, nonzero results visible even when rounding for narrative text.
    digits = f"{value:,.4f}".rstrip("0").rstrip(".")
    if value and abs(value) < 0.0001:
        digits = f"{value:.4e}"
    return f"{digits}%" if unit == "%" else f"{unit}{digits}"


def _time_key(label, grain):
    if grain == "year":
        return int(label)
    if grain == "month":
        return int(label[:4]) * 12 + int(label[5:])
    return date.fromisoformat(label).toordinal()


def _summarize(points, title, unit, group):
    if not group:
        return f"{title} is {_fmt(points[0][1], unit)}."
    available = [(k, v) for k, v in points if v is not None]
    if not available:
        return "No nonblank values in the displayed groups."
    low, high = min(available, key=lambda p: p[1]), max(available, key=lambda p: p[1])
    if len(available) == 1:
        return f"{high[0]} · {_fmt(high[1], unit)}."
    if low[1] == high[1]:
        return f"All {len(available)} displayed groups with values have {_fmt(high[1], unit)}."
    return (f"Among the displayed groups, {high[0]} has the highest value "
            f"({_fmt(high[1], unit)}) and {low[0]} the lowest ({_fmt(low[1], unit)}).")


def execute(fields, plan, size):
    deadline = monotonic() + 3
    op, grain, order = plan["op"], plan["grain"], plan["sort"]
    metric, group = fields.get(plan["measure"]), fields.get(plan["group"])
    is_time = group and group.role == "date"
    unit = metric.unit if metric and op not in ("distinct", "outliers") else ""
    title = OPS[op] + (f" {metric.name}" if metric else "")
    calc = "COUNT(rows)" if not metric else f"{op.upper()}({metric.name})"
    if group:
        title += f" by {group.name}" + (f" · {grain}" if is_time else "")
        calc += f" grouped by {group.name}" + (f" ({grain})" if is_time else "")

    indices = range(size)
    for rule in plan["filters"]:
        col = fields[rule["column"]]
        values, predicate = _predicate(col, rule)
        indices = [i for i in indices if predicate(values[i])]
        comparison = {"ne": "!=", "eq": "=", "gt": ">", "lt": "<", "contains": "contains", "missing": "is blank"}
        calc += f" · {col.name} {comparison[rule['op']]} {rule['value']}".rstrip()
    matched, ungrouped, used = len(indices), 0, 0
    if not matched:
        raise ValueError("No rows match these filters. Try another value.")
    first_date = last_date = None
    groups = defaultdict(list)
    width = {"year": 4, "month": 7, "day": 10}[grain]
    for i in indices:
        if i % 2048 == 0 and monotonic() > deadline:
            raise ValueError("Calculation timed out. Try a smaller dataset.")
        key = group.values[i] if group else title
        if key is None:
            ungrouped += 1
            continue
        if is_time:
            if first_date is None or key < first_date:
                first_date = key
            if last_date is None or key > last_date:
                last_date = key
            key = key[:width]
        bucket = groups[key]
        value = metric.values[i] if metric else 1
        if value is not None:
            bucket.append(value)
            used += 1
    if not groups or (not used and op != "distinct"):
        raise ValueError("No usable values remain. Check blank fields and filters.")

    blank = matched - used - ungrouped
    notes = []
    if op == "outliers":
        results, notes, skipped = _outliers(groups, metric.unit)
        used -= skipped
    else:
        results = [(k, _aggregate(op, values)) for k, values in groups.items()]
    if monotonic() > deadline:
        raise ValueError("Calculation timed out. Try a smaller dataset.")
    results.sort(key=lambda p: p[0])
    if order != "natural":
        results.sort(key=lambda p: (p[1] is None, (p[1] or 0) * (-1 if order == "desc" else 1)))
    visible = results[:plan["limit"]]
    if len(visible) < len(groups):
        notes.append(f"Showing {len(visible)} of {len(groups):,} groups. Row counts cover all groups.")
        if order != "natural" and visible[-1][1] is not None and visible[-1][1] == results[len(visible)][1]:
            notes.append("Ties at the cutoff are broken by the grouping label.")
    if ungrouped:
        notes.append(f"Excluded {ungrouped:,} rows with a blank grouping field.")
    if blank:
        notes.append(f"Excluded {blank:,} blank measurement values.")
    if op == "mean":
        notes.append("Arithmetic mean, equally weighted across nonblank observations.")
    if unit == "%":
        notes.append("Values use percentage points. No conversion or weighting was applied.")

    chart = "bar" if group else "number"
    if is_time:
        notes.append(f"Dates in matching rows run from {first_date} to {last_date}. "
                     "Calendar periods may be incomplete.")
        if order == "natural" and len(visible) > 1 and all(v is not None for _, v in visible):
            intervals = [_time_key(k, grain) for k, _ in visible]
            if all(b - a == 1 for a, b in zip(intervals, intervals[1:])):
                chart = "line"
            else:
                notes.append("Missing periods are omitted, never filled with zero.")
    if any(len(str(k)) > 256 for k, _ in visible):
        raise ValueError("These labels are too long. Choose a shorter grouping field.")
    if any(v is not None and abs(v) > 2**53 - 1 for _, v in visible):
        raise ValueError("Result exceeds the safe display range. Filter or rescale the values.")
    points = [dict(label=str(k), value=float(v) if v is not None else None) for k, v in visible]
    answer = _summarize(visible, title, unit, group)
    if op == "outliers" and not group:
        answer = f"{visible[0][1]:,} of {used:,} measurements fall outside the IQR fences."
    coverage = None
    if is_time and grain in {"month", "year"} and any(k == last_date[:width] for k, _ in visible):
        from calendar import monthrange
        end = date.fromisoformat(last_date)
        incomplete = end.day < monthrange(end.year, end.month)[1] or (grain == "year" and end.month < 12)
        if incomplete:
            coverage = dict(grain=grain, last=last_date)
            # A short final period can look like a decline in a total.
            # Keep its observed value in the chart, outside the ranking.
            prior = [(k, v) for k, v in visible if k != last_date[:width] and v is not None]
            if prior:
                answer = (_summarize(prior, title, unit, group)
                          + f" This comparison excludes {last_date[:width]}, a partial {grain}.")
            notes.insert(0, f"Partial {grain} · {last_date[:width]} ends on {last_date}. "
                         "Use caution when comparing it with full periods.")
    return dict(title=title, answer=answer, calculation=calc,
                plan=plan, points=points, matched=matched, used=used, chart=chart, notes=notes, partial=coverage)
