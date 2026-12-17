"""Local, single-service dataset storage. Not wired to an HTTP route."""

from contextlib import closing
from pathlib import Path
import sqlite3
from uuid import UUID, uuid4

MAX_DATASET_BYTES = 1024 * 1024
MAX_OWNER_BYTES = 4 * MAX_DATASET_BYTES
MAX_TOTAL_BYTES = 32 * MAX_DATASET_BYTES
MAX_OWNER_DATASETS = 16
MAX_TOTAL_DATASETS = 256


class DatasetLimitExceeded(ValueError):
    """The upload is empty or a configured storage limit would be exceeded."""


class OwnerDatasetStore:
    """Accept a verified server-side owner UUID; caller authenticates it first."""

    def __init__(self, database: Path):
        self._database = database
        with closing(self._connect()) as db, db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS owner_dataset_v1 (
                    owner_id TEXT NOT NULL,
                    dataset_id TEXT NOT NULL,
                    contents BLOB NOT NULL CHECK(length(contents) BETWEEN 1 AND 1048576),
                    PRIMARY KEY (owner_id, dataset_id)
                )
            """)

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self._database, timeout=5)

    @staticmethod
    def _uuid(value: UUID) -> str:
        if not isinstance(value, UUID):
            raise TypeError("Expected a server-side UUID")
        return value.hex

    def create(self, owner_id: UUID, contents: bytes) -> UUID:
        owner = self._uuid(owner_id)
        if not isinstance(contents, bytes):
            raise TypeError("Expected bytes")
        size = len(contents)
        if not 0 < size <= MAX_DATASET_BYTES:
            raise DatasetLimitExceeded("Dataset must contain 1 byte to 1 MiB")
        dataset_id = uuid4()
        with closing(self._connect()) as db, db:
            # Serialize quota checks and insert across independent connections.
            db.execute("BEGIN IMMEDIATE")
            own_count, own_size = db.execute("""
                SELECT COUNT(*), COALESCE(SUM(length(contents)), 0)
                FROM owner_dataset_v1 WHERE owner_id = ?
            """, (owner,)).fetchone()
            if own_count >= MAX_OWNER_DATASETS or own_size + size > MAX_OWNER_BYTES:
                raise DatasetLimitExceeded("Owner dataset quota exceeded")
            total_count, total_size = db.execute("""
                SELECT COUNT(*), COALESCE(SUM(length(contents)), 0) FROM owner_dataset_v1
            """).fetchone()
            if total_count >= MAX_TOTAL_DATASETS or total_size + size > MAX_TOTAL_BYTES:
                raise DatasetLimitExceeded("Service dataset quota exceeded")
            db.execute("INSERT INTO owner_dataset_v1 VALUES (?, ?, ?)",
                       (owner, dataset_id.hex, contents))
        return dataset_id

    def get(self, owner_id: UUID, dataset_id: UUID) -> bytes | None:
        with closing(self._connect()) as db:
            row = db.execute("""
                SELECT contents FROM owner_dataset_v1 WHERE owner_id = ? AND dataset_id = ?
            """, (self._uuid(owner_id), self._uuid(dataset_id))).fetchone()
            return row[0] if row else None
