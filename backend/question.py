"""Schema-dependent defaults and a deliberately narrow conversational grammar."""

import re

_AVERAGE = {"rate", "score", "temperature", "attendance", "ratio", "index", "roi",
            "percent", "percentage", "price", "age", "duration", "rating", "speed"}
_ADDITIVE = ("revenue", "sales", "units", "quantity", "stock", "amount", "profit",
             "income", "cost", "distance", "orders", "clicks", "impressions", "hours")
_OPERATIONS = {
    "outliers": "outliers",
    "sum": "sum", "total": "sum", "average": "mean", "avg": "mean", "mean": "mean",
    "minimum": "min", "min": "min", "lowest": "min", "maximum": "max", "max": "max",
    "highest": "max", "median": "median", "unique": "distinct", "distinct": "distinct",
}
_GRAINS = {"monthly": "month", "daily": "day", "yearly": "year", "annual": "year"}
_HELP = "Try “count rows”, a suggested question, or an aggregation like “average [measure] by [field]”."


def _alias(name):
    words = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", name)
    return " ".join(words.casefold().replace("_", " ").split())


def _preferred(metric):
    words = set(_alias(metric.name).split())
    if metric.unit == "%" or words & _AVERAGE:
        return "mean"
    return "sum" if words.intersection(_ADDITIVE) else "mean"


def _display(name):
    plain = name.replace("_", " ")
    if re.fullmatch(r"[\w]+(?: [\w]+)*", plain) and not re.search(
        r"\b(by|where|and|for|month|day|year|over|time|rows|row|top|bottom)\b", plain, re.I
    ):
        return plain
    return '"' + name.replace('"', '""') + '"'


def defaults(fields):
    measures = [c for c in fields.values() if c.role == "measure"]
    categories = [c for c in fields.values() if c.role == "category" and c.distinct
                  and all(v is None or len(v) <= 256 for v in c.values)]
    dates = [c for c in fields.values() if c.role == "date"]
    measures.sort(key=lambda c: _ADDITIVE.index(_alias(c.name))
                  if _alias(c.name) in _ADDITIVE else len(_ADDITIVE))
    categories.sort(key=lambda c: (c.distinct < 2, _alias(c.name) in {"name", "student", "customer"},
                                   c.distinct > 12, c.distinct > 5))
    metric = measures[0] if measures else None
    category = categories[0] if categories else None
    group, grain, limit = category, "day", 12
    if dates:
        timestamp = dates[0]
        months = {v[:7] for v in timestamp.values if v}
        if len(months) >= 3 or not category:
            group = timestamp
            grain = "year" if len(months) > 36 else "month" if len(months) > 1 else "day"
            periods = {"year": len({m[:4] for m in months}), "month": len(months), "day": group.distinct}
            limit = max(12, min(100, periods[grain]))
    if group and metric and not any(g is not None and m is not None
                                    for g, m in zip(group.values, metric.values)):
        group, grain, limit = None, "day", 12
    op = _preferred(metric) if metric else "count"
    if op == "sum" and sum(abs(x) for x in metric.values if x is not None) > 2**53 - 1:
        op = "mean"
    plan = dict(op=op, measure=metric.name if metric else None, group=group.name if group else None,
                grain=grain, limit=limit)
    suggestions = []
    for m in measures[:2]:
        label = "Total" if _preferred(m) == "sum" and sum(
            abs(x) for x in m.values if x is not None) <= 2**53 - 1 else "Average"
        if category and any(g is not None and v is not None for g, v in zip(category.values, m.values)):
            if m is metric and category is group and category.distinct > 1:
                suggestions.append(
                    f"Which {_display(category.name)} has the highest {label.lower()} {_display(m.name)}?"
                )
            else:
                suggestions.append(f"{label} {_display(m.name)} by {_display(category.name)}")
        else:
            suggestions.append(f"{label} {_display(m.name)}")
    if metric:
        suggestions.append(f"Median {_display(metric.name)}")
        if len(metric.values) - metric.values.count(None) >= 8:
            suggestions.append(f"Outliers in {_display(metric.name)}")
    for c in fields.values():
        if None in c.values:
            suggestions.append(f"Count rows where {_display(c.name)} is missing")
            break
    for c in categories[:2]:
        suggestions.append(f"Count rows by {_display(c.name)}")
    if dates:
        suggestions.append(f"Count rows by month of {_display(dates[0].name)}")
    for c in fields.values():
        if c.distinct:
            suggestions.append(f"Count distinct {_display(c.name)}")
            break
    suggestions.append("How many rows?")
    # Preserve literal headers that would otherwise collide with grammar or aliases.
    valid = []
    for prompt in suggestions:
        try:
            plan_question(fields, prompt, None)
            valid.append(prompt)
            if len(valid) == 5:
                break
        except ValueError:
            continue
    return plan, valid


