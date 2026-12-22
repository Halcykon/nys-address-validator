"""build_reference.py: damaged CSV rows and projected x/y coordinates."""
import subprocess
import sys
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[2] / "program"
SCRIPT = ROOT / "scripts" / "build_reference.py"


def build(tmp_path: Path, rows: list[str]) -> tuple[duckdb.DuckDBPyConnection, str]:
    src = tmp_path / "points.csv"
    header = "OBJECTID,AddressNumber,CompleteStreetName,Note,ZipCode,ZipName,x,y"
    src.write_text("\r\n".join([header, *rows]) + "\r\n", newline="")
    out = tmp_path / "ref.duckdb"
    p = subprocess.run([sys.executable, str(SCRIPT), str(src), "--out", str(out)],
                       capture_output=True, text=True)
    assert p.returncode == 0, p.stdout + p.stderr
    return duckdb.connect(str(out), read_only=True), p.stdout


def test_stray_quote_rows_are_recovered_and_utm_is_converted(tmp_path):
    rows = []
    for i in range(1, 30001):
        street = f"Main St {i}"
        note = '"Apt 1, Rear"' if i % 7 == 0 and not 20000 <= i < 28000 else ""
        if i == 20000:
            note = '""COUNTY\\GFAGAN""'  # as in the NYS file: DuckDB rejects it
        if i == 25000:
            note = '"Apt 9\r\nRear"'  # a quoted value with a line break is valid
        rows.append(f"{i},{i},{street},{note},11701,Amityville,634453.8376696613,4507061.409128247")
    con, out = build(tmp_path, rows)
    n, lat_min, lat_max, lon_min, lon_max = con.execute(
        "SELECT count(*), min(lat), max(lat), min(lon), max(lon) FROM addresses").fetchone()
    # The bad value makes DuckDB skip good rows after it; the repair pass
    # gets all of them back, and keeps the value with a line break.
    assert n == 30000, out
    assert "Repaired: 30,000 rows read" in out and "0 records dropped" in out
    # 7 Sunshine Ln, North Amityville (UTM 18N 634453.8 E, 4507061.4 N)
    assert abs(lat_min - 40.7035) < 1e-3 and abs(lat_max - 40.7035) < 1e-3
    assert abs(lon_min + 73.4084) < 1e-3 and abs(lon_max + 73.4084) < 1e-3
    con.close()


def test_latlon_degrees_are_kept(tmp_path):
    con, out = build(tmp_path, ["1,7,Sunshine Ln,,11701,Amityville,-73.4084,40.7035"])
    assert con.execute("SELECT lat, lon FROM addresses").fetchone() == (40.7035, -73.4084)
    assert "Converting" not in out and "Repairing" not in out
    con.close()
