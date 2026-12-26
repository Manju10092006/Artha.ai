"""Lens dialogue. Propose only closed plans. Never ask a model for numbers."""

from collections import Counter
from math import log, sqrt
import json
import re
import os
from http.client import HTTPConnection
from threading import BoundedSemaphore

from backend.analytical_plan import validate
from backend.question import _display, _preferred


# A small supervised intent retriever. Only suggests a next action.
TRAINING = {
    "sum": [
        "how much in total",
        "add up the values",
        "combined across everything",
        "overall amount generated",
        "total earned in all",
    ],
    "mean": [
        "what was typical on average",
        "what is the average",
        "mean level per observation",
        "on average how high",
    ],
    "median": ["middle value", "median level", "the midpoint of the distribution"],
    "outliers": [
        "anything unusual",
        "spot extreme observations",
        "look for anomalies",
        "which values stand out",
        "find outliers",
    ],
    "board": [
        "give me an overview",
        "summarize this dataset",
        "big picture",
        "how are we doing",
        "show me the main findings",
    ],
    "forecast": ["what might happen next", "future trend", "predict next period", "project forwards"],
    "scenario": [
        "simulate an increase",
        "what happens if we change",
        "run a sensitivity analysis",
        "model different assumptions",
    ],
    "report": [
        "brief my team",
        "write an executive summary",
        "prepare for the board meeting",
        "make a report",
    ],
}


def features(text):
    words = re.findall(r"\w+", text.casefold())
    return Counter(words + [a + " " + b for a, b in zip(words, words[1:])])


EXAMPLES = [(k, features(s)) for k, group in TRAINING.items() for s in group]
DF = Counter(t for _, vec in EXAMPLES for t in vec)


def intent(q):
    vec = features(q)

    def weight(t):
        return (1 + log((len(EXAMPLES) + 1) / (DF[t] + 1))) ** 2

    def norm(x):
        return sqrt(sum(weight(t) * v * v for t, v in x.items())) or 1

    size = norm(vec)
    score, k = max(
        (sum(weight(t) * v * vec[t] for t, v in x.items()) / (size * norm(x)), k) for k, x in EXAMPLES
    )
    return k if score >= 0.27 else None


MODELS = BoundedSemaphore(1)


def propose(data, q, prior):
    # Optional operator-selected on-device Ollama model, loopback only. No rows, cookies or network redirects.
    name = os.getenv("ARTHA_LOCAL_MODEL", "")
    if (
        not re.fullmatch(r"[\w.:-]{1,80}", name)
        or "cloud" in name.casefold()
        or os.getenv("ARTHA_DATASET_MODE") != "local-development"
        or not MODELS.acquire(False)
    ):
        return None
    conn = HTTPConnection("127.0.0.1", 11434, timeout=7)
    try:
        columns = {c.name: c.role for c in data._fields.values()}
        schema = {
            "type": "object",
            "properties": {
                "op": {
                    "type": "string",
                    "enum": [
                        "sum",
                        "mean",
                        "count",
                        "max",
                        "min",
                        "distinct",
                        "median",
                        "outliers",
                        "clarify",
                    ],
                },
                "measure": {"enum": [None, *columns]},
                "group": {"enum": [None, *columns]},
            },
            "required": ["op", "measure", "group"],
            "additionalProperties": False,
        }
        messages = [
            {
                "role": "system",
                "content": "Propose one aggregation over these columns. Use clarify for unsupported or unclear questions. No SQL or computed values. Do not omit filters: use clarify if any are required.",
            },
            {
                "role": "user",
                "content": json.dumps(
                    dict(
                        columns=columns,
                        question=q,
                        prior={k: prior.get(k) for k in ("op", "measure", "group")},
                    )
                ),
            },
        ]
        conn.request(
            "POST",
            "/api/chat",
            json.dumps(
                dict(
                    model=name,
                    stream=False,
                    think=False,
                    format=schema,
                    messages=messages,
                    options=dict(temperature=0, num_predict=140),
                )
            ),
            {"Content-Type": "application/json"},
        )
        res = conn.getresponse()
        if res.status != 200:
            return None
        plan = json.loads(json.loads(res.read(8192))["message"]["content"])
        if set(plan) != {"op", "measure", "group"}:
            return None
        return validate(data._fields, plan)
    except Exception:
        return None
    finally:
        conn.close()
        MODELS.release()


