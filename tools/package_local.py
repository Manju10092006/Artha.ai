"""Package a compiled UI and the minimal local runtime without any user state."""
from pathlib import Path
import sys
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED

from stage_public import ROOT, UI, stage


def package(destination):
    with tempfile.TemporaryDirectory() as tmp:
        release = Path(tmp) / "release"
        stage(release)
        with ZipFile(destination, "x", compression=ZIP_DEFLATED) as kit:
            for name in ("backend", "public", "data"):
                for file in sorted((release / name).rglob("*")):
                    if file.is_file():
                        base = UI.relative_to(ROOT) if name == "public" else Path(name)
                        kit.write(file, base / file.relative_to(release / name))
            kit.writestr("requirements.txt", (ROOT / "requirements.txt").read_text().split("# Regression")[0])
            kit.write(ROOT / "backend/local.py", "backend/local.py")
            kit.write(ROOT / "docs/local.md", "START-HERE.md")
            for name in ("operations.md", "recovery.md", "parity.md"):
                kit.write(ROOT / "docs" / name, name)


if __name__ == "__main__":
    package(Path(sys.argv[1]))
