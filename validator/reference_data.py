"""Download and build the reference data from inside the validator page.

The functions here do not use Streamlit. They report progress with a
callback: progress(text, fraction). fraction is None when the length of
the step is not known.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
DOWNLOADS = DATA / "downloads"
PAD_DIR = DATA / "pad"
DB_MAIN = DATA / "ny_addresses.duckdb"

NYS_POINTS_PAGE = "https://data.gis.ny.gov/datasets/sharegisny::nys-address-points"
NYS_POINTS_CSV = ("https://data.gis.ny.gov/api/download/v1/items/"
                  "dfa176b4cf284539812c05478dc028d2/csv?layers=0")
NYC_PAD_PAGE = "https://www.nyc.gov/content/planning/pages/resources/datasets/pad"
NYC_PAD_ZIP = "https://data.cityofnewyork.us/download/bc8t-ecyu/application/zip"
NYC_GEOSUPPORT_PAGE = "https://www.nyc.gov/site/planning/data-maps/open-data/dwn-gde-home.page"

USER_AGENT = "nys-address-validator"

Progress = Callable[[str, "float | None"], None]


class DataError(RuntimeError):
    """A step failed. The message tells the user what to do."""


def human_size(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit in ("B", "KB") else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} GB"


def download(url: str, dest: Path, label: str, progress: Progress) -> Path:
    """Download url to dest. Write to a .part file first, so that a stopped
    download never looks like a complete file."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        resp = urllib.request.urlopen(req, timeout=120)
    except (urllib.error.URLError, OSError) as e:
        raise DataError(f"Cannot download {label}: {e}. Check the internet connection, "
                        f"or download the file in the browser with the link.") from e
    total = int(resp.headers.get("Content-Length") or 0)
    got = 0
    last = 0.0
    with resp, open(part, "wb") as f:
        while True:
            chunk = resp.read(1 << 20)
            if not chunk:
                break
            f.write(chunk)
            got += len(chunk)
            now = time.monotonic()
            if now - last > 0.5:
                last = now
                if total:
                    progress(f"Downloading {label}: {human_size(got)} of {human_size(total)}",
                             got / total)
                else:
                    progress(f"Downloading {label}: {human_size(got)}", None)
    if total and got < total:
        part.unlink(missing_ok=True)
        raise DataError(f"The download of {label} stopped before it was complete. Try again.")
    part.replace(dest)
    return dest


def run_script(args: list, log: list[str]) -> None:
    """Run a build script with this Python. Keep its output for the error message."""
    env = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
    r = subprocess.run([sys.executable, *[str(a) for a in args]], cwd=ROOT, env=env,
                       capture_output=True, text=True, encoding="utf-8",
                       errors="replace", creationflags=flags)
    log.extend((r.stdout + r.stderr).splitlines())
    if r.returncode != 0:
        tail = "\n".join(log[-15:])
        raise DataError(f"{Path(str(args[0])).name} failed:\n{tail}")


def extract_pad(zip_path: Path, out_dir: Path) -> Path:
    """Copy bobaadr.txt and the snd*.txt file from the PAD zip to out_dir."""
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True)
    bob = None
    with zipfile.ZipFile(zip_path) as z:
        for info in z.infolist():
            name = Path(info.filename).name
            low = name.lower()
            if low == "bobaadr.txt" or (low.startswith("snd") and low.endswith(".txt")):
                with z.open(info) as src, open(out_dir / name, "wb") as dst:
                    shutil.copyfileobj(src, dst)
                if low == "bobaadr.txt":
                    bob = out_dir / name
    if bob is None:
        raise DataError("bobaadr.txt is not in the PAD zip. The file layout changed. See README.")
    return bob


def add_pad(bob: Path, progress: Progress, log: list[str]) -> None:
    progress("Adding NYC PAD to the database. This takes 1 to 3 minutes...", None)
    run_script(["scripts/build_pad.py", bob, "--db", DB_MAIN], log)


def get_nys(progress: Progress) -> str:
    """Download the NYS Address Points CSV and build data/ny_addresses.duckdb."""
    log: list[str] = []
    src = DOWNLOADS / "NYS_Address_Points.csv"
    if not src.exists():
        src = download(NYS_POINTS_CSV, DOWNLOADS / "NYS_Address_Points.csv",
                       "NYS Address Points (about 1.6 GB)", progress)
    progress("Building the address database. This takes several minutes. "
             "The bar does not move during this step.", None)
    run_script(["scripts/build_reference.py", src, "--out", DB_MAIN], log)
    src.unlink(missing_ok=True)  # keep it after a failed build, to try again without a download
    msg = "The NYS address database is ready."
    bob = PAD_DIR / "bobaadr.txt"
    if bob.exists():
        # A new NYS database has no PAD tables. Add the PAD files again.
        add_pad(bob, progress, log)
        msg += " The NYC PAD data was added again."
    return msg


def get_pad(progress: Progress) -> str:
    """Download the NYC PAD zip and add it to data/ny_addresses.duckdb."""
    if not DB_MAIN.exists():
        raise DataError("Get the NYS address data first.")
    log: list[str] = []
    zp = download(NYC_PAD_ZIP, DOWNLOADS / "pad.zip", "NYC PAD (about 50 MB)", progress)
    progress("Unzipping PAD...", None)
    try:
        bob = extract_pad(zp, PAD_DIR)
    finally:
        zp.unlink(missing_ok=True)
    add_pad(bob, progress, log)
    (PAD_DIR / "added.txt").write_text(time.strftime("%Y-%m-%d %H:%M"), encoding="utf-8")
    return "NYC PAD is added."
