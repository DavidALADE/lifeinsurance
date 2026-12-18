"""Build the public website: the sandbox page plus the insurer package, which
runs inside each visitor's browser (Pyodide). No server, no API key, nobody
needs to be online.

    python scripts/build_site.py --out _site
    python -m http.server -d _site 8080    # try it locally
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PKG = ROOT / "insurer"
PAGE = PKG / "sandbox" / "static" / "index.html"
BOOT = ROOT / "site" / "boot.js"


def commit() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True,
                              text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def build(out: Path, repo_url: str) -> None:
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    with zipfile.ZipFile(out / "insurer.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(PKG.rglob("*")):
            if f.is_file() and f.suffix in (".py", ".csv", ".json") and "__pycache__" not in f.parts:
                z.write(f, f.relative_to(ROOT).as_posix())
    shutil.copy(BOOT, out / "boot.js")
    sha = commit()
    page = PAGE.read_text()
    page = page.replace("</head>", '<script src="boot.js"></script>\n</head>', 1)
    page = page.replace('<p class="quiet" id="build"></p>',
                        f'<p class="quiet" id="build">Running the code at commit '
                        f'<a href="{repo_url}/tree/{sha}">{sha[:7]}</a>, entirely in your browser.</p>', 1)
    (out / "index.html").write_text(page)
    (out / "version.json").write_text(json.dumps({"commit": sha, "source": repo_url}) + "\n")
    (out / ".nojekyll").write_text("")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--out", default="_site")
    p.add_argument("--repo-url", default="https://github.com/DavidALADE/lifeinsurance/tree/main/engine")
    a = p.parse_args()
    build(Path(a.out), a.repo_url)
    print(f"built {a.out}")
