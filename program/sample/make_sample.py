"""Make SYNTHETIC sample data for tests and demos.

The addresses are generated (common street names, random house numbers);
they are not taken from the real NYS file. Output:
  sample/sample_reference.csv   - reference file in SAM-like column format
  sample/sample_input.csv       - a messy input file (split columns)
  sample/sample_input_oneline.csv - the same, one address column
"""
from __future__ import annotations

import csv
import random
from pathlib import Path

HERE = Path(__file__).parent

# (city postal name, county, zip, [(predir, name, suffix), ...], hyphen houses?)
AREAS = [
    ("ALBANY", "ALBANY", "12207", [("", "STATE", "STREET"), ("", "STATE", "AVENUE"),
                                   ("", "PEARL", "STREET"), ("", "LARK", "STREET"),
                                   ("", "MADISON", "AVENUE")], False),
    ("ALBANY", "ALBANY", "12203", [("", "WESTERN", "AVENUE"), ("", "MAIN", "AVENUE"),
                                   ("", "ALLEN", "STREET")], False),
    ("BUFFALO", "ERIE", "14202", [("", "MAIN", "STREET"), ("", "DELAWARE", "AVENUE"),
                                  ("", "PEARL", "STREET"), ("", "ELLICOTT", "STREET")], False),
    ("ROCHESTER", "MONROE", "14604", [("E", "MAIN", "STREET"), ("W", "MAIN", "STREET"),
                                      ("", "SAINT PAUL", "STREET"), ("", "CLINTON", "AVENUE")], False),
    ("ITHACA", "TOMPKINS", "14850", [("", "COLLEGE", "AVENUE"), ("", "CAYUGA", "STREET"),
                                     ("", "CASCADILLA", "STREET")], False),
    ("NEW YORK", "NEW YORK", "10036", [("W", "42ND", "STREET"), ("W", "44TH", "STREET"),
                                       ("", "BROADWAY", ""), ("", "8TH", "AVENUE")], False),
    ("NEW YORK", "NEW YORK", "10011", [("W", "24TH", "STREET"), ("W", "14TH", "STREET"),
                                       ("", "7TH", "AVENUE")], False),
    ("BROOKLYN", "KINGS", "11201", [("", "COURT", "STREET"), ("", "CLINTON", "STREET"),
                                    ("", "MONTAGUE", "STREET"), ("", "ATLANTIC", "AVENUE")], False),
    ("LONG ISLAND CITY", "QUEENS", "11101", [("", "21ST", "STREET"), ("", "36TH", "AVENUE"),
                                             ("", "VERNON", "BOULEVARD")], True),
    ("STATEN ISLAND", "RICHMOND", "10301", [("", "BAY", "STREET"), ("", "VICTORY", "BOULEVARD")], False),
]


def make_reference(rng: random.Random) -> list[dict]:
    rows = []
    for city, county, z, streets, hyphen in AREAS:
        for pre, name, suf in streets:
            houses = sorted(rng.sample(range(1, 400), 60))
            for h in houses:
                hn = f"{rng.randint(10, 45)}-{h % 100:02d}" if hyphen else str(h)
                rows.append({
                    "AddressNumber": hn, "AddressNumberSuffix": "",
                    "StreetNamePreDirectional": pre, "StreetName": name,
                    "StreetNamePostType": suf, "StreetNamePostDirectional": "",
                    "ZipCode": z, "ZipName": city, "CountyName": county,
                    "Latitude": round(40.5 + rng.random() * 2.5, 6),
                    "Longitude": round(-79 + rng.random() * 5.2, 6),
                })
    return rows


