# Artha local edition

The local edition runs the compiled workspace and its API at [127.0.0.1:4173](http://127.0.0.1:4173). Use a trusted, single-user machine. Keep it off tunnels, reverse proxies, shared hosts and the public internet. Browser cookies on a host can be sent to other ports. Close untrusted local services before signing in. Stop Artha with Ctrl+C.

## Start with the examples

Extract the kit into a new folder. From PowerShell in the extracted directory, use Python 3.13 with SQLite serialization support. The first installation needs internet access to download Python packages. After setup the analytics run locally. If running from Git, first build the UI as described in the repository README.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python -m pip check
.\.venv\Scripts\python -m backend.local
```

Open the address above. Choose Student performance, ask **Average score by subject**, then **where score > 60**. The default mode has no accounts and uses only the three bundled examples. Stop the process before changing modes.

## Create a private workspace

Use three separate existing private directories outside the application, web roots and synced folders. Restrict their NTFS permissions to your account. Use encrypted disks and keep a protected offline copy of the key. Choose a backup destination on a different device. The example paths below must match actual storage on your machine.

```powershell
$env:ARTHA_DATABASE = 'D:\ArthaData\workspace.sqlite3'
$env:ARTHA_KEY_FILE = 'E:\ArthaKeys\workspace.key'
$env:ARTHA_BACKUP_DIR = 'F:\ArthaBackups\workspace-v1'
.\.venv\Scripts\python -m backend.local --private --init
```

Use **--init** only once for a new installation. The key and database must be absent and the backup directory empty. Click Import your data, create a local account, keep the recovery code safe and choose a UTF-8 CSV or a plain single-sheet XLSX of up to 1 MiB. Review the first rows and field types, then click Import file. XLSX imports store a normalized table. Keep originals separately. The last 20 private questions can be reopened in Lens history. See recovery.md for supported operations and limitations. Private mode includes the marketing example and your own datasets. The two synthetic examples are in sample mode.

## Restart and recover

Set the same three variables in each new shell. Check the drives are mounted. Run the command below to reopen the existing vault.

```powershell
.\.venv\Scripts\python -m backend.local --private
```

The scheduler checks for a backup at startup and every 15 minutes while running. It creates a snapshot if there is none or the latest is at least a day old. A first snapshot can precede your first import. After important changes, make a manual backup in a separate location. Test restoration with the matching key before relying on it. A recovery code cannot recover a lost encryption key. See the operations guide for manual backups, retention, restore and rotation. The local launcher uses port 4173 for both client and API.

Use synthetic data until you have verified your own file permissions, encrypted storage, trusted host and recovery process. The archive contains no database, account or key.