def lens(data, question, previous=None, model=False):
    q = " ".join(question.strip().rstrip("?!").split())
    if not 0 < len(q) <= 512:
        raise ValueError("Ask a question up to 512 characters.")
    fields = data._fields
    prior = validate(fields, previous) if previous else data.profile()["defaultPlan"]

    def reply(message, choices=None, **extra):
        return dict(message=message, choices=choices or [], **extra)

    def result(plan):
        return dict(results=[data.analyze(plan=plan)])

    def named(c):
        return re.search(
            r"(?<!\w)" + re.escape(c.name.replace("_", " ")) + r"(?!\w)", q.replace("_", " "), re.I
        )

    measures = [c for c in fields.values() if c.role == "measure"]
    matched = [c for c in measures if named(c)]
    easy = [
        f"{'Total' if _preferred(c) == 'sum' else 'Average'} {_display(c.name)}" for c in measures[:4]
    ]
    # Offer complete, executable choices instead of substituting an arbitrary metric.
    ambiguous = re.fullmatch(
        r"(?:(?:what is|show me|show) (?:the )?)?(total|average|median|sum)(?: by (.+))?", q, re.I
    )
    if ambiguous and (ambiguous[2] or not previous):
        suffix = (" by " + ambiguous[2]) if ambiguous[2] else ""
        options = [ambiguous[1].capitalize() + " " + _display(c.name) + suffix for c in measures[:5]]
        return reply(
            "Which measure should I use for this calculation?"
            if options
            else "This dataset has no numeric measures.",
            options or ["Count rows"],
        )
    if re.fullmatch(
        r"(?:what are (?:the |my )?)?(?:fields|columns|schema|column names)|what columns (?:do I have|are available)",
        q,
        re.I,
    ):
        names = [c.name + " (" + c.role + ")" for c in fields.values()]
        return reply(
            "Detected "
            + str(len(names))
            + " fields. "
            + ", ".join(names[:10])
            + (". See Schema for the rest." if len(names) > 10 else "."),
            easy,
        )
    if re.fullmatch(r"(hi|hello|hey|help|what can you do|what can i ask)", q, re.I):
        return reply(
            "I can compare groups, inspect unusual values and test assumptions. Choose a starting point.",
            ["Full analysis", *easy[:2], "Executive report"],
        )
    if re.fullmatch(
        r"(?:(?:give me|run|show|generate|create|please) )?(?:a |the )?(?:full analysis|comprehensive analysis|dashboard|overview|executive dashboard|anomaly detective|scan for anomalies)(?: of (?:my |the |this )?(?:data|dataset))?",
        q,
        re.I,
    ):
        return reply("Opening the dashboard and statistical scan.", action="board")
    if re.fullmatch(
        r"(?:(?:give me|export|create|generate|write) )?(?:an? )?(?:executive )?report", q, re.I
    ):
        return reply("Opening your evidence-based executive brief.", action="report")
    if re.fullmatch(
        r"(?:why|explain|how did you calculate (?:this|that)|explain (?:this|that|the calculation))",
        q,
        re.I,
    ):
        a = data.analyze(plan=prior)
        return reply(
            f"{a['calculation']}. Used {a['used']:,} of {a['matched']:,} matching rows. This describes observations and cannot establish causality."
        )
    if re.fullmatch(
        r"(?:sort (?:by )?(?:highest|descending|lowest|ascending)|reverse (?:the )?order)", q, re.I
    ):
        if not prior["group"]:
            return reply("Choose a grouping before sorting.", data.profile()["suggestions"])
        order = (
            "asc"
            if re.search("lowest|ascending", q, re.I)
            or (q.lower().startswith("reverse") and prior["sort"] == "desc")
            else "desc"
        )
        return result(dict(prior, sort=order))
    filt = re.fullmatch(r"(?:now )?(?:filter (?:to |for )?)?(only|exclude|except|just) (.+)", q, re.I)
    if filt:
        options = [
            (c.name, v)
            for c in fields.values()
            if c.role == "category"
            for v in set(c.values)
            if v and v.casefold() == filt[2].casefold()
        ]
        if len(options) != 1:
            return reply(
                "That category is missing or ambiguous. Specify the field in the filter editor."
            )
        col, val = options[0]
        rule = dict(
            column=col, value=val, op="ne" if filt[1].lower() in ("exclude", "except") else "eq"
        )
        return result(dict(prior, filters=[*prior["filters"], rule]))
    if re.fullmatch(r"(?:remove|clear|reset) (?:all )?filters", q, re.I):
        return result(dict(prior, filters=[]))
    if (
        re.fullmatch(r"(?:what about|and|instead use|use) (.+)", q, re.I)
        and len(matched) == 1
        and q.lower().endswith(matched[0].name.lower().replace("_", " "))
    ):
        return result(dict(prior, measure=matched[0].name, op=_preferred(matched[0])))
    if re.match(r"(?:what if|simulate|forecast|predict|project)\b", q, re.I):
        fc = bool(re.match("forecast|predict|project", q, re.I))
        if fc and not any(c.role == "date" for c in fields.values()):
            return reply(
                "A forecast needs an observed date column and at least 12 consecutive periods."
            )
        if len(matched) != 1:
            return reply(
                "Which numeric measure should I use?",
                [("Forecast " if fc else "What if ") + c.name for c in measures[:5]],
            )
        change = re.search(r"([+-]?\d+(?:\.\d+)?)\s*%", q)
        pct = float(change[1]) if change else None
        if pct is not None and not -500 <= pct <= 500:
            return reply("Choose an adjustment between −100% and +500%.")
        if re.search(r"\b(where|only|except|excluding|exclude|for|when|if the)\b", q, re.I):
            return reply(
                "Apply any segment or date filters to the ledger first. Then open the analytical tool for that selection."
            )
        if pct is not None and re.search(r"drop|fall|lower|decreas|reduc|down|declin|cut", q, re.I):
            pct = -abs(pct)
        if not fc and re.search(r"\bdouble\b", q, re.I):
            pct = 100
        if not fc and pct is None:
            return reply(
                "Which relative percentage change should I test?",
                ["What if " + matched[0].name + " " + v for v in ("+5%", "-10%", "+20%")],
            )
        if not fc and not -100 <= pct <= 500:
            return reply("Choose an adjustment between −100% and +500%.")
        return reply(
            "Review the measure, scope and assumptions in the tool before using its result.",
            action="forecast" if fc else "scenario",
            measure=matched[0].name,
            percent=pct,
        )
    # Sequential steps are all validated before a single response is returned.
    parts = re.split(r"\s*(?:;|,\s*then\s+|\s+and then\s+|\s+then\s+)\s*", q, flags=re.I)
    if len(parts) > 4:
        return reply("Use up to four steps in one question.")
    results = []
    try:
        for part in parts:
            part = re.sub(r"^(?:show )?((?:top|bottom) \d+) only$", r"\1", part, flags=re.I)
            a = data.analyze(question=part, previous=results[-1]["plan"] if results else prior)
            results.append(a)
        return dict(results=results)
    except ValueError as exc:
        if len(parts) > 1:
            return reply(
                f"Step {len(results) + 1} needs clarification. {exc} No partial answer was applied."
            )
        why = str(exc)
    if model:
        plan = propose(data, q, prior)
        if plan:
            return reply(
                "Local model proposal. Check this unfiltered plan before running it.", proposal=plan
            )
        return reply(
            "Local model unavailable or unable to propose a valid plan. Try a supported calculation.",
            easy,
        )
    kind = intent(q)
    if kind in {"board", "forecast", "scenario", "report"}:
        name = matched[0].name if len(matched) == 1 else ""
        return reply(
            "Did you mean one of these actions?",
            [
                {
                    "board": "Full analysis",
                    "forecast": "Forecast " + name,
                    "scenario": "What if " + name,
                    "report": "Executive report",
                }[kind].strip(),
                *easy[:2],
            ],
        )
    op = {"sum": "Total", "mean": "Average", "median": "Median", "outliers": "Outliers in"}.get(kind)
    choices = [op + " " + _display(c.name) for c in (matched or measures)[:4]] if op else easy
    return reply(
        why + " Choose a precise calculation to continue.",
        choices or ["Count rows"],
        canModel=bool(os.getenv("ARTHA_LOCAL_MODEL"))
        and os.getenv("ARTHA_DATASET_MODE") == "local-development",
    )
