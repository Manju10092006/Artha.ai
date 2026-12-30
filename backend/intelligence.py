"""Bounded, owner-resolved analytical tools used by Lens and the executive views."""

from collections import defaultdict
from datetime import date
from statistics import median
from functools import lru_cache
from copy import deepcopy
from backend.analysis import _PublicSample, sample
from math import sqrt
from statistics import stdev, mean
from backend.analytical_plan import validate, _predicate, _fmt, _aggregate
from backend.question import _preferred


def scope(data, filters):
    plan = validate(data._fields, {"op": "count", "filters": filters})
    checks = [_predicate(data._fields[r["column"]], r) for r in plan["filters"]]
    rows = [i for i in range(len(data._rows)) if all(test(values[i]) for values, test in checks)]
    if not rows:
        raise ValueError("No records match these filters.")
    return rows


def measure(data, name):
    metric = data._fields.get(name)
    if not metric or metric.role != "measure":
        raise ValueError("Choose a numeric measure from this dataset.")
    return metric


@lru_cache(maxsize=1)
def _public_overview():
    return _brief(sample(), [], None)


def brief(data, filters, focus=None):
    if isinstance(data, _PublicSample) and not filters and not focus:
        return deepcopy(_public_overview())
    return _brief(data, filters, focus)


def _brief(data, filters, focus=None):
    profile = data.profile()
    default = profile["defaultPlan"]
    columns = list(data._fields.values())
    measures = [c for c in columns if c.role == "measure"]
    if focus:
        measure(data, focus)
    measures.sort(key=lambda c: c.name != (focus or default["measure"]))
    groups = [c for c in columns if c.role == "category" and c.distinct > 1]
    groups.sort(key=lambda c: (c.name != default["group"], c.distinct > 12, c.distinct))
    rows = scope(data, filters)
    metrics, charts, findings, warnings = [], [], [], []
    seen = set()

    def compute(plan, target):
        try:
            result = data.analyze(plan={**plan, "filters": filters})
            target.append(result)
            return result
        except ValueError as exc:
            warnings.append(f"{plan.get('measure') or 'Count'} · {exc}")

    compute({"op": "count"}, metrics)
    for c in measures[:3]:
        compute({"op": _preferred(c), "measure": c.name}, metrics)
    primary = measures[0] if measures else None
    candidates = []
    if not focus:
        candidates.append(default)
    for c in measures[:3] or [None]:
        plan = {"measure": c.name, "op": _preferred(c)} if c else {"op": "count"}
        if c is primary:
            for d in [f for f in columns if f.role == "date"][:1]:
                candidates.append(
                    dict(
                        plan,
                        group=d.name,
                        grain=default.get("grain", "month")
                        if default.get("group") == d.name
                        else "month",
                        limit=100,
                    )
                )
        for g in groups[:3]:
            candidates.append(dict(plan, group=g.name, limit=8))
    for candidate in candidates:
        key = candidate.get("measure"), candidate.get("group")
        if key in seen or not key[1]:
            continue
        seen.add(key)
        a = compute(candidate, charts)
        if a and a["chart"] == "bar" and a["plan"]["sort"] == "desc":
            valid = [p for p in a["points"] if p["value"] is not None]
            if (
                len(valid) >= 2
                and valid[0]["value"] > valid[1]["value"]
                and not any(f["kind"] == "Comparison" for f in findings)
            ):
                hi, second = valid[:2]
                findings.append(
                    dict(
                        kind="Comparison",
                        result=a,
                        text=(
                            f"{a['title']} · {hi['label']} exceeds {second['label']} by "
                            f"{_fmt(hi['value'] - second['value'], data._fields[a['plan']['measure']].unit if a['plan']['measure'] else '')}. Check group sizes before acting."
                        ),
                    )
                )
        if len(charts) == 3:
            break
    if not charts and primary:
        for op in ("min", "median", "max"):
            compute(dict(measure=primary.name, op=op), charts)
    scanned = 0
    for c in measures:
        if sum(c.values[i] is not None for i in rows) < 8:
            continue
        a = compute(dict(measure=c.name, op="outliers"), [])
        if a:
            scanned += 1
            if a["points"][0]["value"]:
                findings.append(dict(kind="Outlier", result=a, text=c.name + " · " + a["answer"]))
    gaps = [(sum(c.values[i] is None for i in rows), c.name) for c in columns]
    missing = sum(v for v, _ in gaps)
    if missing:
        count, col = max(gaps)
        findings.append(
            dict(
                kind="Opportunity",
                text=f"Recover missing values in {col}. {count:,} of {len(rows):,} rows are blank.",
                column=col,
            )
        )
    return dict(
        charts=charts,
        metrics=metrics,
        findings=findings,
        scanned=scanned,
        warnings=warnings[:6],
        missing=missing,
        cells=len(columns) * len(rows),
        rows=len(rows),
        filters=filters,
        duplicates=len(rows) - len({data._rows[i] for i in rows}),
    )


