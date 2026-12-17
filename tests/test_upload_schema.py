import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend import api


class UploadSchemaTests(unittest.TestCase):
    def test_successive_csvs_replace_schema_and_invalid_does_not_replace(self):
        with tempfile.TemporaryDirectory() as directory:
            db = Path(directory) / "synthetic.sqlite3"
            with (
                patch.dict(os.environ, ARTHA_DATASET_MODE="local-development",
                           ARTHA_DATABASE=str(db), ARTHA_KEY_FILE=str(db.with_suffix(".key")),
                           ARTHA_BACKUP_DIR="", RENDER="", VERCEL=""),
                TestClient(api.app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000),
                           headers={"X-Artha": "1"}) as client
            ):
                root = "/api/datasets"
                user = dict(username="test", password="synthetic-test-only")
                self.assertEqual(client.post("/api/register", json=user).status_code, 200)
                ids = []
                for csv, headers in [(b"campaign,revenue\nOne,5\n", ["campaign", "revenue"]),
                                     (b"city,units\nPune,8\n", ["city", "units"])]:
                    result = client.post(root, files={"file": ("fixture.CSV", csv, "text/csv")})
                    self.assertEqual(result.status_code, 201)
                    response = result.json()
                    ids.append(response.pop("id"))
                    self.assertEqual(response.pop("name"), "fixture.CSV")
                    self.assertEqual(response, {"rows": 1, "columns": 2, "column_names": headers})
                    summary = client.get(root + "/" + ids[-1])
                    self.assertEqual(summary.status_code, 200)
                    self.assertEqual([c["name"] for c in summary.json()["columns"]], headers)
                rejected = client.post(root, files={"file": ("empty.csv", b"header\n", "text/csv")})
                self.assertEqual(rejected.status_code, 422)
                self.assertEqual([c["name"] for c in client.get(root + "/" + ids[-1]).json()["columns"]], ["city", "units"])
                self.assertNotEqual(*ids)
                self.assertEqual([c["name"] for c in client.get(root + "/" + ids[0]).json()["columns"]],
                                 ["campaign", "revenue"])
