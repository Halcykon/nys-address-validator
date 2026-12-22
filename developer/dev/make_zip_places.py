"""Make program/validator/ny_zip_places.json from the NYS Address Points CSV.

For each ZIP code: the town, village and hamlet names of the addresses in that
ZIP (columns CityTownName, PlaceName, IncorporatedMunicipality), if USPS does
not already accept the name for the ZIP (ny_zip_cities.json). People often
write their town ("Cheektowaga") and not the post office ("Buffalo"). Such a
name is the same area, not a different place (see usps.city_change).
A name must have at least MIN addresses in the ZIP, so that data errors do
not count.

Usage: python developer/dev/make_zip_places.py NYS_Address_Points.csv
"""
import json
import sys
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "program"))
from validator.normalize import city_key  # noqa: E402
from validator.usps import _zip_cities  # noqa: E402

MIN = 3
src = sys.argv[1].replace("'", "''")
con = duckdb.connect()
rows = con.execute(f"""
    WITH a AS (SELECT lpad(trim(ZipCode), 5, '0') z, CityTownName t, PlaceName p, IncorporatedMunicipality m
               FROM read_csv('{src}', all_varchar=true, ignore_errors=true, strict_mode=false)
               WHERE regexp_matches(trim(ZipCode), '^[0-9]{{3,5}}$'))
    SELECT z, upper(trim(name)) nm, count(*) n FROM (
        SELECT z, t name FROM a UNION ALL SELECT z, p FROM a UNION ALL SELECT z, m FROM a)
    WHERE name IS NOT NULL AND trim(name) <> '' GROUP BY ALL HAVING count(*) >= {MIN}
""").fetchall()
usps = _zip_cities()
out: dict[str, set] = {}
for z, nm, _ in rows:
    nm = " ".join(nm.split())
    if city_key(nm) in {city_key(u) for u in usps.get(z, [])}:
        continue
    out.setdefault(z, set()).add(nm)
data = {z: sorted(v) for z, v in sorted(out.items())}
path = ROOT / "program" / "validator" / "ny_zip_places.json"
path.write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
print(f"{len(data):,} ZIPs, {sum(map(len, data.values())):,} names -> {path}")
