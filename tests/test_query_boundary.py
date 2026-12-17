import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend import data_engine
from tests import legacy_fixture as api
from backend.query_boundary import ROW_LIMIT, read_query


class QueryBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict("os.environ", {"ARTHA_DATASET_MODE": "local-development"}))
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name) / "synthetic analytics.sqlite3"
        with closing(sqlite3.connect(self.db)) as connection, connection:
            connection.execute('CREATE TABLE marketing_data ("Campaign_Type", "Revenue", "Channel ""Name""")')
            connection.executemany(
                "INSERT INTO marketing_data VALUES (?, ?, ?)",
                [("Search", 2, "Web"), ("Social", 3, "App")] * 60,
            )
            connection.execute('CREATE TABLE inventory (name)')
            connection.execute("INSERT INTO inventory VALUES ('not analytics')")

    def test_aggregations_and_cap(self):
        _, rows = read_query(self.db, "marketing_data", "SELECT Campaign_Type, SUM(Revenue) FROM marketing_data GROUP BY Campaign_Type ORDER BY Campaign_Type")
        self.assertEqual(rows, [("Search", 120), ("Social", 180)])
        _, rows = read_query(self.db, "marketing_data", "SELECT Revenue FROM marketing_data")
        self.assertEqual(len(rows), ROW_LIMIT)
        _, rows = read_query(self.db, "marketing_data", "SELECT COUNT(*) FROM marketing_data")
        self.assertEqual(rows, [(120,)])

    def test_rejects_wrong_dataset_and_missing_database(self):
        with self.assertRaises(sqlite3.DatabaseError):
            read_query(self.db, "marketing_data", "SELECT name FROM inventory")
        missing = self.db.with_name("missing.sqlite3")
        with self.assertRaises(sqlite3.OperationalError):
            read_query(missing, "marketing_data", "SELECT Revenue FROM marketing_data")
        self.assertFalse(missing.exists())

    def test_rejects_blank_and_schema_free_statements(self):
        with self.assertRaises(ValueError):
            read_query(self.db, "marketing_data", " ")
        with self.assertRaises(ValueError):
            read_query(self.db, "marketing_data", "SELECT 1")

    def test_data_engine_reads_new_rows_after_dataset_replacement(self):
        sql = "SELECT SUM(Revenue) FROM marketing_data"
        with patch.object(data_engine, "DB_PATH", self.db):
            self.assertEqual(data_engine.run_query(sql).iloc[0, 0], 300)
            with closing(sqlite3.connect(self.db)) as connection, connection:
                connection.execute("UPDATE marketing_data SET Revenue = 1")
            self.assertEqual(data_engine.run_query(sql).iloc[0, 0], 120)

    def test_fallback_runs_via_fastapi_with_local_fixture_only(self):
        # Construct the client without entering lifespan: no application startup
        # data ingestion, provider connection, or open of the real database.
        client = TestClient(api.app, client=("127.0.0.1", 50000))
        self.addCleanup(client.close)
        with patch.object(api, "HAS_ADVANCED_ENGINES", False), \
                patch.object(api, "DB_PATH", self.db), \
                patch.object(data_engine, "DB_PATH", self.db):
            response = client.post("/query", json={"question": "Revenue by campaign"})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["data"][0], {"Campaign_Type": "Social", "total": 180})
            response = client.post("/query", json={"question": "ROI by channel"})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["data"][0], {'Channel "Name"': "App", "avg_roi": 3.0})

    def test_missing_data_returns_generic_service_failure(self):
        client = TestClient(api.app, client=("127.0.0.1", 50000))
        self.addCleanup(client.close)
        with patch.object(api, "HAS_ADVANCED_ENGINES", False), \
                patch.object(api, "DB_PATH", self.db.with_name("missing.sqlite3")), \
                patch.object(data_engine, "DB_PATH", self.db.with_name("missing.sqlite3")):
            response = client.post("/query", json={"question": "Revenue"})
            self.assertEqual(response.status_code, 503)
            self.assertEqual(response.json(), {"detail": "Analytics is temporarily unavailable."})
        self.assertFalse(self.db.with_name("missing.sqlite3").exists())

    def test_advanced_fastapi_path_bounded_with_mocked_providers(self):
        client = TestClient(api.app, client=("127.0.0.1", 50000))
        self.addCleanup(client.close)
        with patch.object(api, "HAS_ADVANCED_ENGINES", True), \
                patch.object(data_engine, "DB_PATH", self.db), \
                patch.object(api, "get_context", return_value=[]), \
                patch.object(api, "generate_query", return_value={
                    "sql": "SELECT Campaign_Type, Revenue FROM marketing_data", "title": "Fixture",
                }), \
                patch.object(api, "llm_generate_insight", return_value="Synthetic insight"), \
                patch.object(api, "store_query"):
            response = client.post("/query", json={"question": "Revenue"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["title"], "Fixture")
        self.assertEqual(len(response.json()["data"]), ROW_LIMIT)
