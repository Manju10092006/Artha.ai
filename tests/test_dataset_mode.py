import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend import api, data_engine


class DatasetModeTests(unittest.TestCase):
    def test_default_and_unknown_mode_do_not_seed_or_serve_dataset(self):
        for mode in ("", "hosted", "local"):
            with self.subTest(mode=mode), patch.dict(os.environ, {"ARTHA_DATASET_MODE": mode}):
                with patch.object(data_engine, "load_base_data") as seed, patch.object(data_engine, "initialize_database") as init:
                    with TestClient(api.app, client=("127.0.0.1", 50000)) as client:
                        self.assertEqual(client.get("/health").status_code, 200)
                        self.assertEqual(client.get("/summary").status_code, 403)
                        self.assertEqual(client.post("/query", json={"question": "Fixture"}).status_code, 403)
                        self.assertEqual(client.post("/upload", files={"file": ("test.csv", b"fixture\n1")}).status_code, 403)
                        self.assertEqual(client.get("/docs").status_code, 403)
                    seed.assert_not_called()
                    init.assert_not_called()

    def test_local_opt_in_still_requires_loopback(self):
        with patch.dict(os.environ, {"ARTHA_DATASET_MODE": "local-development"}):
            client = TestClient(api.app, client=("192.0.2.10", 50000))
            self.addCleanup(client.close)
            self.assertEqual(client.get("/summary").status_code, 403)