def scenario(data, name, percent, filters, aggregation):
    c = measure(data, name)
    op = aggregation or _preferred(c)
    baseline = data.analyze(plan=dict(op=op, measure=name, filters=filters))
    start = baseline["points"][0]["value"]
    steps = sorted({max(-100, percent - 10), percent, min(500, percent + 10), 0})

    def change(p):
        projected = start * (1 + p / 100)
        if abs(projected) > 2**53 - 1:
            raise ValueError("Scenario exceeds the safe numeric range.")
        return dict(percent=p, value=projected, delta=projected - start)

    return dict(
        baseline=baseline,
        selected=change(percent),
        sensitivity=[change(p) for p in steps],
        unit=c.unit,
        formula="Baseline × (1 + adjustment / 100)",
        limitation="A proportional change to this measure only. No causal or demand response is inferred. Check feasible bounds and capacity.",
    )


def forecast(data, name, calendar, grain, horizon, filters, aggregation):
    c = measure(data, name)
    d = data._fields.get(calendar)
    if not d or d.role != "date":
        raise ValueError("Choose a date field for a forecast.")
    op = aggregation or _preferred(c)
    groups = defaultdict(list)
    excluded = 0
    for i in scope(data, filters):
        if d.values[i] is None or c.values[i] is None:
            excluded += 1
            continue
        dt = date.fromisoformat(d.values[i])
        k = dt.toordinal() if grain == "day" else 12 * dt.year + dt.month - 1
        groups[k].append(c.values[i])
    keys = sorted(groups)
    if len(keys) < 12 or len(keys) > 5000 or keys[-1] - keys[0] + 1 != len(keys):
        raise ValueError(
            "Need 12–5,000 consecutive observed periods. Check gaps, missing values and the time interval."
        )

    def label(k):
        try:
            if grain == "day":
                return date.fromordinal(k).isoformat()
            return date(k // 12, k % 12 + 1, 1).isoformat()[:7]
        except ValueError:
            raise ValueError("Forecast dates exceed the supported calendar.") from None

    typical = median(len(groups[k]) for k in keys[:-1])
    last_size = len(groups[keys[-1]])
    warning = (
        f"The final period has {last_size} observations compared with a median of {typical:g} previously. "
        "A partial period can distort the forecast. Verify coverage before use."
        if last_size < typical / 2
        else ""
    )
    # Match the ledger's exact integer/Decimal aggregation before converting
    # period totals to floating point for the statistical model.
    totals = [_aggregate("sum" if op == "sum" else "mean", groups[k]) for k in keys]
    if any(abs(x) > 2**53 - 1 for x in totals):
        raise ValueError("Rescale the series before forecasting.")
    values = [float(x) for x in totals]
    # Select on earlier rolling origins. Reserve the final quarter for one-step evaluation.
    cut = len(values) - min(24, len(values) // 4)

    def error(i, drift):
        slope = (values[i - 1] - values[0]) / (i - 1) if drift else 0
        return abs(values[i] - values[i - 1] - slope)

    drift = sum(error(i, True) for i in range(5, cut)) < sum(error(i, False) for i in range(5, cut))
    holdout = range(cut, len(values))
    mae = mean(error(i, drift) for i in holdout)
    benchmark = mean(error(i, False) for i in holdout)
    if mae > benchmark:
        raise ValueError(
            "Withheld forecast. The fitted trend performed worse than the last-value baseline on the chronological holdout."
        )
    changes = [b - a for a, b in zip(values, values[1:])]
    slope = mean(changes) if drift else 0
    sigma = stdev(changes) if drift else sqrt(mean(e * e for e in changes))
    predictions = []
    for h in range(1, horizon + 1):
        center = values[-1] + slope * h
        margin = 1.959964 * sigma * sqrt(h * (1 + h / len(changes) if drift else 1))
        if abs(center) + margin > 2**53 - 1:
            raise ValueError("Rescale the series before forecasting.")
        predictions.append(
            dict(label=label(keys[-1] + h), value=center, low=center - margin, high=center + margin)
        )
    return dict(
        measure=name,
        unit=c.unit,
        calendar=calendar,
        grain=grain,
        aggregation=op,
        excluded=excluded,
        warning=warning,
        periods=len(keys),
        first=label(keys[0]),
        model="Random walk with drift" if drift else "Last observation",
        history=[dict(label=label(k), value=x) for k, x in zip(keys[-60:], values[-60:])],
        forecast=predictions,
        tested=len(holdout),
        mae=mae,
        benchmark=benchmark,
        limitation="Approximate 95% prediction intervals assume independent normal changes and stable variance. No seasonality, causal effects or bounds. Check incomplete edge periods. Zero residual spread can collapse the band and does not imply certainty.",
    )
