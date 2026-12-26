from datetime import date, timedelta
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import os
import unittest
from unittest.mock import patch
from openpyxl import Workbook

from backend import analysis, intelligence, lens, excel
from tests.test_workspace import browser, ALICE, BOB, ROOT


def observed(n=24, gap=False):
    start = date(2025, 1, 1)
    csv = ["Day,Site,Output"]
    for i in range(n):
        if gap and i == 7:
            continue
        csv.append(f"{start + timedelta(days=i)},{'A' if i % 2 == 0 else 'B'},{10 + 2 * i}")
    return ("\n".join(csv) + "\n").encode()


def book(formula=False, extra=False):
    workbook = Workbook()
    table = workbook.active
    table.append(["Day", "Product", "Units", "Margin"])
    table.append([date(2025, 1, 1), "A", 40, 0.2])
    table["D2"].number_format = "0%"
    table.append([date(2025, 1, 2), "B", "=SUM(C2)" if formula else 60, None])
    if extra:
        workbook.create_sheet()
    out = BytesIO()
    workbook.save(out)
    return out.getvalue()


class AnalyticalRecovery(unittest.TestCase):
    def test_excel(self):
        raw = excel.normalize(book(), "stock.xlsx")
        data = analysis.parse(raw)
        self.assertEqual(data.analyze("Total Units")["points"][0]["value"], 100)
        self.assertEqual(data.analyze("Average Margin")["points"][0]["value"], 20)
        self.assertEqual(data.profile()["columns"][0]["role"], "date")
        for payload in [book(True), book(extra=True), b"invalid"]:
            with self.assertRaises(ValueError):
                excel.normalize(payload, "file.xlsx")

    def test_heldout_forecast(self):
        data = analysis.parse(observed())
        r = intelligence.forecast(data, "Output", "Day", "day", 3, [], "sum")
        self.assertEqual(r["tested"], 6)
        self.assertEqual(r["mae"], 0)
        self.assertEqual(r["benchmark"], 2)
        self.assertEqual([p["value"] for p in r["forecast"]], [58, 60, 62])
        self.assertEqual(r["forecast"][0]["label"], "2025-01-25")
        changed = analysis.parse(observed().replace(b"2025-01-24,B,56", b"2025-01-24,B,66"))
        diff = intelligence.forecast(changed, "Output", "Day", "day", 3, [], "mean")
        self.assertAlmostEqual(diff["mae"], 10 / 6)
        self.assertGreater(
            diff["forecast"][2]["high"] - diff["forecast"][2]["value"],
            diff["forecast"][0]["high"] - diff["forecast"][0]["value"],
        )
        for x in [observed(8), observed(gap=True)]:
            with self.assertRaises(ValueError):
                intelligence.forecast(analysis.parse(x), "Output", "Day", "day", 3, [], "sum")

    def test_decline_when_holdout_invalidates_trend(self):
        rows = observed().decode().splitlines()
        for i in range(19, 25):
            rows[i] = rows[i].rsplit(",", 1)[0] + ",44"
        data = analysis.parse(("\n".join(rows) + "\n").encode())
        with self.assertRaisesRegex(ValueError, "chronological holdout"):
            intelligence.forecast(data, "Output", "Day", "day", 2, [], "sum")

    def test_schema_grounding(self):
        data = analysis.parse(observed())
        answer = lens.lens(data, "average by Site")
        self.assertNotIn("results", answer)
        follow = lens.lens(data, answer["choices"][0])
        self.assertEqual(follow["results"][0]["points"][0]["value"], 34)
        self.assertIn("Output (measure)", lens.lens(data, "what columns do I have?")["message"])
        self.assertNotIn("action", lens.lens(data, "What if Output decreases by 25% for Site A"))

    def test_scenario_and_dashboard(self):
        data = analysis.parse(observed())
        filters = [dict(column="Site", op="eq", value="A")]
        r = intelligence.scenario(data, "Output", -25, filters, "sum")
        self.assertEqual(r["selected"]["value"], 288)
        self.assertEqual(r["selected"]["delta"], -96)
        self.assertIn(0, [p["percent"] for p in r["sensitivity"]])
        scan = analysis.parse(observed().replace(b"2025-01-24,B,56", b"2025-01-24,B,999"))
        dashboard = intelligence.brief(scan, [])
        outlier = next(f for f in dashboard["findings"] if f["kind"] == "Outlier")
        self.assertEqual(outlier["result"]["points"][0]["value"], 1)
        self.assertEqual(intelligence.brief(data, filters)["rows"], 12)
        with self.assertRaises(ValueError):
            intelligence.brief(data, [], "Other")

    def test_multistep_context_and_clarification(self):
        data = analysis.parse(observed())
        a = lens.lens(data, "Average Output by Site then top 1 only")["results"]
        self.assertEqual(len(a), 2)
        self.assertEqual(a[-1]["points"], [dict(label="B", value=34)])
        self.assertEqual(
            lens.lens(data, "exclude B", a[-1]["plan"])["results"][0]["points"][0]["value"], 32
        )
        self.assertTrue(lens.lens(data, "how much in total")["choices"])
        self.assertNotIn("results", lens.lens(data, "Average Output then calculate imaginary profits"))
        self.assertEqual(lens.lens(data, "What if Output decreases by 25%")["percent"], -25)
        self.assertEqual(lens.lens(data, "give me full analysis")["action"], "board")

    def test_local_proposal_is_untrusted(self):
        data = analysis.parse(observed())
        with (
            patch.dict(os.environ, ARTHA_LOCAL_MODEL="model", ARTHA_DATASET_MODE="local-development"),
            patch("backend.lens.HTTPConnection") as connection,
        ):
            response = connection.return_value.getresponse.return_value
            response.status = 200
            for op in ["delete", "sum"]:
                response.read.return_value = json.dumps(
                    dict(message=dict(content=json.dumps(dict(op=op, measure="Output", group="Site"))))
                )
                proposal = lens.lens(data, "assess overall production", model=True)
                self.assertNotIn("results", proposal)
                self.assertEqual("proposal" in proposal, op == "sum")
            connection.return_value.request.side_effect = TimeoutError()
            self.assertNotIn("proposal", lens.lens(data, "assess overall production", model=True))

    def test_preflight_auth_and_scoped_routes(self):
        with (
            TemporaryDirectory() as folder,
            patch.dict(
                os.environ,
                ARTHA_DATASET_MODE="local-development",
                ARTHA_KEY_FILE=str(Path(folder) / "key"),
                ARTHA_DATABASE=str(Path(folder) / "db"),
                ARTHA_BACKUP_DIR="",
                RENDER="",
                VERCEL="",
            ),
            browser() as c,
        ):
            files = {"file": ("school.xlsx", book())}
            self.assertEqual(c.post("/api/inspect", files=files).status_code, 401)
            c.post("/api/register", json=ALICE).raise_for_status()
            preview = c.post("/api/inspect", files=files).json()
            self.assertEqual(preview["rows"], 2)
            self.assertEqual(len(c.get(ROOT).json()), 1)
            key = c.post(ROOT, files=files).json()["id"]
            url = ROOT + "/" + key
            cases = {
                "lens": {"question": "total Units"},
                "brief": {},
                "forecast": {"measure": "Units", "calendar": "Day"},
                "scenario": {"measure": "Units", "percent": 10},
            }
            for route, body in cases.items():
                self.assertEqual(
                    c.post(url + "/" + route, json=body).status_code,
                    422 if route == "forecast" else 200,
                )
            self.assertEqual(
                c.post(url + "/scenario", json={"measure": "Units", "percent": -200}).status_code, 422
            )
            self.assertEqual(len(c.get(url + "/history").json()), 1)
            self.assertEqual(c.get(url + "/saved").json(), [])
            c.post("/api/register", json=BOB).raise_for_status()
            for route, body in cases.items():
                self.assertEqual(c.post(url + "/" + route, json=body).status_code, 404)
            for method in (c.get, c.delete):
                self.assertEqual(method(url + "/history").status_code, 404)
            c.post("/api/login", json=ALICE).raise_for_status()
            self.assertEqual(c.delete(url + "/history").status_code, 200)
            self.assertEqual(c.get(url + "/history").json(), [])
