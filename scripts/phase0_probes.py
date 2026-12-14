"""Phase 0 probes: check the audit findings against the reference database.

This script changes nothing. It builds test addresses from the reference
data, runs them through the validator, and writes a report.

Usage (Windows, in the project folder):
    python scripts\\phase0_probes.py
    python scripts\\phase0_probes.py --db data\\ny_addresses.duckdb --zips 300 --cases 100

Probes:
  A1/A2  Look-alike streets. The typed street is real, the house number is
         only on a different street with a similar name (CLINTON ST and
         CLIFTON ST, N MAIN ST and S MAIN ST). Finding seen = the validator
         changes the street automatically (VALID or FIXED).
  A3     Nearby ZIP. The typed city and ZIP are one town, the house number
         is only in a different town with the same first 3 ZIP digits.
         Finding seen = the validator moves the address automatically.
  A4     Letters in a ZIP (1220O, l2207). Finding seen = the ZIP becomes a
         different 5-digit ZIP without a warning.
  B      Street names that mean the same street but get different keys.

Output (in the folder phase0_output):
  phase0_report.html   Summary. It has street names, cities, and ZIP codes
                       from the reference data, and NO house numbers.
  phase0_summary.json  The same numbers for a program.
  phase0_details.csv   Each test address with its house number. This is
                       reference data, not member data. Keep it local.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import html
import json
import random
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402
from rapidfuzz import fuzz, process  # noqa: E402
from rapidfuzz.distance import JaroWinkler  # noqa: E402

from validator.classify import AUTO_FIX_MIN, FIXED, VALID  # noqa: E402
from validator.normalize import DIRECTIONS, street_base, street_key, zip_key  # noqa: E402
from validator.pipeline import validate  # noqa: E402
from validator.statewide_duckdb import StatewideMatcher, _street_score  # noqa: E402

MAPPING = {"house": "h", "street": "s", "city": "c", "zip": "z",
           "unit": None, "state": None, "full": None}
AUTO = (VALID, FIXED)
DIR_TOKENS = set(DIRECTIONS.values())
EXAMPLES_IN_REPORT = 25

# Pairs of street names that mean the same street (probe B).
SAME_STREET_PAIRS = [
    ("MARTIN LUTHER KING JR BLVD", "MLK BLVD"),
    ("DR MARTIN LUTHER KING JR BLVD", "MARTIN LUTHER KING BOULEVARD"),
    ("ST MARKS PL", "SAINT MARK'S PLACE"),
    ("W 42ND ST", "WEST FORTY SECOND STREET"),
    ("W 42ND ST", "WEST 42 STREET"),
    ("21ST ST", "TWENTY-FIRST STREET"),
    ("13TH ST", "THIRTEENTH ST"),
    ("AVENUE A", "AVE A"),
    ("AVENUE OF THE AMERICAS", "AVE OF THE AMERICAS"),
    ("STATE ROUTE 9", "NY 9"),
    ("STATE ROUTE 9", "ROUTE 9"),
    ("STATE ROUTE 9", "RT 9"),
    ("STATE ROUTE 9", "STATE HWY 9"),
    ("US HIGHWAY 20", "US RT 20"),
    ("COUNTY ROAD 12", "CR 12"),
    ("COUNTY ROAD 12", "CO RD 12"),
    ("COUNTY ROUTE 12", "COUNTY RTE 12"),
    ("MAIN ST", "MAINST"),
    ("MAIN ST", "MAIN STREET."),
    ("MAIN ST", "MAIN  ST"),
    ("N MAIN ST", "NORTH MAIN STREET"),
    ("N MAIN ST", "NO MAIN ST"),
    ("N MAIN ST", "MAIN ST N"),
    ("OLD POST RD", "OLD POST ROAD"),
    ("MOUNT HOPE AVE", "MT HOPE AVE"),
    ("MOUNTAIN VIEW DR", "MTN VIEW DR"),
    ("FORT HAMILTON PKWY", "FT HAMILTON PARKWAY"),
    ("BROADWAY", "BROAD WAY"),
    ("BROADWAY", "BWAY"),
    ("PARK AVE S", "PARK AVENUE SOUTH"),
    ("CENTRAL PARK W", "CENTRAL PARK WEST"),
    ("EAST AVE", "E AVE"),
    ("NORTH ST", "N ST"),
    ("THE CIRCLE", "THE CIR"),
    ("LAKE SHORE DR", "LAKESHORE DR"),
    ("LAKE RD", "LK RD"),
    ("OBRIEN ST", "O'BRIEN ST"),
    ("VAN BUREN ST", "VANBUREN ST"),
    ("MC KINLEY AVE", "MCKINLEY AVE"),
    ("DE KALB AVE", "DEKALB AVE"),
    ("LA GRANGE RD", "LAGRANGE RD"),
    ("5TH AVE", "FIFTH AVENUE"),
    ("TURNPIKE RD", "TPKE RD"),
    ("HTS RD", "HEIGHTS RD"),
    ("GRAND CONCOURSE", "GRAND CONC"),
    ("1ST AVE", "FIRST AVE"),
    ("EXPRESSWAY DR N", "EXPY DR NORTH"),
    ("OLD COUNTRY RD", "OLD CNTRY RD"),
    ("TRLR PARK RD", "TRAILER PARK RD"),
    ("BLVD", "BOULEVARD"),
]


# ------------------------------------------------------------------ helpers
def conflict_type(a: str, b: str) -> str:
    """How two street keys differ (for the report groups)."""
    ta, tb = a.split(), b.split()
    if sorted(ta) == sorted(tb):
        return "same words, other order"

    def no_dirs(t: list[str]) -> list[str]:
        t = list(t)
        if len(t) > 1 and t[0] in DIR_TOKENS:
            t = t[1:]
        if len(t) > 1 and t[-1] in DIR_TOKENS:
            t = t[:-1]
        return t

    if no_dirs(ta) == no_dirs(tb):
        return "direction"
    if [t for t in ta if t.isdigit()] != [t for t in tb if t.isdigit()]:
        return "number"
    if street_base(a) == street_base(b):
        return "street type"
    if set(ta) < set(tb) or set(tb) < set(ta):
        return "extra word"
    return "different name"


def lookalikes(names: list[str]) -> list[tuple[str, str, float]]:
    """Pairs (typed, other, score) in one ZIP that reach the auto-fix score."""
    out = []
    for a in names:
        hits: set[str] = set()
        for scorer, cut in ((JaroWinkler.normalized_similarity, 0.80), (fuzz.token_sort_ratio, 80)):
            for m in process.extract(a, names, scorer=scorer, score_cutoff=cut, limit=None):
                hits.add(m[0])
        for b in sorted(hits):
            if b != a:
                sc = _street_score(a, b)
                if sc >= AUTO_FIX_MIN:
                    out.append((a, b, round(sc, 3)))
    return out


def first_row(con, sql: str, params: list) -> tuple | None:
    """The first row of a query, or None.

    Uses fetchall(), not fetchone(): DuckDB keeps a result open after
    fetchone(), and then the next register() on the connection fails
    ("connection has an unfinished result").
    """
    rows = con.execute(sql, params).fetchall()
    return rows[0] if rows else None


def run(matcher: StatewideMatcher, cases: list[dict]) -> None:
    """Run the cases through the validator. Adds the result to each case."""
    if not cases:
        return
    df = pd.DataFrame([{"h": c["house"], "s": c["street"], "c": c["city"], "z": c["zip"]} for c in cases])
    out = validate(df, MAPPING, matcher)
    for c, o in zip(cases, out.itertuples()):
        c["status"] = o.status
        c["std_street"] = o.std_street or ""
        c["std_city"] = o.std_city or ""
        c["std_zip"] = o.std_zip or ""
        c["confidence"] = o.confidence
        c["reason"] = o.reason or ""


# ------------------------------------------------------------------- probes
def probe_lookalikes(m: StatewideMatcher, rng: random.Random, max_zips: int, per_type: int,
                     log=print) -> dict:
    zips = sorted(z for z, names in m.by_zip.items() if z and len(names) >= 2)
    rng.shuffle(zips)
    zips = zips[:max_zips]
    cases: list[dict] = []
    n_type: dict[str, int] = defaultdict(int)
    pairs_found = 0
    for k, z in enumerate(zips):
        if k and k % 25 == 0:
            log(f"  look-alike streets: {k} of {len(zips)} ZIP codes, {len(cases)} test addresses")
        for a, b, sc in lookalikes(m.by_zip[z]):
            pairs_found += 1
            kind = conflict_type(a, b)
            if n_type[kind] >= per_type or street_key(a) != a:
                continue
            row = first_row(
                m.con, "SELECT city_display, city_key FROM addresses WHERE zip = ? AND street_key = ? LIMIT 1",
                [z, a])
            if not row:
                continue
            city, ckey = row
            on_b = {r[0] for r in m.con.execute(
                "SELECT DISTINCT house FROM addresses WHERE zip = ? AND street_key = ?", [z, b]).fetchall()}
            on_a = {r[0] for r in m.con.execute(
                "SELECT DISTINCT house FROM addresses WHERE street_key = ? "
                "AND (substr(zip, 1, 3) = ? OR city_key = ?)", [a, z[:3], ckey]).fetchall()}
            free = sorted((h for h in on_b - on_a if h.isdigit()), key=int)
            if not free:
                continue
            n_type[kind] += 1
            cases.append({"probe": "lookalike", "kind": kind, "house": free[len(free) // 2],
                          "street": a, "city": city, "zip": z, "other_street": b, "score": sc})
    run(m, cases)
    for c in cases:
        c["seen"] = c["status"] in AUTO and street_key(c["std_street"]) != c["street"]
    by_kind = {}
    for kind in sorted(n_type):
        sub = [c for c in cases if c["kind"] == kind]
        by_kind[kind] = {"tried": len(sub), "seen": sum(c["seen"] for c in sub)}
    return {"zips_scanned": len(zips), "pairs_found": pairs_found, "tried": len(cases),
            "seen": sum(c["seen"] for c in cases), "by_kind": by_kind, "cases": cases}


def probe_nearby_zip(m: StatewideMatcher, rng: random.Random, max_cases: int) -> dict:
    groups = m.con.execute(
        "SELECT street_key, substr(zip, 1, 3) AS z3 FROM streets "
        "WHERE zip <> '' AND city_key <> '' "
        "GROUP BY street_key, substr(zip, 1, 3) "
        "HAVING count(DISTINCT zip) >= 2 AND count(DISTINCT city_key) >= 2").fetchall()
    groups = sorted((g[0], g[1]) for g in groups)
    rng.shuffle(groups)
    cases: list[dict] = []
    for s, z3 in groups[: max_cases * 20]:
        if len(cases) >= max_cases:
            break
        if street_key(s) != s:
            continue
        recs = m.con.execute(
            "SELECT house, zip, city_key, city_display FROM addresses "
            "WHERE street_key = ? AND substr(zip, 1, 3) = ?", [s, z3]).fetchall()
        zip_cities: dict[str, dict[str, str]] = defaultdict(dict)
        house_zips: dict[str, set[str]] = defaultdict(set)
        for h, z, ck, cd in recs:
            if ck:
                zip_cities[z][ck] = cd
            house_zips[h].add(z)
        case = None
        for h in sorted((h for h in house_zips if h.isdigit() and len(house_zips[h]) == 1), key=int):
            z1 = next(iter(house_zips[h]))
            for z2 in sorted(zip_cities):
                if z2 == z1 or set(zip_cities[z2]) & set(zip_cities[z1]):
                    continue  # the same town: not a probe for this finding
                ck2, cd2 = sorted(zip_cities[z2].items())[0]
                n = first_row(
                    m.con, "SELECT count(*) FROM addresses WHERE house = ? AND street_key = ? AND city_key = ?",
                    [h, s, ck2])[0]
                if n == 0:
                    case = {"probe": "nearby_zip", "kind": "other town, same first 3 ZIP digits",
                            "house": h, "street": s, "city": cd2, "zip": z2,
                            "true_zip": z1, "true_city": sorted(zip_cities[z1].values())[0]}
                    break
            if case:
                break
        if case:
            cases.append(case)
    run(m, cases)
    for c in cases:
        c["seen"] = c["status"] in AUTO and c["std_zip"] != c["zip"]
    return {"groups_found": len(groups), "tried": len(cases),
            "seen": sum(c["seen"] for c in cases), "cases": cases}


def probe_zip_letters(m: StatewideMatcher, rng: random.Random, max_cases: int) -> dict:
    swaps = [("0", "O"), ("1", "l"), ("5", "S")]
    zips = sorted(z for z in m.by_zip if len(z) == 5 and z.isdigit())
    rng.shuffle(zips)
    with_city: list[dict] = []
    for i, z in enumerate(zips):
        if len(with_city) >= max_cases:
            break
        digit, letter = swaps[i % len(swaps)]
        pos = z.rfind(digit)
        if pos < 0:
            continue
        row = first_row(
            m.con, "SELECT house, street_display, city_display FROM addresses "
            "WHERE zip = ? AND city_display <> '' LIMIT 1", [z])
        if not row:
            continue
        bad = z[:pos] + letter + z[pos + 1:]
        with_city.append({"probe": "zip_letters", "kind": "with city", "house": row[0], "street": row[1],
                          "city": row[2], "zip": bad, "true_zip": z, "zip_read_as": zip_key(bad)})
    no_city = [dict(c, kind="without city", city="") for c in with_city]
    cases = with_city + no_city
    run(m, cases)
    for c in cases:
        c["seen"] = c["zip_read_as"] not in ("", c["true_zip"])
    return {"tried": len(with_city), "seen": sum(c["seen"] for c in with_city),
            "with_city_correct": sum(c["status"] in AUTO and c["std_zip"] == c["true_zip"] for c in with_city),
            "without_city_status": _count(c["status"] for c in no_city), "cases": cases}


def probe_same_street() -> dict:
    rows = [{"a": a, "b": b, "key_a": street_key(a), "key_b": street_key(b)} for a, b in SAME_STREET_PAIRS]
    for r in rows:
        r["same"] = r["key_a"] == r["key_b"]
    return {"tried": len(rows), "seen": sum(not r["same"] for r in rows), "rows": rows}


def _count(values) -> dict:
    out: dict[str, int] = defaultdict(int)
    for v in values:
        out[v] += 1
    return dict(sorted(out.items()))


# ------------------------------------------------------------------- report
def _table(header: list[str], rows: list[list]) -> str:
    if not rows:
        return "<p class='none'>No cases.</p>"
    h = "".join(f"<th>{html.escape(x)}</th>" for x in header)
    b = "".join("<tr>" + "".join(f"<td>{html.escape(str(x))}</td>" for x in r) + "</tr>" for r in rows)
    return f"<div class='wrap'><table><thead><tr>{h}</tr></thead><tbody>{b}</tbody></table></div>"


def _yes(v: bool) -> str:
    return "YES" if v else "no"


def write_report(path: Path, meta: dict, res: dict) -> None:
    la, nz, zl, ss = res["lookalike"], res["nearby_zip"], res["zip_letters"], res["same_street"]
    summary = [
        ["A1/A2", "Look-alike street has the house number, the typed street is real",
         la["tried"], la["seen"], "The street was changed automatically"],
        ["A3", "House number is only in another town with the same first 3 ZIP digits",
         nz["tried"], nz["seen"], "The address was moved to the other ZIP automatically"],
        ["A4", "A letter in the ZIP code (O for 0, l for 1, S for 5)",
         zl["tried"], zl["seen"], "The ZIP was read as a different 5-digit ZIP"],
        ["B", "Two spellings of the same street name",
         ss["tried"], ss["seen"], "The two spellings got different keys"],
    ]
    kinds = [[k, v["tried"], v["seen"]] for k, v in la["by_kind"].items()]
    la_rows = [[c["kind"], c["street"], c["other_street"], c["city"], c["zip"], c["score"], c["status"],
                c["std_street"], _yes(c["seen"])]
               for c in sorted(la["cases"], key=lambda c: (not c["seen"], c["kind"], c["zip"]))]
    nz_rows = [[c["street"], f'{c["city"]} {c["zip"]}', f'{c["true_city"]} {c["true_zip"]}', c["status"],
                f'{c["std_city"]} {c["std_zip"]}'.strip(), _yes(c["seen"])]
               for c in sorted(nz["cases"], key=lambda c: (not c["seen"], c["zip"]))]
    by_true = {(c["true_zip"], c["zip"]): c for c in zl["cases"] if c["kind"] == "without city"}
    zl_rows = [[c["zip"], c["true_zip"], c["zip_read_as"] or "(blank)", c["status"], c["std_zip"],
                by_true[(c["true_zip"], c["zip"])]["status"], _yes(c["seen"])]
               for c in zl["cases"] if c["kind"] == "with city"]
    ss_rows = [[r["a"], r["b"], r["key_a"], r["key_b"], "same" if r["same"] else "DIFFERENT"]
               for r in sorted(ss["rows"], key=lambda r: r["same"])]

    def more(rows: list) -> str:
        if len(rows) <= EXAMPLES_IN_REPORT:
            return ""
        return (f"<p class='note'>The first {EXAMPLES_IN_REPORT} of {len(rows)} rows. "
                "All rows are in phase0_details.csv.</p>")

    e = html.escape
    t_summary = _table(["Probe", "What the test address is", "Tried", "Finding seen", "What 'seen' means"],
                       summary)
    t_kinds = _table(["How the names differ", "Tried", "Street changed automatically"], kinds)
    t_la = _table(["Difference", "Typed street", "Other street", "City", "ZIP", "Score", "Status",
                   "Result street", "Seen"], la_rows[:EXAMPLES_IN_REPORT]) + more(la_rows)
    t_nz = _table(["Street", "Typed city and ZIP", "House is only in", "Status", "Result city and ZIP",
                   "Seen"], nz_rows[:EXAMPLES_IN_REPORT]) + more(nz_rows)
    t_zl = _table(["Typed ZIP", "True ZIP", "Read as", "Status with city", "Result ZIP",
                   "Status without city", "Seen"], zl_rows[:EXAMPLES_IN_REPORT]) + more(zl_rows)
    t_ss = _table(["Spelling 1", "Spelling 2", "Key 1", "Key 2", "Keys"], ss_rows)
    m_made, m_db, m_src = e(meta["made"]), e(meta["db"]), e(meta["source_file"])
    m_built, m_count, m_pad, m_seed = e(meta["built_at"]), e(meta["address_count"]), e(meta["pad"]), meta["seed"]
    zl_status = e(json.dumps(zl["without_city_status"]))
    la_zips, la_pairs, nz_groups = la["zips_scanned"], la["pairs_found"], nz["groups_found"]
    zl_ok, zl_tried, ss_same, ss_tried = zl["with_city_correct"], zl["tried"], ss["tried"] - ss["seen"], ss["tried"]
    doc = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Phase 0 probe report</title>
<style>
body{{font:15px/1.5 "Segoe UI",Arial,sans-serif;color:#15202b;background:#f4f6f7;margin:0}}
main{{max-width:1100px;margin:0 auto;padding:24px 18px 60px}}
h1{{font-size:26px;margin:0 0 6px}} h2{{font-size:19px;margin:30px 0 8px}}
p{{margin:6px 0;max-width:80ch}} .note,.none{{color:#56636f;font-size:14px}}
.wrap{{overflow-x:auto;background:#fff;border:1px solid #d6dde3;border-radius:6px;margin:8px 0}}
table{{border-collapse:collapse;width:100%;font-size:14px}}
th,td{{text-align:left;padding:7px 10px;border-bottom:1px solid #d6dde3;vertical-align:top}}
th{{font-size:12px;text-transform:uppercase;letter-spacing:.04em;color:#56636f}}
td{{font-family:Consolas,"Courier New",monospace}} tr:last-child td{{border-bottom:0}}
.box{{background:#fff;border:1px solid #d6dde3;border-left:4px solid #1b5fa6;border-radius:6px;padding:10px 14px;margin:12px 0}}
</style></head><body><main>
<h1>Phase 0 probe report</h1>
<p class="note">Made {m_made} · database {m_db} · source file {m_src} ·
built {m_built} · {m_count} addresses · NYC PAD {m_pad} · seed {m_seed}</p>
<div class="box"><p><b>This file has no house numbers.</b> It has street names, cities, and ZIP codes from
the reference data. You can send it back. The file phase0_details.csv has the full test addresses.
Keep that file on this computer.</p></div>

<h2>Summary</h2>
<p>"Finding seen" is the number of test addresses where the problem happened.</p>
{t_summary}

<h2>A1/A2. Look-alike streets</h2>
<p>{la_zips} ZIP codes scanned. {la_pairs} street pairs in the same ZIP reach the
automatic-fix score ({AUTO_FIX_MIN}). For each test address, the typed street is real, and the house
number is only on the other street.</p>
{t_kinds}
{t_la}

<h2>A3. Nearby ZIP</h2>
<p>{nz_groups} street names are in two or more towns with the same first 3 ZIP digits. For each
test address, the typed city and ZIP are one town, and the house number is only in the other town.</p>
{t_nz}

<h2>A4. Letters in the ZIP code</h2>
<p>With the city: {zl_ok} of {zl_tried} rows got the correct ZIP in the end.
Without the city, the statuses were: {zl_status}.</p>
{t_zl}

<h2>B. Same street, two spellings</h2>
<p>{ss_same} of {ss_tried} pairs got the same key.</p>
{t_ss}
</main></body></html>
"""
    path.write_text(doc, encoding="utf-8")


