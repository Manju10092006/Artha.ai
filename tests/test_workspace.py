"""End-to-end ASGI tests using isolated databases, real password hashes and CSV bytes."""
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import tempfile
from threading import Event
import unittest
from unittest.mock import patch

from cryptography.exceptions import InvalidTag
from fastapi.testclient import TestClient

from backend import api, recovery
from backend.vault import Vault

ALICE = dict(username="alice", password="local-test-only")
BOB = dict(username="bob", password="local-other-only")
ROOT = "/api/datasets"
CLASS = b"Student,Subject,Score,Attendance\nAnonymous1,Art,56,89%\nAnonymous2,Art,90,91%"
ASK = {"question": "average Score by Subject"}
HEADERS = {"X-Artha": "1"}


def browser(host="127.0.0.1"):
    return TestClient(api.app, base_url="http://127.0.0.1:5173", client=(host, 55000), headers=HEADERS)


def upload(client):
    return client.post(ROOT, files={"file": ("school.csv", CLASS)})


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.key = self.tmp / "separate.key"
        self.db = self.tmp / "workspace.sqlite3"
        self.env = dict(ARTHA_DATASET_MODE="local-development", ARTHA_DATABASE=str(self.db),
                        ARTHA_KEY_FILE=str(self.key), ARTHA_BACKUP_DIR="", RENDER="", VERCEL="")
        self.enterContext(patch.dict(os.environ, self.env))

    def sign_in(self, client, account=ALICE):
        response = client.post("/api/register", json=account)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIn("HttpOnly", response.headers["set-cookie"])
        self.assertIn("SameSite=strict", response.headers["set-cookie"])
        return response.json()["recovery"]

    def test_disabled_and_hostile_origins(self):
        with patch.dict(os.environ, ARTHA_DATASET_MODE="hosted"), browser() as c:
            self.assertFalse(c.get("/api/session").json()["enabled"])
            self.assertEqual(c.post("/api/register", json=ALICE).status_code, 403)
            self.assertEqual(upload(c).status_code, 403)
            self.assertEqual(c.get(ROOT).json()[0]["rows"], 55555)
            self.assertEqual(c.post(ROOT + "/sample/analyze", json={"plan": {"op": "count"}}).status_code, 200)
            self.assertFalse(self.db.exists())
        with browser("192.0.2.5") as c:
            self.assertEqual(c.post("/api/login", json=ALICE).status_code, 403)
        with browser() as c:
            for spoof in [{"host": "example.com"}, {"origin": "https://example.com"},
                          {"X-Artha": ""}, {"Sec-Fetch-Site": "cross-site"}]:
                response = c.post("/api/register", json=ALICE, headers=spoof)
                self.assertEqual(response.status_code, 403)
                self.assertNotIn("access-control-allow-origin", response.headers)
            self.assertEqual(c.post("/api/register", json={**ALICE, "owner": "admin"}).status_code, 422)
            self.assertEqual(c.post("/query", json=ASK).status_code, 403)

    def test_public_examples_are_scoped_and_read_only(self):
        with patch.dict(os.environ, ARTHA_DATASET_MODE=""), browser() as c:
            self.assertEqual([s["id"] for s in c.get(ROOT).json()], ["sample", "school", "stock"])
            for key, question, expected in [
                ("stock", "Total Units", sum((i*17+9)%87 for i in range(48))),
                ("school", "Count rows where Score is missing", 1)
            ]:
                url = ROOT + "/" + key
                result = c.post(url + "/analyze", json={"question": question}).json()
                self.assertEqual(result["points"][0]["value"], expected)
                self.assertEqual(c.delete(url).status_code, 403)
                self.assertEqual(c.get(url + "/saved").status_code, 403)
                self.assertEqual(c.post(url + "/analyze", json={"question": "total revenue"}).status_code, 422)

    def test_expiry_revocation_recovery_and_rate_limit(self):
        with browser() as c:
            code = self.sign_in(c)
            first = c.cookies.get(api.COOKIE)
            self.assertEqual(c.post("/api/login", json={**ALICE, "password": BOB["password"]}).status_code, 401)
            self.assertEqual(c.post("/api/logout").status_code, 200)
            self.assertIsNone(api.app.state.vault.identify(first))
            self.assertEqual(c.post("/api/login", json=ALICE).status_code, 200)
            second = c.cookies.get(api.COOKIE)
            reset = {**ALICE, "password": BOB["password"], "recovery": code}
            response = c.post("/api/recover", json=reset)
            self.assertEqual(response.status_code, 200)
            self.assertNotEqual(response.json()["recovery"], code)
            self.assertIsNone(api.app.state.vault.identify(second))
            self.assertEqual(c.post("/api/recover", json=reset).status_code, 401)
            self.assertEqual(c.post("/api/login", json=ALICE).status_code, 401)
            with api.app.state.vault.connect(True) as db:
                db.execute("UPDATE sessions SET expires=0")
            self.assertEqual(upload(c).status_code, 401)
            for _ in range(4):
                self.assertEqual(c.post("/api/login", json=ALICE).status_code, 401)
            self.assertEqual(c.post("/api/login", json=ALICE).status_code, 429)

    def test_isolation_and_revisions(self):
        with browser() as c:
            self.sign_in(c)
            doc = upload(c).json()
            path = ROOT + "/" + doc["id"]
            self.assertEqual(c.get(path).json()["rows"], 2)
            self.assertEqual(c.get(path + "/preview?search=Anonymous2").json()["total"], 1)
            result = c.post(path + "/analyze", json=ASK).json()
            self.assertEqual(result["points"], [{"label": "Art", "value": 73}])
            plan = dict(title="Private chart", plan=result["plan"])
            saved = c.post(path + "/saved", json=plan).json()
            self.assertEqual(c.get(path + "/saved").json(), [saved])
            sample = c.get(ROOT + "/sample").json()
            self.assertEqual(c.post(ROOT + "/sample/saved", json=dict(title="Public data",
                             plan=sample["defaultPlan"])).status_code, 201)
            revised = c.post(path + "/revise", json={"roles": {"Score": "category"}}).json()
            self.assertNotEqual(revised["id"], doc["id"])
            self.assertEqual(c.get(ROOT + "/" + revised["id"]).json()["columns"][2]["role"], "category")
            self.assertEqual(c.get(path).json()["columns"][2]["role"], "measure")
            self.sign_in(c, BOB)
            self.assertEqual(len(c.get(ROOT).json()), 1)
            self.assertEqual(c.get(ROOT + "/sample/saved").json(), [])
            for route in ["", "/preview", "/saved"]:
                self.assertEqual(c.get(path + route).status_code, 404)
            self.assertEqual(c.post(path + "/analyze", json=ASK).status_code, 404)
            self.assertEqual(c.post(path + "/saved", json=plan).status_code, 404)
            self.assertEqual(c.post(path + "/revise", json={"roles": {"Score": "category"}}).status_code, 404)
            self.assertEqual(c.delete(path + "/saved/" + saved["id"]).status_code, 404)
            self.assertEqual(c.delete(path).status_code, 404)
            self.assertEqual(c.post("/api/login", json=ALICE).status_code, 200)
            self.assertEqual(c.delete(path).status_code, 200)
            self.assertEqual(c.get(path).status_code, 404)
            with api.app.state.vault.connect() as db:
                self.assertFalse(db.execute("SELECT 1 FROM saved WHERE id=?", (saved["id"],)).fetchone())

    def test_limits_and_rejected_requests(self):
        with browser() as c:
            self.sign_in(c)
            for name, data in [("a.csv", b"bad,bad\n1,2"), ("a.csv", b"\x00"), ("a.csv", b""),
                               ("a.exe", CLASS), ("a.csv", b"a"*1048577), ("a.csv", b"a"*1100000)]:
                response = c.post(ROOT, files={"file": (name, data)})
                self.assertIn(response.status_code, (413, 422))
            self.assertEqual(len(c.get(ROOT).json()), 1)
            route = ROOT + "/" + upload(c).json()["id"] + "/analyze"
            self.assertEqual(c.post(route, json={"sql": "SELECT 1"}).status_code, 422)
            self.assertEqual(c.post(route, json={"plan": {"op": "delete"}}).status_code, 422)
            self.assertEqual(c.post(route, json={"question": "x"*20000}).status_code, 413)

    def test_concurrent_uploads_and_owner_cap(self):
        with browser() as c:
            self.sign_in(c)
            with ThreadPoolExecutor(max_workers=6) as pool:
                attempts = list(pool.map(upload, [c] * 18))
            self.assertEqual(sum(x.status_code == 413 for x in attempts), 2)
            self.assertEqual(len({x.json()["id"] for x in attempts if x.status_code == 201}), 16)
            self.assertEqual(len(c.get(ROOT).json()), 17)

    def test_restart_automated_backup_restore_and_rotation(self):
        with browser() as c:
            self.sign_in(c)
            token = c.cookies.get(api.COOKIE)
            path = ROOT + "/" + upload(c).json()["id"]
            result = c.post(path + "/analyze", json=ASK).json()
            saved = c.post(path + "/saved", json=dict(title="Private chart", plan=result["plan"])).json()
        for item in [b"Anonymous2", b"school.csv", b"Private chart", ALICE["password"].encode(), token.encode()]:
            self.assertNotIn(item, self.db.read_bytes())
        with browser() as c:
            self.assertEqual(c.post("/api/login", json=ALICE).status_code, 200)
            self.assertEqual(c.post(path + "/analyze", json=ASK).json(), result)
            stop = Event()
            with patch.object(stop, "wait", side_effect=lambda _: stop.set()):
                recovery.schedule(api.app.state.vault, self.tmp, stop)
            archive, = self.tmp.glob("*.artha-backup")
            self.assertNotIn(b"alice", archive.read_bytes())
            self.assertEqual(c.delete(path).status_code, 200)
        with self.assertRaises(FileExistsError):
            recovery.restore(archive, self.key, self.db)
        restored = self.tmp / "restored.sqlite3"
        new_key = self.tmp / "new.key"
        vault = recovery.restore(archive, self.key, restored)
        self.assertIsNone(vault.identify(token))
        recovery.rotate(vault, new_key)
        with self.assertRaises(InvalidTag):
            Vault(restored, self.key)
        with patch.dict(os.environ, ARTHA_DATABASE=str(restored), ARTHA_KEY_FILE=str(new_key)), browser() as c:
            self.assertEqual(c.post("/api/login", json=ALICE).status_code, 200)
            self.assertEqual(c.post(path + "/analyze", json=ASK).json(), result)
            self.assertEqual(c.get(path + "/saved").json(), [saved])
        corrupt = self.tmp / "corrupt"
        corrupt.write_bytes(archive.read_bytes()[:-1])
        with self.assertRaises(InvalidTag):
            recovery.restore(corrupt, self.key, self.tmp / "new.sqlite3")