def write(path: Path, rows: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


MESSY = [
    # house, street, city, zip  (comment)
    ("{h}", "State St", "Albany", "12207"),            # valid, abbreviated
    ("{h}", "Staet Street", "Albany", "12207"),        # typo
    ("{h}", "Pearl", "Buffalo", "14202"),              # missing suffix
    ("{h}", "Delawre Ave", "Buffalo", ""),             # typo + no ZIP
    ("{h}", "West 42nd Street", "New York", "10036"),  # long form
    ("{h}", "W 42 St", "NY", "10063"),                 # ZIP digits swapped
    ("{h}", "Court St", "Brookln", ""),                # city typo, no ZIP
    ("{h}", "Montage Street", "Brooklyn", "11201"),    # typo
    ("{h}", "21st Street", "Long Island City", "11101"),
    ("{h}", "Main St", "Albany", "12207"),             # no Main St in 12207 -> not found
    ("{h}", "Victory Blvd", "Staten Island", "10301"),
    ("9999", "Lark St", "Albany", "12207"),            # house not in data
    ("{h}", "State St", "Albany", "12207"),            # house is on State AVE -> must be REVIEW
    ("", "", "", ""),                                  # empty row
]


def make_input(ref: list[dict], rng: random.Random) -> list[dict]:
    by = {}
    for r in ref:
        by.setdefault((r["ZipCode"], r["StreetName"], r["StreetNamePostType"]), []).append(r["AddressNumber"])
    pick = {
        0: ("12207", "STATE", "STREET"), 1: ("12207", "STATE", "STREET"),
        2: ("14202", "PEARL", "STREET"), 3: ("14202", "DELAWARE", "AVENUE"),
        4: ("10036", "42ND", "STREET"), 5: ("10036", "42ND", "STREET"),
        6: ("11201", "COURT", "STREET"), 7: ("11201", "MONTAGUE", "STREET"),
        8: ("11101", "21ST", "STREET"), 9: ("12207", "LARK", "STREET"),
        10: ("10301", "VICTORY", "BOULEVARD"), 12: ("12207", "STATE", "AVENUE"),
    }
    out = []
    for i, (h, st, city, z) in enumerate(MESSY):
        if "{h}" in h:
            h = rng.choice(by[pick[i]])
        out.append({"id": i + 1, "house_number": h, "street": st, "apt": "4B" if i == 4 else "",
                    "city": city, "zip": z})
    return out


PAD_COLS = ["boro", "block", "lot", "bin", "lhnd", "lhns", "lcontpar", "lsos", "hhnd", "hhns",
            "hcontpar", "hsos", "scboro", "sc5", "sclgc", "stname", "addrtype", "realb7sc",
            "validlgcs", "dapsflag", "naubflag", "parity", "b10sc", "segid", "zipcode", "physical_id"]
PAD_BORO = {"10036": 1, "10011": 1, "11201": 3, "11101": 4, "10301": 5}
# Extra names for the same street (same street code) = aliases.
PAD_ALIASES = {("10011", "7TH AVENUE"): ["FASHION AVENUE"]}
# Ranges that are only in PAD (not in the NYS sample points).
PAD_ONLY = [("10036", "W", "44TH", "STREET", 500, 520)]


def _pad_name(pre, name, suf):
    full = {"W": "WEST", "E": "EAST"}.get(pre, pre)
    name = name[:-2] if name[:-2].isdigit() else name  # PAD writes "42", not "42ND"
    return " ".join(x for x in [full, name, suf] if x)


def make_pad(ref: list[dict], rng: random.Random) -> list[dict]:
    """SYNTHETIC PAD address file in the expected bobaadr.txt layout."""
    codes, rows = {}, []

    def row(boro, z, stname, code, lo, hi):
        return {"boro": boro, "block": str(rng.randint(1, 9999)), "lot": str(rng.randint(1, 99)),
                "bin": str(boro * 1000000 + rng.randint(1, 999999)), "lhnd": lo, "lhns": "",
                "lcontpar": "", "lsos": "", "hhnd": hi, "hhns": "", "hcontpar": "", "hsos": "",
                "scboro": boro, "sc5": code, "sclgc": "01", "stname": stname, "addrtype": "",
                "realb7sc": "", "validlgcs": "01", "dapsflag": "", "naubflag": "", "parity": "",
                "b10sc": f"{boro}{code}0101", "segid": "", "zipcode": z, "physical_id": ""}

    for r in ref:
        z = r["ZipCode"]
        if z not in PAD_BORO:
            continue
        key = (z, r["StreetNamePreDirectional"], r["StreetName"], r["StreetNamePostType"])
        code = codes.setdefault(key[1:], f"{len(codes) + 10:05d}")
        b = PAD_BORO[z]
        names = [_pad_name(*key[1:])] + PAD_ALIASES.get((z, f"{r['StreetName']} {r['StreetNamePostType']}"), [])
        for n in names:
            rows.append(row(b, z, n, code, r["AddressNumber"], r["AddressNumber"]))
    for z, pre, name, suf, lo, hi in PAD_ONLY:
        code = codes.setdefault((pre, name, suf), f"{len(codes) + 10:05d}")
        rows.append(row(PAD_BORO[z], z, _pad_name(pre, name, suf), code, str(lo), str(hi)))
    return rows


def main() -> None:
    rng = random.Random(7)
    ref = make_reference(rng)
    write(HERE / "sample_reference.csv", ref)
    inp = make_input(ref, rng)
    write(HERE / "sample_input.csv", inp)
    one = [{"id": r["id"], "address": f"{r['house_number']} {r['street']}"
            + (f" Apt {r['apt']}" if r["apt"] else "") + f", {r['city']} NY {r['zip']}".rstrip()}
           for r in inp]
    write(HERE / "sample_input_oneline.csv", one)
    write(HERE / "sample_pad_bobaadr.txt", make_pad(ref, rng))
    print(f"{len(ref)} reference rows, {len(inp)} input rows")


if __name__ == "__main__":
    main()
