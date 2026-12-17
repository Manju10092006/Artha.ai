"""Closed-model HTTP benchmark. Always starts its own disposable loopback API."""
import asyncio
import json
import math
import multiprocessing as mp
import os
import platform
import secrets
import socket
import sqlite3
import ssl
import sys
import tempfile
import threading
import time
from collections import Counter, defaultdict
from contextlib import AsyncExitStack, closing
from datetime import datetime
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path

import httpx
import psutil
import uvicorn

ROOT = Path(__file__).resolve().parents[1]
USERS = 100
ROWS = 250
P95_BUDGET_MS = {
    "register": 3000, "upload": 3000, "list": 1000, "profile": 1000,
    "preview": 1000, "inventory": 3000, "switch": 1000, "marketing": 3000, "filtered": 3000,
}


def serve(database, ready, stop, peak_pending):
    """Bind in the child, report only its assigned local port and stop gracefully."""
    os.environ.pop("ARTHA_BACKUP_DIR", None)
    os.environ.update(ARTHA_DATASET_MODE="local-development", ARTHA_DATABASE=str(database),
                      ARTHA_KEY_FILE=str(database.with_suffix(".key")))
    sys.path.insert(0, str(ROOT))
    from backend.api import app
    if "/api/register" not in {getattr(r, "path", None) for r in app.routes}:
        raise RuntimeError("Expected the new workspace API")
    config = uvicorn.Config(app, host="127.0.0.1", port=0, proxy_headers=False,
                            access_log=False, log_level="warning", workers=1)
    server = uvicorn.Server(config)

    def observe():
        while not stop.wait(.01):
            peak_pending.value = max(peak_pending.value, getattr(app.state, "pending", 0))
        server.should_exit = True

    threading.Thread(target=observe, daemon=True).start()
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        ready.send(listener.getsockname()[1])
        server.run(sockets=[listener])


def summarize(samples):
    times = sorted(t for t, _ in samples)
    errors = Counter(error for _, error in samples if error)
    return dict(requests=len(times), errors=dict(errors), **{
        f"p{n}_ms": round(times[math.ceil(len(times) * n / 100) - 1], 1)
        for n in (50, 95, 99)
    })


class Measurements:
    def __init__(self, process):
        self.process = process
        self.operations = defaultdict(list)
        self.active = 0
        self.phases = {}

    async def request(self, client, op, endpoint, check, **params):
        self.active += 1
        self.peak = max(self.peak, self.active)
        started = time.perf_counter()
        failure = None
        data = None
        try:
            method = "POST" if params else "GET"
            response = await asyncio.wait_for(
                client.request(method, "/api/" + endpoint, **params), timeout=12
            )
            if not response.is_success:
                failure = str(response.status_code)
            else:
                data = response.json()
                if not check(data):
                    failure = "unexpected_result"
        except (TimeoutError, httpx.TimeoutException):
            failure = "timeout"
        except (httpx.HTTPError, KeyError, ValueError, TypeError, IndexError) as exc:
            failure = type(exc).__name__
        finally:
            self.active -= 1
        sample = ((time.perf_counter() - started) * 1000, failure)
        self.operations[op].append(sample)
        self.samples.append(sample)
        return None if failure else data

    def cpu_seconds(self):
        cpu = self.process.cpu_times()
        return cpu.user + cpu.system

    async def phase(self, label, users, task):
        self.peak = 0
        self.samples = []
        start_cpu = self.cpu_seconds()
        start = time.perf_counter()
        pending = asyncio.gather(*(task(i) for i in range(users)))
        peak_rss = 0
        while not pending.done():
            peak_rss = max(peak_rss, self.process.memory_info().rss)
            await asyncio.wait([pending], timeout=.10)
        await pending
        elapsed = time.perf_counter() - start
        result = dict(vus=users, peak_in_flight=self.peak, seconds=round(elapsed, 2),
                      req_s=round(len(self.samples) / elapsed, 2),
                      cpu_cores=round((self.cpu_seconds() - start_cpu) / elapsed, 2),
                      peak_rss_mib=round(peak_rss / 2**20, 1), **summarize(self.samples))
        self.phases[label] = result
        print(label, result, file=sys.stderr, flush=True)