def _resolve(fields, text):
    if text.startswith('"') and text.endswith('"'):
        exact = text[1:-1].replace('""', '"')
        if exact in fields:
            return exact
    key = _alias(text)
    matches = [name for name in fields if _alias(name) == key]
    if not matches:
        matches = [name for name in fields if _alias(name) + "s" == key
                   or (_alias(name).endswith("y") and _alias(name)[:-1] + "ies" == key)]
    if len(matches) != 1:
        raise ValueError("I couldn't match a single column. Use an exact name from the schema.")
    return matches[0]


def _date_field(fields):
    matches = [c.name for c in fields.values() if c.role == "date"]
    if len(matches) != 1:
        raise ValueError("This needs a single date column. Choose a date field in the builder.")
    return matches[0]


def _filter(fields, clause):
    empty = re.fullmatch(r"(.+?)\s+is\s+(?:missing|blank|empty)", clause, re.I)
    if empty:
        return dict(column=_resolve(fields, empty[1]), op="missing", value="")
    match = re.fullmatch(
        r"(.+?)\s*(=|>|<|\s(?:is|equals|contains|above|below|greater than|less than)\s)\s*(.+)",
        clause, re.I)
    if not match or re.search(r"\s(?:and|or)\s|[<>=]", match[3], re.I):
        raise ValueError("Use one condition like “where [field] = [value]” or add filters in the builder.")
    op = {"=": "eq", "is": "eq", "equals": "eq", ">": "gt", "above": "gt", "greater than": "gt",
          "<": "lt", "below": "lt", "less than": "lt", "contains": "contains"}.get(match[2].strip().lower())
    if not op:
        raise ValueError("Use an exact comparison operator.")
    value = match[3].strip('"')
    column = _resolve(fields, match[1].strip())
    if op == "eq" and fields[column].role == "category":
        matches = {v for v in fields[column].values if v and v.casefold() == value.casefold()}
        if len(matches) == 1:
            value = matches.pop()
    return dict(column=column, op=op, value=value)


def _metric(fields, text):
    outliers = re.fullmatch(r"(?:(?:how many|count) )?outliers (?:in|for) (.+)", text, re.I)
    if outliers:
        return dict(op="outliers", measure=_resolve(fields, outliers[1]))
    if re.fullmatch(r"(?:how many|(?:total )?(?:count|number)(?: of)?)?\s*(?:rows?|records?|entries)", text, re.I):
        return dict(op="count")
    text = re.sub(r"^(?:how many|count|number of)\s+(?=(?:distinct|unique)\s)", "", text, flags=re.I)
    first, _, rest = text.partition(" ")
    op = _OPERATIONS.get(first.lower())
    if op:
        rest = re.sub(r"^of\s+", "", rest, flags=re.I)
        name = _resolve(fields, rest)
    else:
        name = _resolve(fields, text)
        if fields[name].role != "measure":
            raise ValueError("Choose a numeric measure, count rows or count distinct values.")
        op = _preferred(fields[name])
    return dict(op=op, measure=name)


