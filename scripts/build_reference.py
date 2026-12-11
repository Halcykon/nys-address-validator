"""Build data/ny_addresses.duckdb from the NYS Address Points (SAM) file.

Usage (Windows, in the project folder):
    python scripts\\build_reference.py "C:\\Downloads\\NYS_Address_Points.csv"

Accepted input: .csv, .parquet, or (with the DuckDB spatial extension,
downloaded once on first use) a file geodatabase / shapefile / GeoJSON.
Column names are detected automatically; use --map to override, e.g.
    --map house=AddressNumber --map zip=ZipCode
"""
from __future__ import annotations

import argparse
import datetime as dt
import sys
from pathlib import Path

import duckdb
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from validator.normalize import city_key, house_key, street_key, zip_key  # noqa: E402

# Known column names (NENA NG9-1-1 style and older SAM style). Lowercase.
CANDIDATES = {
    "house_pre": ["addressnumberprefix", "addnum_pre", "add_number_prefix"],
    "house": ["addressnumber", "add_number", "addnum", "house_num", "housenumber", "address_number"],
    "house_suf": ["addressnumbersuffix", "addnum_suf", "add_number_suffix"],
    "street_full": ["completestreetname", "fullstreetname", "streetnamefull", "st_full", "street_full",
                    "fullstname", "street"],
    "st_predir": ["streetnamepredirectional", "st_predir", "predir"],
    "st_pretype": ["streetnamepretype", "st_pretyp", "pretype"],
    "st_name": ["streetname", "st_name", "stname"],
    "st_posttype": ["streetnameposttype", "st_postyp", "st_postype", "posttype", "suffix"],
    "st_postdir": ["streetnamepostdirectional", "st_posdir", "postdir"],
    "zip": ["zipcode", "zip_code", "post_code", "zip", "zip5", "postalcode"],
    "city": ["zipname", "post_comm", "postalcommunity", "postal_city", "citytownname", "inc_muni",
             "municipality", "city"],
    "county": ["countyname", "county"],
    "lat": ["latitude", "lat", "y"],
    "lon": ["longitude", "lon", "long", "x"],
}


def open_source(con: duckdb.DuckDBPyConnection, path: Path, layer: str | None) -> None:
    ext = path.suffix.lower()
    p = str(path).replace("'", "''")
    if ext in (".csv", ".txt"):
        con.execute(f"CREATE VIEW src AS SELECT * FROM read_csv_auto('{p}', all_varchar=true)")
    elif ext == ".parquet":
        con.execute(f"CREATE VIEW src AS SELECT * FROM read_parquet('{p}')")
    else:
        con.execute("INSTALL spatial; LOAD spatial;")
        lay = f", layer='{layer}'" if layer else ""
        con.execute(f"CREATE VIEW src AS SELECT * FROM ST_Read('{p}'{lay})")


def detect(cols: list[str], overrides: dict[str, str]) -> dict[str, str | None]:
    low = {c.lower(): c for c in cols}
    out = {k: None for k in CANDIDATES}
    for k, names in CANDIDATES.items():
        for n in names:
            if n in low:
                out[k] = low[n]
                break
    for k, v in overrides.items():
        if k not in out:
            raise SystemExit(f"--map: unknown field '{k}'. Known: {', '.join(out)}")
        if v not in cols:
            raise SystemExit(f"--map: column '{v}' is not in the file. Columns: {', '.join(cols)}")
        out[k] = v
    return out


def q(c: str | None) -> str:
    return f'CAST("{c}" AS VARCHAR)' if c else "NULL"


