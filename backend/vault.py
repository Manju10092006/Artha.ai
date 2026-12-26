"""Single-process local identity and immutable, encrypted workspace storage."""
from contextlib import closing, contextmanager, nullcontext
from threading import Lock
import hashlib
import json
import os
from pathlib import Path
import secrets
import sqlite3
import time
from uuid import uuid4

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from backend.owner_dataset_store import (
    MAX_DATASET_BYTES, MAX_OWNER_BYTES, MAX_OWNER_DATASETS,
    MAX_TOTAL_BYTES, MAX_TOTAL_DATASETS, DatasetLimitExceeded,
)

SESSION_SECONDS = 8 * 3600
HASH = PasswordHasher(memory_cost=19456, time_cost=2, parallelism=1)
SCHEMA = """
CREATE TABLE key_check (marker BLOB NOT NULL);
CREATE TABLE accounts (
  owner TEXT PRIMARY KEY, handle TEXT NOT NULL UNIQUE,
  password TEXT NOT NULL, recovery BLOB NOT NULL
);
CREATE TABLE sessions (
  digest BLOB PRIMARY KEY, owner TEXT NOT NULL REFERENCES accounts(owner),
  expires INTEGER NOT NULL
);
CREATE INDEX expiry ON sessions(expires);
CREATE INDEX by_user ON sessions(owner, expires DESC);
CREATE TABLE datasets (
  owner TEXT NOT NULL REFERENCES accounts(owner), id TEXT NOT NULL,
  metadata BLOB NOT NULL, payload BLOB NOT NULL, size INTEGER NOT NULL CHECK(size BETWEEN 1 AND 1048576),
  PRIMARY KEY(owner,id)
);
CREATE TABLE saved (
  owner TEXT NOT NULL REFERENCES accounts(owner), dataset TEXT NOT NULL,
  id TEXT NOT NULL, body BLOB NOT NULL,
  PRIMARY KEY(owner,dataset,id)
);
CREATE TRIGGER forget AFTER DELETE ON datasets BEGIN
  DELETE FROM saved WHERE owner=old.owner AND dataset=old.id;
END;
PRAGMA user_version=1;
"""


def digest(token):
    return hashlib.sha256(token.encode()).digest()


def private_write(path, data):
    with open(path, 'xb', opener=lambda p, flags: os.open(p, flags, 0o600)) as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())


class InvalidCredentials(Exception):
    pass


