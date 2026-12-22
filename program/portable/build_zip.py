"""Build the portable Windows ZIP.

The ZIP has the program files, the official Windows embeddable Python
(from python.org), and pip. It does NOT have DuckDB or the other packages:
the setup page downloads them on the first start. So the ZIP is small
(about 15 MB).

Run it on any computer with internet (the GitHub Actions workflow
.github/workflows/portable-zip.yml runs it on Windows):

    python portable/build_zip.py
    python portable/build_zip.py --embed-zip python-3.12.10-embed-amd64.zip   (no python.org download)

Output: dist/NY-Address-Validator-Windows.zip
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import shutil
import subprocess
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]  # the git repository
PYTHON_VERSION = "3.12.10"  # the newest 3.12 release with Windows binaries
TOP = "NY Address Validator"
ZIP_NAME = "NY-Address-Validator-Windows.zip"
# Files in git that the users do not need.
EXCLUDE_PREFIXES = (".github/", "developer/", ".gitignore")


def fetch(url: str, dest: Path) -> Path:
    if dest.exists():
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    print(f"Downloading {url}")
    req = urllib.request.Request(url, headers={"User-Agent": "nys-address-validator-build"})
    with urllib.request.urlopen(req, timeout=300) as r, open(dest.with_suffix(".part"), "wb") as f:
        shutil.copyfileobj(r, f)
    dest.with_suffix(".part").replace(dest)
    return dest


def pip_wheel_url() -> tuple[str, str]:
    with urllib.request.urlopen("https://pypi.org/pypi/pip/json", timeout=60) as r:
        info = json.load(r)
    for f in info["urls"]:
        if f["filename"].endswith("-py3-none-any.whl"):
            return f["url"], f["filename"]
    raise SystemExit("No pip wheel found on pypi.org")


def pth_text(version: str) -> str:
    """The ._pth file of the embeddable Python.

    The paths are relative to the python folder. ``..\\program`` is the
    program folder, so ``import validator`` works. ``import site`` makes pip
    and the installed packages work.
    """
    short = "".join(version.split(".")[:2])
    return f"python{short}.zip\n.\n..\\program\nLib\\site-packages\nimport site\n"


def git_files() -> list[str]:
    out = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True)
    return [f for f in out.stdout.splitlines() if f and not f.startswith(EXCLUDE_PREFIXES)]


def git_version() -> dict:
    def git(*args: str) -> str:
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    return {"commit": git("rev-parse", "HEAD"), "date": git("log", "-1", "--format=%cs"),
            "built": dt.date.today().isoformat()}


def build(out_dir: Path, version: str, embed_zip: Path | None, commit: str | None) -> Path:
    cache = out_dir / "cache"
    stage = out_dir / "stage"
    if stage.exists():
        shutil.rmtree(stage)
    app = stage / TOP
    app.mkdir(parents=True)

    # 1. Program files from git.
    for rel in git_files():
        src = ROOT / rel
        if src.is_file():
            dst = app / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
    info = git_version()
    if commit:  # in a pull request the checkout is a merge commit; use the real one
        info["commit"] = commit
    (app / "program" / "portable" / "build_info.json").write_text(json.dumps(info), encoding="utf-8")
    (app / "data").mkdir(exist_ok=True)

    # 2. Embeddable Python.
    if embed_zip is None:
        embed_zip = fetch(f"https://www.python.org/ftp/python/{version}/"
                          f"python-{version}-embed-amd64.zip",
                          cache / f"python-{version}-embed-amd64.zip")
    py = app / "python"
    with zipfile.ZipFile(embed_zip) as z:
        z.extractall(py)
    pths = list(py.glob("python*._pth"))
    if len(pths) != 1:
        raise SystemExit(f"Expected one ._pth file in the embeddable Python, found {pths}")
    pths[0].write_text(pth_text(version), encoding="utf-8")

    # 3. pip (a wheel is a zip file; unzip it into site-packages).
    url, name = pip_wheel_url()
    site = py / "Lib" / "site-packages"
    site.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(fetch(url, cache / name)) as z:
        z.extractall(site)

    # 4. Zip it.
    out = out_dir / ZIP_NAME
    out.unlink(missing_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for f in sorted(stage.rglob("*")):
            if f.is_file():
                z.write(f, f.relative_to(stage).as_posix())
    print(f"Done: {out} ({out.stat().st_size / 1e6:.1f} MB), version {info['commit'][:7]}")
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=ROOT / "dist")
    ap.add_argument("--python", default=PYTHON_VERSION, help="embeddable Python version")
    ap.add_argument("--embed-zip", type=Path, help="use this embeddable Python zip, no download")
    ap.add_argument("--commit", help="the commit to write in build_info.json")
    a = ap.parse_args()
    build(a.out, a.python, a.embed_zip, a.commit)


if __name__ == "__main__":
    main()