def write_details(path: Path, res: dict) -> None:
    cols = ["probe", "kind", "house", "street", "city", "zip", "other_street", "score", "true_zip",
            "true_city", "zip_read_as", "status", "std_street", "std_city", "std_zip", "confidence",
            "reason", "seen"]
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for key in ("lookalike", "nearby_zip", "zip_letters"):
            w.writerows(res[key]["cases"])


def run_probes(db: Path, out_dir: Path, max_zips: int = 300, max_cases: int = 100,
               seed: int = 20261214, log=print) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    m = StatewideMatcher(db)
    try:
        log(f"Database: {db}")
        log(f"  NYS address points: {int(m.meta.get('address_count', 0) or 0):,} addresses")
        pad_ranges = pad_names = 0
        if m.pad:
            pad_ranges = first_row(m.con, "SELECT count(*) FROM pad_ranges", [])[0]
            pad_names = first_row(m.con, "SELECT count(*) FROM pad_alias", [])[0]
            log(f"  NYC PAD: {pad_ranges:,} house-number ranges, {pad_names:,} street names "
                "(separate tables, not in the number above)")
        else:
            log("  NYC PAD: not in this database. Run \"Add NYC PAD.bat\" to add it.")
        log("Probe A1/A2: look-alike streets ...")
        la = probe_lookalikes(m, random.Random(seed), max_zips, max_cases, log)
        log("Probe A3: nearby ZIP ...")
        nz = probe_nearby_zip(m, random.Random(seed + 1), max_cases)
        log("Probe A4: letters in the ZIP code ...")
        zl = probe_zip_letters(m, random.Random(seed + 2), max_cases)
        ss = probe_same_street()
        res = {"lookalike": la, "nearby_zip": nz, "zip_letters": zl, "same_street": ss}
        meta = {"made": dt.datetime.now().isoformat(timespec="seconds"), "db": db.name,
                "source_file": m.meta.get("source_file", ""), "built_at": m.meta.get("built_at", ""),
                "address_count": m.meta.get("address_count", ""),
                "pad": f"yes ({pad_ranges:,} ranges, {pad_names:,} street names)" if m.pad else "no",
                "seed": seed, "max_zips": max_zips, "max_cases": max_cases}
    finally:
        m.con.close()
    write_report(out_dir / "phase0_report.html", meta, res)
    write_details(out_dir / "phase0_details.csv", res)
    summary = {"meta": meta}
    for key, r in res.items():
        summary[key] = {k: v for k, v in r.items() if k not in ("cases", "rows")}
    (out_dir / "phase0_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    log("")
    log(f"{'Probe':<28}{'Tried':>8}{'Finding seen':>15}")
    for label, key in (("A1/A2 look-alike streets", "lookalike"), ("A3 nearby ZIP", "nearby_zip"),
                       ("A4 letters in the ZIP", "zip_letters"), ("B same street, 2 spellings", "same_street")):
        log(f"{label:<28}{res[key]['tried']:>8}{res[key]['seen']:>15}")
    log("")
    log(f"Report: {out_dir / 'phase0_report.html'}")
    return summary


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", type=Path, help="reference database (default: data\\ny_addresses.duckdb)")
    ap.add_argument("--out", type=Path, default=ROOT / "phase0_output")
    ap.add_argument("--zips", type=int, default=300, help="ZIP codes to scan for look-alike streets")
    ap.add_argument("--cases", type=int, default=100, help="most test addresses for each group")
    ap.add_argument("--seed", type=int, default=20261214)
    ap.add_argument("--no-open", action="store_true", help="do not open the report in the browser")
    a = ap.parse_args()
    db = a.db
    if db is None:
        db = ROOT / "data" / "ny_addresses.duckdb"
        if not db.exists():
            sample = ROOT / "data" / "sample.duckdb"
            if sample.exists():
                print("NOTE: data\\ny_addresses.duckdb was not found. Using the small SYNTHETIC sample.")
                print("      The sample has too few streets to show the findings. Build the real data first.")
                db = sample
    if not db.exists():
        raise SystemExit(f"Database not found: {db}. Run \"Build Reference.bat\" first.")
    run_probes(db, a.out, a.zips, a.cases, a.seed)
    if not a.no_open:
        try:
            import webbrowser
            webbrowser.open((a.out / "phase0_report.html").resolve().as_uri())
        except Exception:
            pass  # the path is printed above


if __name__ == "__main__":
    main()