class Vault:
    def __init__(self, database: Path, key: Path):
        if not database.is_absolute() or not key.is_absolute() or database.resolve() == key.resolve():
            raise RuntimeError("Use separate absolute database and key paths.")
        if not database.exists():
            if not key.exists():
                private_write(key, AESGCM.generate_key(bit_length=256))
            private_write(database, b"")
        self.writers = Lock()
        self.database = database
        self.cipher = AESGCM(key.read_bytes())
        self.dummy_hash = HASH.hash(secrets.token_urlsafe())
        with self.connect() as db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if not version and not db.execute("SELECT 1 FROM sqlite_master").fetchone():
                db.executescript("BEGIN IMMEDIATE;\n" + SCHEMA)
                db.execute("INSERT INTO key_check VALUES (?)", (self.seal("marker", b"artha"),))
            elif version != 1:
                raise RuntimeError("Unrecognized database. Use a dedicated workspace database.")
            marker = db.execute("SELECT marker FROM key_check").fetchone()[0]
            if self.open("marker", marker) != b"artha":
                raise RuntimeError("Unexpected database marker")
            db.commit()
            db.execute("PRAGMA journal_mode=WAL")

    @contextmanager
    def connect(self, write=False):
        # mode=rw prevents silently creating a replacement after a disk loss.
        # Avoid SQLite busy-handler backoff under simultaneous writes from this service.
        # BEGIN IMMEDIATE remains the cross-process authority for quota checks.
        with self.writers if write else nullcontext(), closing(sqlite3.connect(
            self.database.as_uri() + "?mode=rw", uri=True, timeout=5
        )) as db, db:
            db.execute("PRAGMA foreign_keys=ON")
            if write:
                db.execute("BEGIN IMMEDIATE")
            yield db

    def seal(self, purpose, content):
        nonce = os.urandom(12)
        return nonce + self.cipher.encrypt(nonce, content, purpose.encode())

    def open(self, purpose, content):
        return self.cipher.decrypt(content[:12], content[12:], purpose.encode())

    def authenticate(self, action, handle, password, recovery=None):
        """Hash outside writer lock, then guard against concurrent resets."""
        owner = uuid4().hex
        new_code = secrets.token_urlsafe(32) if action != "login" else None
        session = secrets.token_urlsafe(32)
        if action == "login":
            with self.connect() as db:
                found = db.execute("SELECT password FROM accounts WHERE handle=?", (handle,)).fetchone()
            try:
                HASH.verify(found[0] if found else self.dummy_hash, password)
            except VerifyMismatchError:
                raise InvalidCredentials from None
            if not found:
                raise InvalidCredentials
            encoded = found[0]
        else:
            encoded = HASH.hash(password)
        now = int(time.time())
        with self.connect(True) as db:
            if action == "register":
                if db.execute("SELECT count(*) FROM accounts").fetchone()[0] >= 512:
                    raise DatasetLimitExceeded("Local account limit reached.")
                try:
                    db.execute("INSERT INTO accounts VALUES (?,?,?,?)", (owner, handle, encoded, digest(new_code)))
                except sqlite3.IntegrityError:
                    raise InvalidCredentials from None
            else:
                if action == "recover":
                    updated = db.execute("""
                        UPDATE accounts SET password=?,recovery=? WHERE handle=? AND recovery=?
                    """, (encoded, digest(new_code), handle, digest(recovery)))
                    if not updated.rowcount:
                        raise InvalidCredentials
                row = db.execute("SELECT owner FROM accounts WHERE handle=? AND password=?", (handle, encoded)).fetchone()
                if not row:
                    raise InvalidCredentials
                owner = row[0]
                if action == "recover":
                    db.execute("DELETE FROM sessions WHERE owner=?", (owner,))
            db.execute("DELETE FROM sessions WHERE expires<=?", (now,))
            db.execute("""DELETE FROM sessions WHERE rowid IN
                (SELECT rowid FROM sessions WHERE owner=? ORDER BY expires DESC,rowid DESC LIMIT -1 OFFSET 7)""",
                       (owner,))
            db.execute("INSERT INTO sessions VALUES (?,?,?)", (digest(session), owner, now + SESSION_SECONDS))
        return session, new_code

    def identify(self, token):
        with self.connect() as db:
            return db.execute("""SELECT owner,handle FROM sessions JOIN accounts USING(owner)
                 WHERE digest=? AND expires>?""", (digest(token), int(time.time()))).fetchone()

    def revoke(self, token, all_sessions=False):
        with self.connect(True) as db:
            if all_sessions:
                db.execute("""DELETE FROM sessions WHERE owner IN
                    (SELECT owner FROM sessions WHERE digest=? AND expires>?)""", (digest(token), int(time.time())))
            else:
                db.execute("DELETE FROM sessions WHERE digest=?", (digest(token),))

    def create(self, owner, name, count, raw, roles=None):
        size = len(raw)
        if not 0 < size <= MAX_DATASET_BYTES:
            raise DatasetLimitExceeded("Choose a non-empty CSV up to 1 MiB.")
        key = uuid4().hex
        meta = dict(name=name, rows=count)
        prefix = f"{owner}/{key}"
        payload = self.seal(prefix, raw)
        metadata = self.seal(prefix + "/meta", json.dumps(dict(**meta, roles=roles)).encode())
        with self.connect(True) as db:
            for where, params, cap, max_count in [
                ("WHERE owner=?", (owner,), MAX_OWNER_BYTES, MAX_OWNER_DATASETS),
                ("", (), MAX_TOTAL_BYTES, MAX_TOTAL_DATASETS)
            ]:
                n, used = db.execute("SELECT count(*), IFNULL(sum(size),0) FROM datasets " + where, params).fetchone()
                if n >= max_count or size + used > cap:
                    raise DatasetLimitExceeded("Dataset quota exceeded. Remove an older upload or contact the operator.")
            db.execute("INSERT INTO datasets VALUES (?,?,?,?,?)", (owner, key, metadata, payload, size))
        return dict(id=key, **meta)

    def listing(self, owner):
        with self.connect() as db:
            return [dict(id=k, name=meta["name"], rows=meta["rows"]) for k, m in
                    db.execute("SELECT id,metadata FROM datasets WHERE owner=? ORDER BY rowid DESC", (owner,))
                    for meta in [json.loads(self.open(f"{owner}/{k}/meta", m))]]

    @staticmethod
    def check(db, owner, key):
        if key != 'sample' and not db.execute("SELECT 1 FROM datasets WHERE owner=? AND id=?", (owner, key)).fetchone():
            raise FileNotFoundError

    def load(self, owner, key, cached):
        with self.connect() as db:
            if cached:
                self.check(db, owner, key)
                return
            row = db.execute("SELECT payload,metadata FROM datasets WHERE owner=? AND id=?", (owner, key)).fetchone()
            if not row:
                raise FileNotFoundError
        return self.open(f"{owner}/{key}", row[0]), json.loads(self.open(f"{owner}/{key}/meta", row[1]))

    def delete(self, owner, key):
        with self.connect(True) as db:
            if not db.execute("DELETE FROM datasets WHERE owner=? AND id=?", (owner, key)).rowcount:
                raise FileNotFoundError

    def save(self, owner, key, title, plan):
        entry = dict(title=title, plan=plan)
        payload = json.dumps(entry, ensure_ascii=False).encode()
        if len(payload) > 8192:
            raise DatasetLimitExceeded("Saved analysis exceeds 8 KiB.")
        sid = uuid4().hex
        with self.connect(True) as db:
            self.check(db, owner, key)
            if db.execute("SELECT count(*) FROM saved WHERE owner=? AND id!='lens-history'", (owner,)).fetchone()[0] >= 64:
                raise DatasetLimitExceeded("Remove a saved analysis before saving another.")
            if db.execute("SELECT count(*) FROM saved WHERE id!='lens-history'").fetchone()[0] >= 2048:
                raise DatasetLimitExceeded("Service limit exceeded. Contact the operator.")
            db.execute("INSERT INTO saved VALUES(?,?,?,?)",
                       (owner, key, sid, self.seal(f"{owner}/{key}/{sid}", payload)))
        return dict(id=sid, **entry)

    def saved(self, owner, key):
        with self.connect() as db:
            self.check(db, owner, key)
            return [dict(id=sid, **json.loads(self.open(f"{owner}/{key}/{sid}", body))) for sid, body in
                    db.execute("SELECT id,body FROM saved WHERE owner=? AND dataset=? AND id!='lens-history' ORDER BY rowid DESC",
                               (owner, key))]

    def forget(self, owner, key, sid):
        with self.connect(True) as db:
            if not db.execute("DELETE FROM saved WHERE owner=? AND dataset=? AND id=?", (owner, key, sid)).rowcount:
                raise FileNotFoundError

    def history(self, owner, key, item=None):
        """One bounded encrypted dialogue per immutable snapshot, rewrapped with saved plans."""
        purpose = f"{owner}/{key}/lens-history"
        with self.connect(item is not None) as db:
            self.check(db, owner, key)
            row = db.execute("SELECT body FROM saved WHERE owner=? AND dataset=? AND id='lens-history'",
                             (owner,key)).fetchone()
            entries = json.loads(self.open(purpose,row[0])) if row else []
            if item is not None:
                entries = [item, *entries][:20]
                while len(json.dumps(entries).encode()) > 49152:
                    entries.pop()
                db.execute("INSERT OR REPLACE INTO saved VALUES(?,?,'lens-history',?)",
                           (owner,key,self.seal(purpose,json.dumps(entries).encode())))
            return entries
