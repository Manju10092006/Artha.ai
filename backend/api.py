"""Artha workspace. Hosted data is limited to the bundled public examples."""
from collections import OrderedDict, deque
from contextlib import asynccontextmanager
from dataclasses import dataclass
import json
import logging
import os
from pathlib import Path
import re
import secrets
import sqlite3
from threading import BoundedSemaphore, Event, Lock, Thread
import time
from typing import Annotated, Literal
from backend import intelligence, lens, excel

from cryptography.exceptions import InvalidTag
from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartParser

from backend import analysis, recovery, examples
from backend.owner_dataset_store import MAX_DATASET_BYTES, DatasetLimitExceeded
from backend.vault import InvalidCredentials, SESSION_SECONDS, Vault

log = logging.getLogger("uvicorn.error")
COOKIE = "artha_session"
LOCAL = re.compile(r"(?:localhost|127\.0\.0\.1|\[::1\])(?::[0-9]{1,5})?")
PASSWORD_SLOTS = BoundedSemaphore(3)
COMPUTE_SLOTS = BoundedSemaphore(4)


class Limits:
    def __init__(self):
        self.events = OrderedDict()
        self.lock = Lock()

    def charge(self, key, cap=180, seconds=60):
        with self.lock:
            now = time.monotonic()
            window = self.events.setdefault(key, deque())
            self.events.move_to_end(key)
            if len(self.events) > 4096:
                self.events.popitem(last=False)
            while window and window[0] <= now - seconds:
                window.popleft()
            if len(window) >= cap:
                raise HTTPException(429, "Too many requests. Please wait before trying again.",
                                    headers={"Retry-After": str(1 + int(seconds + window[0] - now))})
            window.append(now)


class Snapshots:
    """Cache immutable private parses. Always authorize even on hit."""
    def __init__(self):
        self.entries = OrderedDict()
        self.lock = Lock()

    def remove(self, owner, key):
        with self.lock:
            self.entries.pop((owner, key), None)

    def put(self, owner, key, dataset):
        profile = dataset.profile()
        weight = profile["rows"] * len(profile["columns"])
        with self.lock:
            self.entries[owner, key] = dataset, weight
            while len(self.entries) > 128 or sum(i[1] for i in self.entries.values()) > 500_000:
                self.entries.popitem(last=False)

    def get(self, vault, owner, key):
        with self.lock:
            item = self.entries.get((owner, key))
            if item:
                self.entries.move_to_end((owner, key))
        data = vault.load(owner, key, cached=bool(item))
        if item:
            return item[0]
        raw, meta = data
        with COMPUTE_SLOTS:
            dataset = analysis.parse(raw, meta["roles"])
        self.put(owner, key, dataset)
        return dataset


@asynccontextmanager
async def lifespan(app):
    state = app.state
    state.vault = None
    state.cache = Snapshots()
    state.limits = Limits()
    state.pending = 0
    if os.getenv("ARTHA_DATASET_MODE") == "local-development":
        if os.getenv("RENDER") or os.getenv("VERCEL"):
            raise RuntimeError("Local accounts are not available on hosted services.")
        state.vault = Vault(Path(os.environ["ARTHA_DATABASE"]), Path(os.environ["ARTHA_KEY_FILE"]))
    state.examples = examples.examples() if state.vault is None else {}
    state.sample = analysis.sample()
    state.public = dict(id="sample", name="Marketing campaigns", rows=state.sample.profile()["rows"])
    worker = None
    directory = os.getenv("ARTHA_BACKUP_DIR")
    if state.vault and directory:
        folder = Path(directory)
        if not folder.is_absolute() or not folder.is_dir():
            raise RuntimeError("ARTHA_BACKUP_DIR must be an existing absolute directory.")
        stop = Event()
        worker = Thread(target=recovery.schedule, args=(state.vault, folder, stop), name="backup", daemon=True)
        worker.start()
    try:
        yield
    finally:
        if worker:
            stop.set()
            await run_in_threadpool(worker.join, 10)
        state.cache = state.vault = None


