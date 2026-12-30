"""Synthetic XLSX schema switching and non-mutating rejection regression."""
import os
import tempfile
import unittest
from datetime import date
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from openpyxl import load_workbook
from backend import analysis, excel

# Three intentionally independent, fictional tables.
CASES = (
    ("marketing.xlsx", ["Day", "Channel", "Clicks", "Spend"],
     [[date(2025, 3, 1), "Search", 120, 70], [date(2025, 3, 2), "Email", 80, 30]],
     "Total Clicks", 200),
    ("education.xlsx", ["Learner", "Subject", "Score"],
     [["FictionA", "History", 60], ["FictionB", "Science", 90]],
     "Average Score", 75),
    ("inventory.xlsx", ["SKU", "Warehouse", "Units", "Unit Cost", "Restock"],
     [["F-001", "North", 12, 4, date(2025, 4, 1)], ["F-002", "South", 18, 8, date(2025, 4, 2)]],
     "Total Units", 30),
)

def workbook(headers, rows, mode=None):
    # Minimal ordinary OOXML package built fully in memory for tests.
    from xml.sax.saxutils import escape
    from zipfile import ZipFile, ZIP_DEFLATED
    content = ['<?xml version="1.0"?>',
       '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>']
    for i, row in enumerate([headers, *rows], 1):
        content.append(f'<row r="{i}">')
        for col, value in enumerate(row):
            coord = f"{chr(65+col)}{i}"
            if mode == "formula" and coord == "C2":
                content.append(f'<c r="{coord}"><f>1+1</f><v>2</v></c>')
            elif isinstance(value, (int, float)):
                content.append(f'<c r="{coord}"><v>{value}</v></c>')
            else:
                content.append(f'<c r="{coord}" t="inlineStr"><is><t>{escape(str(value))}</t></is></c>')
        content.append('</row>')
    content.append('</sheetData></worksheet>')
    count = 2 if mode == "extra-sheet" else 1
    sheets = ''.join(f'<sheet name="Sheet{i}" sheetId="{i}" r:id="rId{i}"/>' for i in range(1,count+1))
    rels = ''.join(f'<Relationship Id="rId{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i}.xml"/>' for i in range(1,count+1))
    overrides = ''.join(f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>' for i in range(1,count+1))
    sink = BytesIO()
    with ZipFile(sink,"w", ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'+overrides+'</Types>')
        z.writestr("_rels/.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        z.writestr("xl/workbook.xml", '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'+sheets+'</sheets></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'+rels+'</Relationships>')
        for i in range(1,count+1):
            z.writestr(f"xl/worksheets/sheet{i}.xml", "".join(content))
    return sink.getvalue()

def malformed():
    _, headers, rows, _, _ = CASES[0]
    return (b"not a workbook", workbook(headers, rows, "formula"),
            workbook(headers, rows, "extra-sheet"))

def names(profile):
    return [column["name"] for column in profile["columns"]]

class FixtureTests(unittest.TestCase):
    def test_new_fixtures_have_distinct_tables(self):
        for _, headers, rows, _, _ in CASES:
            with self.subTest(headers=headers):
                book = load_workbook(BytesIO(workbook(headers, rows)), read_only=True, keep_links=False)
                try:
                    self.assertEqual(len(book.worksheets), 1)
                    observed = list(book.active.values)
                    self.assertEqual(list(observed[0]), headers)
                    self.assertEqual(len(observed[1:]), len(rows))
                finally:
                    book.close()

class ExcelSchemaTests(unittest.TestCase):
    def setUp(self):
        # Missing hardened XML support must not turn rejection checks into false passes.
        from defusedxml.ElementTree import iterparse
        self.assertTrue(callable(iterparse))

    def test_exact_normalizer_and_analysis(self):
        for filename, headers, rows, question, expected in CASES:
            with self.subTest(filename=filename):
                raw = excel.normalize(workbook(headers, rows), filename)
                data = analysis.parse(raw)
                self.assertEqual(names(data.profile()), headers)
                self.assertEqual(data.profile()["rows"], len(rows))
                self.assertEqual(data.analyze(question)["points"][0]["value"], expected)

    def test_reject_invalid_workbook(self):
        for raw in malformed():
            with self.subTest(length=len(raw)), self.assertRaises(ValueError):
                excel.normalize(raw, "bad.xlsx")

class ExcelApiTests(unittest.TestCase):
    def test_inspect_upload_distinct_schema_and_failed_upload_preserves_prior(self):
        from tests.test_workspace import browser, ALICE, ROOT
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {
            "ARTHA_DATASET_MODE": "local-development",
            "ARTHA_DATABASE": str(Path(folder) / "db"),
            "ARTHA_KEY_FILE": str(Path(folder) / "key"),
            "ARTHA_BACKUP_DIR": "", "RENDER": "", "VERCEL": "",
        }), browser() as c:
            c.post("/api/register", json=ALICE).raise_for_status()
            keys = []
            for filename, headers, rows, question, expected in CASES:
                raw = workbook(headers, rows)
                files = {"file": (filename, raw)}
                before = c.get(ROOT).json()
                r = c.post("/api/inspect", files=files)
                r.raise_for_status()
                self.assertEqual(names(r.json()), headers)
                self.assertEqual(c.get(ROOT).json(), before)
                r = c.post(ROOT, files=files)
                r.raise_for_status()
                self.assertEqual(r.json()["column_names"], headers)
                key = r.json()["id"]
                self.assertNotIn(key, keys)
                keys.append(key)
                url = ROOT + "/" + key
                self.assertEqual(names(c.get(url).json()), headers)
                self.assertEqual(len(c.get(url + "/preview").json()["rows"]), len(rows))
                r = c.post(url + "/analyze", json={"question": question})
                r.raise_for_status()
                self.assertEqual(r.json()["points"][0]["value"], expected)
            prior = c.get(ROOT).json()
            profiles = [c.get(ROOT + "/" + key).json() for key in keys]
            for raw in malformed():
                for endpoint in ("/api/inspect", ROOT):
                    with self.subTest(endpoint=endpoint, length=len(raw)):
                        r = c.post(endpoint, files={"file": ("bad.xlsx", raw)})
                        self.assertEqual(r.status_code, 422, r.text)
                        self.assertEqual(c.get(ROOT).json(), prior)
                        self.assertEqual([c.get(ROOT + "/" + key).json() for key in keys], profiles)
