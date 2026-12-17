"""Online encrypted snapshots, non-overwriting restore and offline key rotation."""
import argparse
from contextlib import closing
from datetime import datetime, timezone
import logging
import os
from pathlib import Path
import re
import sqlite3
import time

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from backend.vault import Vault, private_write

CONTEXT = "artha-backup-v1"
NAME = re.compile(r"artha-[0-9]{8}T[0-9]{12}Z\.artha-backup")


def verify(db):
    if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)] or db.execute("PRAGMA foreign_key_check").fetchone():
        raise RuntimeError("Snapshot failed integrity check.")


def backup(vault, directory):
    if not directory.is_absolute() or not directory.is_dir():
        raise RuntimeError("Choose an existing, private absolute backup directory.")
    with vault.connect() as source, closing(sqlite3.connect(":memory:")) as snapshot:
        source.backup(snapshot)
        with snapshot:
            snapshot.execute("DELETE FROM sessions")
        verify(snapshot)
        encrypted = vault.seal(CONTEXT, snapshot.serialize())
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    target = directory / f"artha-{stamp}.artha-backup"
    private_write(target, encrypted)
    vault.open(CONTEXT, target.read_bytes())
    return target


def restore(archive, key, destination):
    if not destination.is_absolute() or any(Path(str(destination) + suffix).exists()
                                            for suffix in ("", "-wal", "-shm", "-journal")):
        raise FileExistsError("Choose a fresh absolute database path.")
    data = archive.read_bytes()
    plain = AESGCM(key.read_bytes()).decrypt(data[:12], data[12:], CONTEXT.encode())
    private_write(destination, plain)
    restored = Vault(destination, key)
    with restored.connect(True) as db:
        verify(db)
        db.execute("DELETE FROM sessions")
    return restored


def rotate(restored, new_key):
    """Only run on an isolated, restored copy, before starting the service."""
    if not new_key.is_absolute():
        raise ValueError("Specify an absolute path for a new key.")
    private_write(new_key, AESGCM.generate_key(bit_length=256))
    old = restored.cipher
    new = AESGCM(new_key.read_bytes())

    def rewrap(purpose, value):
        nonce = os.urandom(12)
        context = purpose.encode()
        return nonce + new.encrypt(nonce, old.decrypt(value[:12], value[12:], context), context)

    with restored.connect(True) as db:
        db.create_function("rewrap", 2, rewrap)
        db.execute("UPDATE key_check SET marker=rewrap('marker',marker)")
        db.execute("""UPDATE datasets SET payload=rewrap(owner||'/'||id,payload),
                       metadata=rewrap(owner||'/'||id||'/meta',metadata)""")
        db.execute("UPDATE saved SET body=rewrap(owner||'/'||dataset||'/'||id,body)")
        verify(db)
    restored.cipher = new


def schedule(vault, directory, stop):
    """One daily archive per running local service. Explicit opt-in to retention."""
    log = logging.getLogger("uvicorn.error")
    while not stop.is_set():
        try:
            archives = sorted(p for p in directory.iterdir() if NAME.fullmatch(p.name) and p.is_file())
            if not archives or time.time() - archives[-1].stat().st_mtime >= 86400:
                backup(vault, directory)
                log.info('{"backup":"completed"}')
                for expired in archives[:-6]:
                    if not expired.is_symlink():
                        vault.open(CONTEXT, expired.read_bytes())
                        expired.unlink()
        except Exception as exc:
            log.error('{"backup":"failed","kind":"%s"}', type(exc).__name__)
        stop.wait(900)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    save = commands.add_parser("backup")
    save.add_argument("directory", type=Path)
    load = commands.add_parser("restore")
    load.add_argument("archive", type=Path)
    load.add_argument("destination", type=Path)
    load.add_argument("--rotate-to", type=Path)
    args = parser.parse_args()
    key = Path(os.environ["ARTHA_KEY_FILE"])
    if args.action == "backup":
        database = Path(os.environ["ARTHA_DATABASE"])
        if not database.is_file():
            raise FileNotFoundError("Expected an existing database.")
        print(backup(Vault(database, key), args.directory))
    else:
        restored = restore(args.archive, key, args.destination)
        if args.rotate_to is not None:
            rotate(restored, args.rotate_to)
        print("Restored into an isolated database. Sign in again to verify data.")


if __name__ == "__main__":
    main()
