"""Build a minimal, read-only Vercel input from an already verified local build."""
from pathlib import Path
from hashlib import sha256
import json
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "Admin-Dash-Board/Admin-Dash-Board/dist/public"


def stage(target):
    target.mkdir(exist_ok=False)
    for directory in ["api", "backend", "data", "public/assets"]:
        (target / directory).mkdir(parents=True)
    for name in ["__init__", "analysis", "analytical_plan", "question", "api", "examples",
                 "recovery", "vault", "owner_dataset_store"]:
        shutil.copyfile(ROOT / "backend" / f"{name}.py", target / "backend" / f"{name}.py")
    sample = (ROOT / "data/marketing_data.csv").read_bytes().replace(b"\r\n", b"\n")
    if sha256(sample).hexdigest() != "daa75aef324d1d46387aba90e6ffc2572626da5f603a984cba5c817c4e2f77d3":
        raise ValueError("Deploy only the reviewed public snapshot")
    (target / "data/marketing_data.csv").write_bytes(sample.partition(b"</pre>")[0])
    for name in ["index.html", "mark.svg", "notices.txt"]:
        shutil.copyfile(UI / name, target / "public" / name)
    for asset in (UI / "assets").iterdir():
        if asset.suffix not in {".js", ".css", ".woff2"}:
            raise ValueError(f"Review unexpected asset {asset.name}")
        shutil.copyfile(asset, target / "public/assets" / asset.name)
    (target / ".python-version").write_text("3.13\n")
    runtime = (ROOT / "requirements.txt").read_text().split("# Regression")[0]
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
            {"source": "/(chat|login|dashboard|upload|dataset-preview|dashboard/analytics)", "destination": "/index.html"},
        ],
        "headers": [{"source": "/(.*)", "headers": [{"key": k, "value": v} for k, v in headers.items()]}],
    }
    (target / "vercel.json").write_text(json.dumps(config, indent=2))


if __name__ == "__main__":
    stage(Path(sys.argv[1]).resolve())
