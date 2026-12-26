"""One loopback server for the compiled Artha client and FastAPI service."""
import argparse
import os
from pathlib import Path
import re

from starlette.requests import Request
from starlette.responses import FileResponse, PlainTextResponse
import uvicorn

from backend.api import app, loopback

ROOT = Path(__file__).resolve().parents[1]
CLIENT = ROOT / "Admin-Dash-Board/Admin-Dash-Board/dist/public"
ASSET = re.compile(r"/assets/[a-zA-Z0-9_-]+\.(js|css|woff2?)")
HEADERS = {
    "Cache-Control": "no-store",
    "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                               "object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'",
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}


def configure(private, initialize):
    # Require an explicit choice even if the shell inherited developer settings.
    os.environ.pop("ARTHA_DATASET_MODE", None)
    if not private:
        if initialize:
            raise ValueError("Use --init only with --private.")
        return
    if os.getenv("VERCEL") or os.getenv("RENDER"):
        raise ValueError("Private mode requires a trusted local machine.")
    paths = []
    for name in ("ARTHA_DATABASE", "ARTHA_KEY_FILE", "ARTHA_BACKUP_DIR"):
        path = Path(os.getenv(name, ""))
        if not path.is_absolute() or path.is_symlink():
            raise ValueError(f"Set {name} to an absolute, non-symlink path.")
        path = path.resolve()
        if path.is_relative_to(ROOT) or not path.parent.is_dir():
            raise ValueError(f"Choose an existing directory outside Artha for {name}.")
        paths.append(path)
    db, key, backups = paths
    if not backups.is_dir() or len({db.parent, key.parent, backups}) != 3:
        raise ValueError("Use three distinct existing directories for data, keys and backups.")
    if initialize:
        if db.exists() or key.exists() or any(backups.iterdir()) or any(db.parent.glob(db.name + "-*")):
            raise ValueError("Initialization needs new file paths and an empty backup directory.")
    elif not db.is_file() or db.stat().st_size == 0 or not key.is_file():
        raise ValueError("Existing database and key required. Check mounts before using --init.")
    os.environ["ARTHA_DATASET_MODE"] = "local-development"


def client_file(path):
    if path in {"/","/chat","/upload","/login","/dashboard","/dashboard/analytics","/dataset-preview","/schema","/report","/forecast","/simulate"}:
        path = "/index.html"
    if path not in {"/index.html", "/mark.svg", "/notices.txt"} and not ASSET.fullmatch(path):
        return None
    target = CLIENT / path[1:]
    if not target.is_file() or target.resolve() != target:
        return None
    return target


async def serve(scope, receive, send):
    if scope["type"] != "http":
        return await app(scope, receive, send)
    request = Request(scope)
    path = scope["path"]
    if not loopback(request) or len(request.headers.getlist("host")) != 1:
        response = PlainTextResponse("Loopback required.", status_code=403, headers=HEADERS)
    elif path.startswith("/api/") or path == "/health":
        return await app(scope, receive, send)
    else:
        target = client_file(path) if request.method in {"GET", "HEAD"} else None
        response = (FileResponse(target, headers=HEADERS) if target else
                    PlainTextResponse("Not found.", status_code=404, headers=HEADERS))
    await response(scope, receive, send)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--private", action="store_true", help="Open the configured local vault")
    parser.add_argument("--init", action="store_true", help="Initialize a new private vault once")
    args = parser.parse_args()
    if not client_file("/"):
        parser.error("Build the workspace client before starting the local edition.")
    try:
        configure(args.private, args.init)
    except ValueError as exc:
        parser.error(str(exc))
    uvicorn.run(serve, host="127.0.0.1", port=4173, proxy_headers=False, access_log=False, ws="none")


if __name__ == "__main__":
    main()
