from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from uuid import uuid4

from backend.owner_dataset_store import (
    DatasetLimitExceeded, MAX_DATASET_BYTES, MAX_OWNER_DATASETS,
    MAX_TOTAL_BYTES, OwnerDatasetStore,
)


class OwnerDatasetStoreTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(TemporaryDirectory())
        self.path = Path(folder) / "dedicated-datasets.sqlite3"
        self.store = OwnerDatasetStore(self.path)
        self.owner = uuid4()

    def test_owner_scope_and_restart_do_not_overwrite_existing_data(self):
        contents = b"region,total\nNorth,2\n"
        key = self.store.create(self.owner, contents)
        reopened = OwnerDatasetStore(self.path)
        self.assertEqual(reopened.get(self.owner, key), contents)
        self.assertIsNone(reopened.get(uuid4(), key))
        self.assertIsNone(reopened.get(self.owner, uuid4()))
        self.assertNotEqual(reopened.create(self.owner, contents), key)
        self.assertEqual(self.store.get(self.owner, key), contents)

    def test_invalid_size_and_owner_type(self):
        for data in (b"", b"x" * (MAX_DATASET_BYTES + 1)):
            with self.assertRaises(DatasetLimitExceeded):
                self.store.create(self.owner, data)
        with self.assertRaises(TypeError):
            self.store.create(str(self.owner), b"fixture")

    def test_owner_record_limit_preserves_earlier_record(self):
        first = self.store.create(self.owner, b"first")
        for _ in range(MAX_OWNER_DATASETS - 1):
            self.store.create(self.owner, b"x")
        with self.assertRaises(DatasetLimitExceeded):
            self.store.create(self.owner, b"extra")
        self.assertEqual(self.store.get(self.owner, first), b"first")
        other = uuid4()
        self.assertEqual(self.store.get(other, self.store.create(other, b"x")), b"x")

    def test_concurrent_writes_cannot_exceed_owner_quota(self):
        one_mib = b"x" * MAX_DATASET_BYTES
        def create(_):
            try:
                return self.store.create(self.owner, one_mib)
            except DatasetLimitExceeded:
                return None
        with ThreadPoolExecutor(max_workers=6) as pool:
            keys = [key for key in pool.map(create, range(8)) if key is not None]
        self.assertEqual(len(keys), 4)
        self.assertTrue(all(self.store.get(self.owner, key) == one_mib for key in keys))

    def test_service_quota_applies_across_owners(self):
        block = b"x" * MAX_DATASET_BYTES
        for _ in range(MAX_TOTAL_BYTES // MAX_DATASET_BYTES):
            self.store.create(uuid4(), block)
        with self.assertRaises(DatasetLimitExceeded):
            self.store.create(uuid4(), b"x")