app = FastAPI(title="Artha", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


def error(status, detail):
    return JSONResponse({"detail": detail}, status_code=status)


@app.exception_handler(RequestValidationError)
async def bad_request(request, exc):
    return error(422, "Check the request fields, types and lengths.")


@app.exception_handler(InvalidTag)
@app.exception_handler(sqlite3.Error)
async def unavailable(request, exc):
    return error(503, "Workspace storage unavailable. Contact the operator.")


@app.exception_handler(FileNotFoundError)
async def missing(request, exc):
    return error(404, "Dataset or saved analysis not found.")


@app.exception_handler(DatasetLimitExceeded)
async def exceeded(request, exc):
    return error(413, str(exc))


@app.exception_handler(ValueError)
async def invalid(request, exc):
    if type(exc) is ValueError and exc.__traceback__:
        return error(422, str(exc))
    return error(422, "Check the input format.")


def loopback(request):
    return (request.client and request.client.host in {"127.0.0.1", "::1"}
            and LOCAL.fullmatch(request.headers.get("host", "").lower()))


def reject(request):
    path = request.url.path
    if path == "/health":
        return
    if not path.startswith("/api/"):
        return error(403, "Legacy routes disabled.")
    if request.method in {"POST", "DELETE", "PUT", "PATCH"}:
        if request.headers.get("x-artha") != "1" or request.headers.get("sec-fetch-site", "same-origin") != "same-origin":
            return error(403, "Use the same-origin workspace.")
        origin = request.headers.get("origin")
        if origin and origin != f"{request.url.scheme}://{request.headers.get('host')}":
            return error(403, "Unexpected request origin.")
    if request.method == "POST":
        is_upload = path in {"/api/datasets", "/api/inspect"}
        max_bytes = MAX_DATASET_BYTES + 8192 if is_upload else 16_384
        length = request.headers.get("content-length", "")
        if not re.fullmatch("[0-9]{1,9}", length) or "transfer-encoding" in request.headers:
            return error(411, "Provide a fixed-length request.")
        if int(length) > max_bytes:
            return error(413, "Request too large. Files must fit in 1 MiB.")
        if int(length):
            expected = "multipart/form-data" if is_upload else "application/json"
            if request.headers.get("content-type", "").split(";")[0].strip().lower() != expected:
                return error(415, f"Expected {expected}.")


@app.middleware("http")
async def boundary(request, call_next):
    start = time.perf_counter()
    rid = secrets.token_hex(8)
    response = reject(request)
    state = request.app.state
    if response is None:
        if getattr(state, "pending", 0) >= 160 and request.url.path != "/health":
            response = error(503, "Workspace busy. Try again shortly.")
        else:
            state.pending += 1
            try:
                response = await call_next(request)
            except Exception as exc:
                log.error(json.dumps(dict(request=rid, failure=type(exc).__name__)))
                response = error(500, "Unexpected workspace error.")
            finally:
                state.pending -= 1
    response.headers.update({
        "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
        "Referrer-Policy": "no-referrer", "Cross-Origin-Resource-Policy": "same-origin",
        "X-Request-ID": rid,
    })
    route = request.scope.get("route")
    log.info(json.dumps(dict(request=rid, route=getattr(route, "path", "blocked"),
                             status=response.status_code, ms=round((time.perf_counter() - start)*1000, 1),
                             pending=getattr(state, "pending", 0))))
    return response


@app.get("/health")
def health(request: Request):
    vault = request.app.state.vault
    if vault:
        with vault.connect() as db:
            db.execute("SELECT 1 FROM key_check").fetchone()
    return {"status": "ok"}


@dataclass(frozen=True)
class Identity:
    vault: Vault | None
    owner: str | None
    user: str | None

    def require(self):
        if self.vault is None:
            raise HTTPException(403, "Private workspaces are disabled.")
        if not self.owner:
            raise HTTPException(401, "Sign in to access your private workspace.")
        return self.owner


def identity(request: Request):
    state = request.app.state
    vault = state.vault if loopback(request) else None
    token = request.cookies.get(COOKIE)
    account = vault.identify(token) if vault and token else None
    if account:
        state.limits.charge(("owner", account[0]))
    else:
        state.limits.charge(("visitor", request.client.host if request.client else ""), 600)
    return Identity(vault, *(account or (None, None)))


User = Annotated[Identity, Depends(identity)]


@app.get("/api/session")
def session(auth: User):
    return dict(user=auth.user, enabled=bool(auth.vault))


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Credentials(Input):
    username: str = Field(pattern=r"^[A-Za-z0-9_.-]{3,40}$")
    password: str = Field(min_length=12, max_length=128)


class Recover(Credentials):
    recovery: str = Field(min_length=32, max_length=64)


def sign_in(action, request, response, data):
    state = request.app.state
    if not state.vault or not loopback(request):
        raise HTTPException(403, "Private workspaces are disabled.")
    handle = data.username.lower()
    state.limits.charge("identity", 360, 300)
    state.limits.charge(("auth", handle), 10, 300)
    if not data.password.strip():
        raise HTTPException(422, "Choose a nonblank password.")
    try:
        with PASSWORD_SLOTS:
            token, code = state.vault.authenticate(action, handle, data.password, getattr(data, 'recovery', None))
    except InvalidCredentials:
        raise HTTPException(401, "Account unavailable or invalid credentials.") from None
    response.set_cookie(COOKIE, token, max_age=SESSION_SECONDS, httponly=True,
                        secure=request.url.scheme == "https", samesite="strict", path="/api")
    return dict(user=handle, enabled=True, recovery=code)


@app.post("/api/login")
def login(request: Request, response: Response, data: Credentials):
    return sign_in("login", request, response, data)


@app.post("/api/register")
def register(request: Request, response: Response, data: Credentials):
    return sign_in("register", request, response, data)


@app.post("/api/recover")
def recover(request: Request, response: Response, data: Recover):
    return sign_in("recover", request, response, data)


@app.post("/api/logout")
@app.post("/api/logout-all")
def logout(request: Request, response: Response, auth: User):
    if auth.owner:
        auth.vault.revoke(request.cookies[COOKIE], request.url.path.endswith("-all"))
    response.delete_cookie(COOKIE, path="/api", httponly=True, samesite="strict")
    return dict(user=None, enabled=bool(auth.vault))


@app.get("/api/datasets")
def datasets(request: Request, auth: User):
    private = auth.vault.listing(auth.owner) if auth.owner else []
    demos = [dict(id=key, name=label, rows=data.profile()["rows"], synthetic=True)
             for key, (label, data) in request.app.state.examples.items()]
    return [request.app.state.public, *demos, *private]


def store(cache, auth, name, raw, roles=None):
    if not 0 < len(raw) <= MAX_DATASET_BYTES:
        raise DatasetLimitExceeded("Upload a nonempty file up to 1 MiB.")
    with COMPUTE_SLOTS:
        raw = excel.normalize(raw,name)
        data = analysis.parse(raw, roles)
    meta = auth.vault.create(auth.owner, name, data.profile()["rows"], raw, roles)
    cache.put(auth.owner, meta["id"], data)
    names = [col["name"] for col in data.profile()["columns"]]
    return dict(**meta, columns=len(names), column_names=names)


class UploadParser(MultiPartParser):
    # The entire HTTP request is size-limited before parsing. Keep even
    # rejected oversized files in memory, never in plaintext temp storage.
    spool_max_size = MAX_DATASET_BYTES + 8192


@app.post("/api/datasets", status_code=201)
@app.post("/api/inspect")
async def upload(request: Request, auth: User):
    auth.require()
    parser = UploadParser(request.headers, request.stream(), max_files=1, max_fields=0)
    try:
        form = await parser.parse()
    except Exception:
        raise HTTPException(400, "Choose one CSV or XLSX file.") from None
    try:
        file = form.get("file")
        if not isinstance(file, UploadFile) or not file.filename:
            raise HTTPException(422, "Choose one CSV or XLSX file.")
        name = file.filename
        if (not name.lower().endswith((".csv",".xlsx")) or not name.isprintable()
                or len(name) > 128 or "/" in name or "\\" in name):
            raise HTTPException(422, "Use a CSV or XLSX filename up to 128 characters.")
        raw = await file.read(MAX_DATASET_BYTES + 1)
    finally:
        await form.close()
    if request.url.path == "/api/inspect":
        return await run_in_threadpool(inspect_table, name, raw)
    return await run_in_threadpool(store, request.app.state.cache, auth, name, raw)


def inspect_table(name, raw):
    with COMPUTE_SLOTS:
        raw = excel.normalize(raw, name)
        if len(raw)>MAX_DATASET_BYTES:
            raise DatasetLimitExceeded("Normalized table exceeds 1 MiB.")
        data=analysis.parse(raw)
        p=data.profile()
        return dict(rows=p["rows"],duplicates=p["duplicates"],
                    columns=[dict(name=c["name"],role=c["role"],missing=c["missing"]) for c in p["columns"]],
                    preview=[[x[:96] for x in row] for row in data.preview(limit=4)["rows"]])


class Revision(Input):
    roles: dict[str, str] = Field(min_length=1, max_length=100)


@app.post("/api/datasets/{key}/revise", status_code=201)
def revise(request: Request, auth: User, key: str, data: Revision):
    owner = auth.require()
    raw, meta = auth.vault.load(owner, key, cached=False)
    name = Path(meta["name"]).stem[:114] + " (revised).csv"
    return store(request.app.state.cache, auth, name, raw, data.roles)


@app.delete("/api/datasets/{key}")
def remove(request: Request, auth: User, key: str):
    owner = auth.require()
    auth.vault.delete(owner, key)
    request.app.state.cache.remove(owner, key)
    return {"deleted": True}


def dataset(request: Request, auth: User, key: str):
    state = request.app.state
    if key == "sample":
        return state.sample
    if key in state.examples:
        return state.examples[key][1]
    return state.cache.get(auth.vault, auth.require(), key)


Data = Annotated[analysis.Dataset, Depends(dataset)]


@app.get("/api/datasets/{key}")
def profile(data: Data):
    return data.profile()


@app.get("/api/datasets/{key}/preview")
def preview(data: Data, offset: int = Query(0, ge=0), limit: int = Query(25, ge=1, le=100),
            search: str = Query("", max_length=128), missing: str | None = Query(None, max_length=96)):
    with COMPUTE_SLOTS:
        return data.preview(offset, limit, search, missing or None)


class Analysis(Input):
    question: str | None = Field(None, min_length=1, max_length=1000)
    plan: dict | None = None
    previous: dict | None = None


@app.post("/api/datasets/{key}/analyze")
def analyze(data: Data, body: Analysis):
    with COMPUTE_SLOTS:
        return data.analyze(body.question, body.plan, body.previous)


class Saved(Input):
    title: str = Field(min_length=1, max_length=160)
    plan: dict


@app.get("/api/datasets/{key}/saved")
def saved(auth: User, key: str):
    owner = auth.require()
    return auth.vault.saved(owner, key)


@app.post("/api/datasets/{key}/saved", status_code=201)
def save(auth: User, key: str, data: Data, body: Saved):
    owner = auth.require()
    if not body.title.strip():
        raise HTTPException(422, "Choose a title.")
    with COMPUTE_SLOTS:
        result = data.analyze(plan=body.plan)
    return auth.vault.save(owner, key, body.title.strip(), result["plan"])


@app.delete("/api/datasets/{key}/saved/{sid}")
def forget(auth: User, key: str, sid: str):
    owner = auth.require()
    auth.vault.forget(owner, key, sid)
    return {"deleted": True}


class Scope(Input):
    filters: list[dict] = Field(default_factory=list, max_length=4)
    measure: str | None = Field(None, max_length=96)


class Scenario(Scope):
    percent: float = Field(ge=-100,le=500,allow_inf_nan=False)
    aggregation: Literal["sum","mean"] | None = None


class Forecast(Scope):
    calendar: str = Field(min_length=1,max_length=96)
    grain: Literal["day","month"] = "day"
    horizon: int = Field(default=5,ge=1,le=12)
    aggregation: Literal["sum","mean"] | None = None


class Dialogue(Input):
    question: str = Field(min_length=1,max_length=512)
    previous: dict | None = None
    model: bool = False


@app.post("/api/datasets/{key}/lens")
def converse(data: Data, body: Dialogue, key: str, auth: User):
    with COMPUTE_SLOTS:
        response = lens.lens(data,body.question,body.previous,body.model)
    if auth.owner and key != "sample":
        results = response.get("results", [])
        auth.vault.history(auth.owner,key,dict(q=body.question,
            message=(results[-1]["answer"] if results else response.get("message",""))[:1024],
            plan=results[-1]["plan"] if results else None))
    return response


@app.get("/api/datasets/{key}/history")
def dialogue_history(auth: User, key: str):
    owner = auth.require()
    return auth.vault.history(owner,key)


@app.delete("/api/datasets/{key}/history")
def clear_history(auth: User, key: str):
    owner = auth.require()
    auth.vault.forget(owner,key,"lens-history")
    return {"deleted":True}


@app.post("/api/datasets/{key}/brief")
def overview(data: Data, body: Scope):
    with COMPUTE_SLOTS:
        return intelligence.brief(data,body.filters,body.measure)


@app.post("/api/datasets/{key}/scenario")
def simulate(data: Data, body: Scenario):
    with COMPUTE_SLOTS:
        return intelligence.scenario(data,body.measure,body.percent,body.filters,body.aggregation)


@app.post("/api/datasets/{key}/forecast")
def project(data: Data, body: Forecast):
    with COMPUTE_SLOTS:
        return intelligence.forecast(data,body.measure,body.calendar,body.grain,body.horizon,body.filters,body.aggregation)
