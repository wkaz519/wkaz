"""Pack an add-on folder into dist/<package>.ankiaddon.

    python tools/build.py probe
"""

from __future__ import annotations

import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# meta.json and user_files belong to an installed copy
SKIP = {"__pycache__", "meta.json", "user_files", ".DS_Store"}


def build(folder: str) -> Path:
    source = ROOT / folder
    package = json.loads((source / "manifest.json").read_text("utf-8"))["package"]
    target = ROOT / "dist" / f"{package}.ankiaddon"
    target.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(source.rglob("*")):
            inside = path.relative_to(source)
            if path.is_file() and not SKIP.intersection(inside.parts):
                archive.write(path, inside.as_posix())
    return target


if __name__ == "__main__":
    print(build(sys.argv[1] if len(sys.argv) > 1 else "probe"))
