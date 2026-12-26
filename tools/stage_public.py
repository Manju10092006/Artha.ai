"""Build a minimal, read-only Vercel input from an already verified local build."""
from pathlib import Path
from hashlib import sha256
import json
import re
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "Admin-Dash-Board/Admin-Dash-Board/dist/public"


SPA = ("chat", "login", "dashboard", "upload", "dataset-preview", "dashboard/analytics",
       "schema", "report", "forecast", "simulate")


def assets():
    # Require a clean Vite build. Package only references from this build.
    html = (UI / "index.html").read_text(encoding="utf8")
    names = set(re.findall(r'"/assets/(index-[\w-]+\.(?:js|css))"', html))
    if len(names) != 2 or {Path(n).suffix for n in names} != {".js", ".css"}:
        raise ValueError("Expected one Vite CSS file and one JavaScript entry")
    style = UI / "assets" / next(n for n in names if n.endswith(".css"))
    css = style.read_text(encoding="utf8")
    names.update(re.findall(r"/assets/([\w-]+\.woff2?)\b", css))
    entries = list((UI / "assets").iterdir())
    if ({f.name for f in entries} != names or any(f.is_symlink() or not f.is_file() for f in entries)):
        raise ValueError("Unexpected, missing or linked assets. Review the build directory.")
    return entries


def stage(target):
    target.mkdir(exist_ok=False)
    for directory in ["api", "backend", "data", "public/assets"]:
        (target / directory).mkdir(parents=True)
    for name in ["__init__", "analysis", "analytical_plan", "question", "intelligence", "excel", "lens", "api", "examples",
                 "recovery", "vault", "owner_dataset_store"]:
        shutil.copyfile(ROOT / "backend" / f"{name}.py", target / "backend" / f"{name}.py")
    sample = (ROOT / "data/marketing_data.csv").read_bytes().replace(b"\r\n", b"\n")
    if sha256(sample).hexdigest() != "daa75aef324d1d46387aba90e6ffc2572626da5f603a984cba5c817c4e2f77d3":
        raise ValueError("Deploy only the reviewed public snapshot")
    (target / "data/marketing_data.csv").write_bytes(sample.partition(b"</pre>")[0])
    for name in ["index.html", "mark.svg", "notices.txt"]:
        shutil.copyfile(UI / name, target / "public" / name)
    for asset in assets():
        shutil.copyfile(asset, target / "public/assets" / asset.name)
    (target / ".python-version").write_text("3.13\n")
    runtime = (ROOT / "requirements.txt").read_text().split("# Excel")[0]
    (target / "requirements.txt").write_text(runtime)
    (target / "api/index.py").write_text(
        "import os\nos.environ.pop('ARTHA_DATASET_MODE', None)\nfrom backend.api import app\n")
    headers = {
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
        "X-Frame-Options": "DENY",
        "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
        "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                                   "object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
    }
    config = {
        "framework": None,
        "outputDirectory": "public",
        "functions": {"api/index.py": {"includeFiles": "data/marketing_data.csv"}},
        "rewrites": [
            {"source": "/api/:path*", "destination": "/api/index"},
            {"source": "/health", "destination": "/api/index"},
            *[{"source": "/" + route, "destination": "/index.html"} for route in SPA],
        ],
        "headers": [{"source": "/(.*)", "headers": [{"key": k, "value": v} for k, v in headers.items()]}],
    }
    (target / "vercel.json").write_text(json.dumps(config, indent=2))


if __name__ == "__main__":
    stage(Path(sys.argv[1]).resolve())
