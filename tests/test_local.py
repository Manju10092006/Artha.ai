import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend import local


class LocalEditionTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name).resolve()
        for name in ("data", "keys", "backups", "client/assets"):
            (root / name).mkdir(parents=True)
        self.root = root
        self.enterContext(patch.dict(os.environ, {
            "ARTHA_DATABASE": str(root / "data/test.sqlite3"),
            "ARTHA_KEY_FILE": str(root / "keys/test.key"),
            "ARTHA_BACKUP_DIR": str(root / "backups"),
            "ARTHA_DATASET_MODE": "local-development",
            "VERCEL": "", "RENDER": "",
        }))
        self.enterContext(patch.object(local, "CLIENT", root / "client"))
        for name in ("index.html", "assets/index-test.js", "assets/test.key", "test.sqlite3"):
            (root / "client" / name).write_text("test")

    def test_sample_mode_and_static_boundary(self):
        local.configure(False, False)
        with TestClient(local.serve, base_url="http://127.0.0.1", client=("127.0.0.1", 4111)) as c:
            self.assertFalse(c.get("/api/session").json()["enabled"])
            self.assertEqual(c.get("/").text, "test")
            self.assertIn("frame-ancestors 'none'", c.get("/").headers["Content-Security-Policy"])
            self.assertEqual(c.get("/assets/index-test.js").status_code, 200)
            self.assertEqual(c.get("/upload").text, "test")
            self.assertEqual(c.post("/upload").status_code, 404)
            for path in ["/assets/test.key", "/test.sqlite3", "/backend/local.py"]:
                self.assertEqual(c.get(path).status_code, 404)
            for path in ["/", "/api/session"]:
                self.assertEqual(c.get(path, headers={"host": "invalid.example"}).status_code, 403)
        with TestClient(local.serve, base_url="http://127.0.0.1", client=("192.0.2.5", 4111)) as c:
            self.assertEqual(c.get("/").status_code, 403)

    def test_explicit_creation_and_restart(self):
        with self.assertRaises(ValueError):
            local.configure(True, False)
        local.configure(True, True)
        for i in range(2):
            with TestClient(local.serve, base_url="http://127.0.0.1", client=("127.0.0.1", 4111)) as c:
                self.assertTrue(c.get("/api/session").json()["enabled"])
            self.assertTrue(list((self.root / "backups").glob("*.artha-backup")))
            with self.assertRaises(ValueError):
                local.configure(True, True)
            local.configure(True, False)

    def test_reject_shared_paths_and_ambiguous_initialization(self):
        with self.assertRaises(ValueError):
            local.configure(False, True)
        for bad in [{"ARTHA_BACKUP_DIR": str(self.root / "keys")},
                    {"ARTHA_KEY_FILE": str(local.ROOT / "secret.key")},
                    {"ARTHA_DATABASE": "relative.sqlite3"}, {"VERCEL": "1"}]:
            with patch.dict(os.environ, bad), self.assertRaises(ValueError):
                local.configure(True, True)
        (self.root / "backups" / "prior.txt").write_text("test")
        with self.assertRaises(ValueError):
            local.configure(True, True)
