import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend import api, upload_handler


class UploadSchemaTests(unittest.TestCase):
    def test_successive_csvs_replace_schema_and_invalid_does_not_replace(self):
        with tempfile.TemporaryDirectory() as directory:
            db = Path(directory) / "synthetic.sqlite3"
            with (
                patch.dict(os.environ, {"ARTHA_DATASET_MODE": "local-development"}),
                patch.object(api, "DB_PATH", db),
                patch.object(upload_handler, "DB_PATH", db),
                patch.object(api, "load_base_data"),
                patch.object(api, "initialize_database"),
                TestClient(api.app, client=("127.0.0.1", 50000)) as client
            ):
                for csv, headers in [(b"campaign,revenue\nOne,5\n", ["campaign", "revenue"]),
                                     (b"city,units\nPune,8\n", ["city", "units"])]:
                    result = client.post("/upload", files={"file": ("fixture.CSV", csv, "text/csv")})
                    self.assertEqual(result.status_code, 200)
                    self.assertEqual(result.json(), {"rows": 1, "columns": 2, "column_names": headers})
                    summary = client.get("/summary")
                    self.assertEqual(summary.status_code, 200)
                    self.assertEqual(summary.json()["column_names"], headers)
                rejected = client.post("/upload", files={"file": ("empty.csv", b"header\n", "text/csv")})
                self.assertEqual(rejected.status_code, 422)
                self.assertEqual(client.get("/summary").json()["column_names"], ["city", "units"])