def inventory(user):
    rows = ["SKU,Category,Units"]
    totals = Counter()
    for j in range(ROWS):
        category = ("Tools", "Books", "Appliances", "Apparel")[j % 4]
        units = user + j % 19 + 1
        totals[category] += units
        rows.append(f"{user:03}-{j:04},{category},{units}")
    return ("\n".join(rows) + "\n").encode(), totals


async def run(url, server):
    stats = Measurements(server)
    clients = []
    datasets = {}
    fixtures = [inventory(i) for i in range(USERS)]
    # Password hashing is intentionally expensive. Avoid an artificial login storm.
    admission = asyncio.Semaphore(3)

    async def register(i):
        handle = f"benchmark-{i:03}"
        async with admission:
            await stats.request(clients[i], "register", "register", lambda x: x["user"] == handle,
                                json={"username": handle, "password": secrets.token_urlsafe(24)})

    async def upload(i):
        result = await stats.request(
            clients[i], "upload", "datasets", lambda x: x["rows"] == ROWS and bool(x["id"]),
            files={"file": ("inventory.csv", fixtures[i][0], "text/csv")}
        )
        if result:
            datasets[i] = result["id"]

    async def journey(i, repetitions=1, think=.15):
        if i not in datasets:
            return
        own = "datasets/" + datasets[i]
        for _ in range(repetitions):
            await stats.request(clients[i], "list", "datasets",
                                lambda x: sorted(r["id"] for r in x) == sorted(["sample", datasets[i]]))
            await asyncio.sleep(think)
            await stats.request(clients[i], "profile", own, lambda x: x["rows"] == ROWS)
            await asyncio.sleep(think)
            await stats.request(clients[i], "preview", own + "/preview?offset=20&limit=15",
                                lambda x: x["total"] == ROWS and len(x["rows"]) == 15
                                and x["rows"][0][0] == f"{i:03}-0020")
            await asyncio.sleep(think)
            await stats.request(clients[i], "inventory", own + "/analyze",
                                lambda x: len(x["points"]) == 4 and
                                {p["label"]: p["value"] for p in x["points"]} == fixtures[i][1],
                                json={"question": "Sum of Units by Category"})
            await asyncio.sleep(think)
            await stats.request(clients[i], "switch", "datasets/sample", lambda x: x["rows"] == 55555)
            await asyncio.sleep(think)
            await marketing(i)
            await asyncio.sleep(think)

    async def marketing(i):
        await stats.request(clients[i], "marketing", "datasets/sample/analyze",
                            lambda x: x["points"][0]["value"] == 260445757
                            and len(x["points"]) == 1 and x["used"] == 55555,
                            json={"plan": {"op": "sum", "measure": "Clicks"}})

    async def filtered(i):
        # A separate uncached sample computation, checked against an independent CSV sum.
        condition = {"op": "gt", "column": "Clicks", "value": "5000"}
        await stats.request(clients[i], "filtered", "datasets/sample/analyze",
                            lambda x: x["points"][0]["value"] == 173099374
                            and len(x["points"]) == 1 and x["used"] == 21500,
                            json={"plan": {"op": "sum", "measure": "Clicks", "filters": [condition]}})

    async with AsyncExitStack() as stack:
        # Isolate cookies and connection pools. Ignore ambient proxy settings.
        context = ssl.create_default_context()
        for _ in range(USERS):
            clients.append(await stack.enter_async_context(httpx.AsyncClient(
                base_url=url, verify=context, trust_env=False, headers={"X-Artha": "1"}, timeout=12)))
        for _ in range(300):
            if not server.is_running():
                raise RuntimeError("API failed to start")
            try:
                response = await clients[0].get("/api/session")
                if not response.raise_for_status().json()["enabled"]:
                    raise RuntimeError("Private workspace did not initialize")
                break
            except httpx.ConnectError:
                await asyncio.sleep(.1)
        else:
            raise RuntimeError("Server startup timeout")
        await stats.phase("accounts", USERS, register)
        await stats.phase("ingest", USERS, upload)
        if len(datasets) == USERS:
            await stats.phase("normal", 10, journey)
            await stats.phase("growth", 50, journey)
            await stats.phase("sustained", USERS, lambda i: journey(i, 5, 1))
            await stats.phase("spike", USERS, marketing)
            await stats.phase("filtered", USERS, filtered)
            await stats.phase("recovery", 10, journey)

    operations = {op: summarize(rows) for op, rows in stats.operations.items()}
    breaches = [op for op, budget in P95_BUDGET_MS.items() if op not in operations
                or operations[op]["errors"] or operations[op]["p95_ms"] > budget]
    return dict(phases=stats.phases, operations=operations, breaches=breaches,
                bytes_uploaded=sum(len(x[0]) for x in fixtures), uploaded=len(datasets))


