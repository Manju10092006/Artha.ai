"""Verify the exact deployment inputs without deploying or accessing remote services."""

from pathlib import Path
import json
import sys
import os

from stage_public import SPA, assets


def verify(root):
    modules = {
        "__init__",
        "analysis",
        "analytical_plan",
        "question",
        "intelligence",
        "excel",
        "lens",
        "api",
        "examples",
        "recovery",
        "vault",
        "owner_dataset_store",
    }
    allowed = {
        ".python-version",
        "requirements.txt",
        "vercel.json",
        "api/index.py",
        "public/index.html",
        "public/notices.txt",
        "public/mark.svg",
        "data/marketing_data.csv",
    }
    allowed.update("backend/" + n + ".py" for n in modules)
    allowed.update("public/assets/" + asset.name for asset in assets())
    entries = list(root.rglob("*"))
    paths = {f.relative_to(root).as_posix() for f in entries if f.is_file()}
    if allowed != paths or any(f.is_symlink() for f in entries):
        raise RuntimeError(f"Unreviewed staging delta {sorted(allowed ^ paths)}")
    config = json.loads((root / "vercel.json").read_text())
    expected = [
        {"source": "/api/:path*", "destination": "/api/index"},
        {"source": "/health", "destination": "/api/index"},
    ]
    expected.extend({"source": "/" + item, "destination": "/index.html"} for item in SPA)
    if config["rewrites"] != expected or config["outputDirectory"] != "public":
        raise RuntimeError("Unexpected routing")
    # Only import the staged server. Simulate an accidental inherited local flag.
    sys.path.insert(0, str(root))
    sys.dont_write_bytecode = True
    os.environ["ARTHA_DATASET_MODE"] = "local-development"
    from fastapi.testclient import TestClient
    from api.index import app
    from backend import api

    if not Path(api.__file__).resolve().is_relative_to(root):
        raise RuntimeError("Wrong backend imported")
    with TestClient(
        app, base_url="http://127.0.0.1", client=("127.0.0.1", 5555), headers={"X-Artha": "1"}
    ) as client:
        if client.get("/api/session").json() != {"user": None, "enabled": False}:
            raise RuntimeError("Private mode must remain disabled")
        examples = client.get("/api/datasets").json()
        if [item["id"] for item in examples] != ["sample", "school", "stock"]:
            raise RuntimeError("Unexpected examples")
        for route in ["/api/inspect", "/api/datasets"]:
            if client.post(route, files={"file": ("fixture.csv", b"A\n1")}).status_code != 403:
                raise RuntimeError("Private operation reachable")
        for source in examples:
            response = client.post("/api/datasets/" + source["id"] + "/brief", json={})
            if response.json().get("rows") != source["rows"]:
                raise RuntimeError("Example computation failed")
    print(
        f"Verified {len(paths)} files, {len(SPA)} explicit SPA links, sample analyses and locked private endpoints."
    )


if __name__ == "__main__":
    verify(Path(sys.argv[1]).resolve())