def build(src: Path, out: Path, overrides: dict[str, str], layer: str | None = None) -> int:
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".building.duckdb")
    tmp.unlink(missing_ok=True)
    con = duckdb.connect(str(tmp))
    open_source(con, src, layer)
    cols = [r[0] for r in con.execute("DESCRIBE src").fetchall()]
    m = detect(cols, overrides)
    print("Column mapping:")
    for k, v in m.items():
        print(f"  {k:12s} <- {v}")
    if not m["house"] or not (m["street_full"] or m["st_name"]) or not (m["zip"] or m["city"]):
        raise SystemExit("Could not find house number, street, and ZIP/city columns. Use --map.")

    if m["street_full"]:
        street_sql = q(m["street_full"])
    else:
        parts = [q(m[k]) for k in ["st_predir", "st_pretype", "st_name", "st_posttype", "st_postdir"] if m[k]]
        street_sql = f"concat_ws(' ', {', '.join(parts)})"
    house_sql = "concat_ws('', " + ", ".join(q(m[k]) for k in ["house_pre", "house", "house_suf"] if m[k]) + ")"

    lat_sql, lon_sql = q(m["lat"]), q(m["lon"])
    if not m["lat"] and "geom" in [c.lower() for c in cols]:
        lat_sql, lon_sql = "ST_Y(geom)", "ST_X(geom)"  # assumes WGS84; see README

    print("Reading source ...")
    con.execute(f"""
        CREATE TABLE stage AS SELECT
            trim({house_sql}) AS house_raw,
            upper(trim(regexp_replace({street_sql}, '\\s+', ' ', 'g'))) AS street_raw,
            trim({q(m['zip'])}) AS zip_raw,
            upper(trim({q(m['city'])})) AS city_raw,
            upper(trim({q(m['county'])})) AS county,
            TRY_CAST({lat_sql} AS DOUBLE) AS lat,
            TRY_CAST({lon_sql} AS DOUBLE) AS lon
        FROM src
    """)

    # Normalize each distinct value once in Python (same code as the app).
    def keymap(col: str, fn, name: str) -> None:
        vals = [r[0] for r in con.execute(f"SELECT DISTINCT {col} FROM stage").fetchall()]
        df = pd.DataFrame({"raw": vals, "key": [fn(v) for v in vals]})
        con.register("km", df)
        con.execute(f"CREATE TABLE {name} AS SELECT * FROM km")
        con.unregister("km")
        print(f"  {name}: {len(vals):,} distinct values")

    print("Normalizing ...")
    keymap("street_raw", street_key, "k_street")
    keymap("house_raw", house_key, "k_house")
    keymap("zip_raw", zip_key, "k_zip")
    keymap("city_raw", city_key, "k_city")

    con.execute("""
        CREATE TABLE addresses AS
        SELECT h.key AS house, s.key AS street_key, s.raw AS street_display,
               z.key AS zip, coalesce(c.key, '') AS city_key, coalesce(st.city_raw, '') AS city_display,
               coalesce(st.county, '') AS county, st.lat, st.lon
        FROM stage st
        JOIN k_street s ON s.raw IS NOT DISTINCT FROM st.street_raw
        JOIN k_house  h ON h.raw IS NOT DISTINCT FROM st.house_raw
        LEFT JOIN k_zip  z ON z.raw IS NOT DISTINCT FROM st.zip_raw
        LEFT JOIN k_city c ON c.raw IS NOT DISTINCT FROM st.city_raw
        WHERE h.key <> '' AND s.key <> ''
        ORDER BY zip, street_key, house
    """)
    con.execute("UPDATE addresses SET zip = '' WHERE zip IS NULL")
    con.execute("""
        CREATE TABLE streets AS SELECT DISTINCT street_key, zip, city_key FROM addresses
    """)
    n = con.execute("SELECT count(*) FROM addresses").fetchone()[0]
    con.execute("CREATE TABLE meta(key VARCHAR, value VARCHAR)")
    con.executemany("INSERT INTO meta VALUES (?, ?)", [
        ("source_file", src.name),
        ("built_at", dt.datetime.now().isoformat(timespec="seconds")),
        ("address_count", str(n)),
    ])
    for t in ["stage", "k_street", "k_house", "k_zip", "k_city"]:
        con.execute(f"DROP TABLE {t}")
    con.execute("DROP VIEW src")
    con.close()
    out.unlink(missing_ok=True)
    tmp.rename(out)
    print(f"Done: {n:,} addresses -> {out}")
    return n


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source", type=Path)
    ap.add_argument("--out", type=Path, default=Path(__file__).resolve().parents[1] / "data" / "ny_addresses.duckdb")
    ap.add_argument("--layer", help="layer name inside a geodatabase")
    ap.add_argument("--map", action="append", default=[], metavar="FIELD=COLUMN")
    a = ap.parse_args()
    overrides = dict(x.split("=", 1) for x in a.map)
    build(a.source, a.out, overrides, a.layer)


if __name__ == "__main__":
    main()