def main():
    started = datetime.now().astimezone().isoformat(timespec="seconds")
    sources = [ROOT / "backend" / f"{name}.py" for name in
               ("api", "vault", "analysis", "analytical_plan", "question", "owner_dataset_store")]
    sources.extend((Path(__file__).resolve(), ROOT / "data" / "marketing_data.csv"))
    checksums = {
        path.relative_to(ROOT).as_posix(): sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
        for path in sources
    }
    context = mp.get_context("spawn")
    receiver, sender = context.Pipe(duplex=False)
    stop = context.Event()
    peak_pending = context.Value("I", 0)
    with tempfile.TemporaryDirectory(prefix="artha-bench-") as directory:
        database = Path(directory) / "workspace.sqlite3"
        child = context.Process(target=serve, args=(database, sender, stop, peak_pending), daemon=True)
        child.start()
        sender.close()
        try:
            if not receiver.poll(60):
                raise RuntimeError("API startup timeout")
            port = receiver.recv()
            results = asyncio.run(run(f"http://127.0.0.1:{port}", psutil.Process(child.pid)))
        finally:
            stop.set()
            child.join(10)
            if child.is_alive():
                child.terminate()
                child.join(5)
        if child.exitcode != 0:
            raise RuntimeError("Unclean API shutdown")
        results["peak_pending"] = peak_pending.value
        with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as db:
            results["database"] = {
                "check": db.execute("PRAGMA integrity_check").fetchall(),
                "records": db.execute("SELECT count(*) FROM datasets").fetchone()[0],
                "bytes": database.stat().st_size,
            }
    results["host"] = dict(
        platform=platform.platform(), cpu=platform.processor(), cores=psutil.cpu_count(False),
        logical=psutil.cpu_count(), ram_gib=round(psutil.virtual_memory().total / 2**30, 1),
        python=platform.python_version(), sqlite=sqlite3.sqlite_version, uvicorn=uvicorn.__version__,
        httpx=httpx.__version__, psutil=psutil.__version__
    )
    results["packages"] = {name: version(name) for name in (
        "fastapi", "starlette", "argon2-cffi", "cryptography", "python-multipart", "pydantic"
    )}
    results["started"] = started
    results["sha256_lf"] = checksums
    results["p95_budget_ms"] = P95_BUDGET_MS
    results["totals"] = {
        "requests": sum(row["requests"] for row in results["operations"].values()),
        "errors": sum(sum(row["errors"].values()) for row in results["operations"].values()),
        "timeouts": sum(row["errors"].get("timeout", 0) for row in results["operations"].values()),
    }
    print(json.dumps(results, indent=2), flush=True)
    return int(bool(results["breaches"]) or results["database"]["check"] != [("ok",)]
               or results["database"]["records"] != USERS)


if __name__ == "__main__":
    sys.exit(main())