def _group(fields, text):
    if any(_alias(key) == _alias(text) for key in fields):
        return dict(group=_resolve(fields, text))
    if text.lower() in ("day", "month", "year", "time"):
        return dict(group=_date_field(fields), grain="month" if text.lower() == "time" else text.lower())
    grain = re.fullmatch(r"(day|month|year) of (.+)", text, re.I)
    if grain:
        name = _resolve(fields, grain[2])
        if fields[name].role != "date":
            raise ValueError("Time intervals require a date field.")
        return dict(group=name, grain=grain[1].lower())
    return dict(group=_resolve(fields, text))



def _split_unquoted(pattern, text):
    """Split grammar separators only outside double-quoted literal headers."""
    if text.count('"') % 2:
        raise ValueError("Close quoted column names with a double quote.")
    # CSV-style doubled quotes preserve parity; at most 512 input characters.
    return re.split(pattern + r'(?=(?:[^"]*"[^"]*")*[^"]*$)', text, flags=re.I)


def plan_question(fields, question, previous):
    if not isinstance(question, str) or not question.strip() or len(question) > 512:
        raise ValueError("Ask a question up to 512 characters.")
    q = " ".join(question.strip().rstrip("?").split())
    if not q:
        raise ValueError(_HELP)
    q = re.sub(r"^(?:please )?(?:show me|show|calculate|what is|what's|give me|find|compare|plot|graph)"
               r" (?:the )?", "", q, flags=re.I)
    q = re.sub(r"^(?:now |and )", "", q, flags=re.I)
    conditions = _split_unquoted(r"\s+where\s+", " " + q)
    if len(conditions) > 2:
        raise ValueError("Use one where clause.")
    q = conditions[0].strip()
    rule = _filter(fields, conditions[1]) if len(conditions) == 2 else None
    q = re.sub(r"^(?:break (?:it |that )?down |group |split |what about |how about )(?=by )", "", q, flags=re.I)
    followup = not q or q.lower().startswith("by ") or q.lower() in _OPERATIONS
    rank = re.fullmatch(r"(top|bottom) ([0-9]{1,3})(?: (.+))?", q, re.I)
    if followup or (rank and not rank[3]):
        if not previous:
            raise ValueError("Specify an analysis before asking a follow-up.")
        plan = dict(previous)
        if q.lower().startswith("by "):
            plan.pop("grain", None)
            plan.pop("sort", None)
            plan.update(_group(fields, q[3:]))
        elif rank:
            if not plan.get("group"):
                raise ValueError("Group by a column before ranking.")
            plan.update(sort="desc" if rank[1].lower() == "top" else "asc", limit=int(rank[2]))
        elif q:
            plan["op"] = _OPERATIONS[q.lower()]
    else:
        winner = re.fullmatch(r"which (.+?) (?:has|had) (?:the )?(highest|lowest|most|least) (.+)", q, re.I)
        if winner:
            order = "desc" if winner[2].lower() in ("highest", "most") else "asc"
            plan = dict(**_metric(fields, winner[3]), **_group(fields, winner[1]), sort=order, limit=1)
        elif rank:
            parts = _split_unquoted(r" by ", rank[3])
            if len(parts) != 2:
                raise ValueError("Use top N [groups] by [measure].")
            plan = dict(**_metric(fields, parts[1]), **_group(fields, parts[0]),
                        sort="desc" if rank[1].lower() == "top" else "asc", limit=int(rank[2]))
        else:
            q = re.sub(r"^how many (rows|records) (?:are there|do we have)$", r"count \1", q, flags=re.I)
            q = re.sub(r" over time$", " by month", q, flags=re.I)
            interval = re.fullmatch(r"(monthly|daily|yearly|annual) (.+)", q, re.I)
            if interval:
                q = f"{interval[2]} by {_GRAINS[interval[1].lower()]}"
            parts = _split_unquoted(r" (?:by|per|for each) ", q)
            if len(parts) > 2:
                raise ValueError(_HELP)
            plan = _metric(fields, parts[0])
            if len(parts) == 2:
                plan.update(_group(fields, parts[1]))
    if rule:
        plan["filters"] = [*plan.get("filters", []), rule]
    return plan
