"""Apartment and unit text in the output (Frank's examples, 2026-12-21).

The unit is written in USPS form (Publication 28): the short unit word and
the number ("APT 1", "BLDG 18 APT 15", "FL 2"). "#" only when the kind of
unit is not known ("# 316"). Text that is not a unit (a business name
before the house number, a ZIP code, numbers stuck to a city) is never a unit.
"""
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

from validator import output as O
from validator.normalize import from_parts, parse_full, split_unit, unit_parts, usps_unit
from validator.pipeline import validate
from validator.statewide_duckdb import StatewideMatcher

ROOT = Path(__file__).resolve().parents[2] / "program"

REFERENCE = [
    ("EASTERN BOULEVARD", "ROCHESTER", "14610", range(4400, 4500)),
    ("BIRCH STREET", "ALBANY", "12207", range(1, 200)),
    ("MAIN STREET", "ALBANY", "12207", range(1, 200)),
    ("ELM STREET", "ALBANY", "12207", range(1, 200)),
    ("OAK STREET", "ALBANY", "12207", range(1, 200)),
    ("LINDEN BOULEVARD", "ALBANY", "12207", range(250, 350)),
    ("EAST 29TH STREET", "NEW YORK", "10016", range(200, 400)),
]

# (input address, corrected address, apartment column)
CASES = [
    ("Super 8- 4450 Eastern BLVD, Rochester NY 14610", "4450 EASTERN BLVD, ROCHESTER NY 14610", ""),
    ("123 BIRCH ST #2ND FL REAR, Albany NY 12207", "123 BIRCH ST FL 2 REAR, ALBANY NY 12207", "FL 2 REAR"),
    ("12 MAIN ST APT 1, Albany NY 12207", "12 MAIN ST APT 1, ALBANY NY 12207", "APT 1"),
    ("50 ELM ST BLDING 18, APT 15, Albany NY 12207", "50 ELM ST BLDG 18 APT 15, ALBANY NY 12207", "BLDG 18 APT 15"),
    ("12 MAIN ST APT B, Albany NY 12207", "12 MAIN ST APT B, ALBANY NY 12207", "APT B"),
    ("40 OAK ST 2ND FLOOR #7, Albany NY 12207", "40 OAK ST FL 2 # 7, ALBANY NY 12207", "FL 2 # 7"),
    ("BLDG C 305 LINDEN BLVD D23, Albany NY 12207", "305 LINDEN BLVD BLDG C # D23, ALBANY NY 12207", "BLDG C # D23"),
    ("316 E 29TH ST 10016 316, New York NY 10016", "316 E 29TH ST # 316, NEW YORK NY 10016", "# 316"),
]


@pytest.fixture(scope="module")
def matcher(tmp_path_factory):
    d = tmp_path_factory.mktemp("units")
    rows = ["AddressNumber,CompleteStreetName,ZipCode,ZipName,CountyName,Latitude,Longitude"]
    for street, city, z, houses in REFERENCE:
        rows.extend(f"{h},{street},{z},{city},,42.65,-73.75" for h in houses)
    (d / "ref.csv").write_text("\n".join(rows) + "\n", encoding="utf-8")
    p = subprocess.run([sys.executable, str(ROOT / "scripts" / "build_reference.py"), str(d / "ref.csv"),
                        "--out", str(d / "ref.duckdb")], capture_output=True, text=True)
    assert p.returncode == 0, p.stdout + p.stderr
    m = StatewideMatcher(d / "ref.duckdb")
    yield m
    m.con.close()


def test_usps_unit_words():
    for typed, want in [("APT 1", "APT 1"), ("Apartment B", "APT B"), ("APT #4", "APT 4"), ("#7", "# 7"),
                        ("4B", "# 4B"), ("BLDING 18 APT 15", "BLDG 18 APT 15"), ("Building C", "BLDG C"),
                        ("2ND FLOOR", "FL 2"), ("3 FLOOR", "FL 3"), ("FLOOR 3RD", "FL 3"),
                        ("#2ND FL REAR", "FL 2 REAR"), ("2ND FLOOR #7", "FL 2 # 7"), ("Suite 100", "STE 100"),
                        ("Rear", "REAR"), ("Upper", "UPPER"), ("UPPR", "UPPR"), ("Lower Rear", "LOWER REAR"),
                        ("LOWR REAR", "LOWR REAR"), ("Front", "FRONT"), ("Lobby", "LOBBY"), ("Basement", "BSMT"), ("LOT 12", "LOT 12"), ("", "")]:
        assert usps_unit(typed) == want, typed
    # The same text again gives the same result.
    for u in ("APT 1", "# 4B", "FL 2 REAR", "BLDG C # D23"):
        assert usps_unit(u) == u


def test_unit_parts_from_the_street():
    assert split_unit("BIRCH ST #2ND FL REAR") == ("BIRCH ST", "FL 2 REAR")
    assert split_unit("ELM ST BLDING 18, APT 15") == ("ELM ST", "BLDG 18 APT 15")
    assert split_unit("BLDG C 305 LINDEN BLVD D23") == ("305 LINDEN BLVD D23", "BLDG C")
    # A business name before the house number is not a unit.
    a = from_parts(None, "Super 8- 4450 Eastern BLVD", None, "Rochester", "14610")
    assert (a.house, a.street, a.unit) == ("4450", "EASTERN BLVD", "")
    assert a.remarks == ["text before the house number left out: SUPER 8"]
    a = parse_full("Super 8- 4450 Eastern BLVD, Rochester NY 14610")
    assert (a.house, a.street, a.unit, a.zip) == ("4450", "EASTERN BLVD", "", "14610")
    # A ZIP code in the street line is the ZIP, and the number after it is the unit.
    a = from_parts("316", "E 29TH ST 10016 316", None, "New York", None)
    assert (a.street, a.zip, a.unit) == ("E 29TH ST", "10016", "# 316")
    # A city after a comma in the street column; numbers stuck to it are left out.
    a = from_parts("316", "E 29TH ST, NEW YOR809", None, None, None)
    assert (a.street, a.unit, a.city) == ("E 29TH ST", "", "NEW YOR")
    # Street names that look like these forms do not change.
    for s in ("W 42 ST", "COUNTY ROUTE 12", "AVENUE J", "PIER 40", "NORTH 5 MAIN ST"):
        a = from_parts(None, s, None, None, None)
        assert a.street == s and a.unit == "" and not a.remarks, s


@pytest.mark.parametrize("full", [True, False])
def test_franks_examples(matcher, full):
    if full:
        df = pd.DataFrame({"a": [c[0] for c in CASES]})
        res = validate(df, {"full": "a"}, matcher)
    else:  # house, street, city, ZIP columns
        rows = []
        for line, _, _ in CASES:
            street, city_zip = line.rsplit(",", 1)
            house, _, rest = street.partition(" ")
            if not house[0].isdigit():
                house, rest = "", street
            rows.append({"h": house, "s": rest, "c": city_zip.split(" NY ")[0], "z": city_zip.split()[-1]})
        res = validate(pd.DataFrame(rows), {"house": "h", "street": "s", "city": "c", "zip": "z"}, matcher)
    out = O.build_output(res)
    for i, (line, corrected, apt) in enumerate(CASES):
        assert res.status.iloc[i] in ("VALID", "FIXED"), (line, res.status.iloc[i], res.reason.iloc[i])
        assert out[O.CORRECTED].iloc[i] == corrected, line
        assert out["val_apt_unit"].iloc[i] == apt, line
    assert "text before the house number left out: SUPER 8" in res.reason.iloc[0]


def test_hash_only_before_a_unit_number():
    """Frank, 2026-12-22: '#' was put in front of words that are not a unit number."""
    for typed, want in [("APT4B", "APT 4B"), ("APARTMENT-4B", "APT 4B"), ("APTB", "APT B"), ("FL2", "FL 2"), ("2FL", "FL 2"),
                        ("2NDFLOOR", "FL 2"), ("STE100", "STE 100"), ("FIRST FLOOR", "FL 1"),
                        ("FLOOR SECOND", "FL 2"), ("GROUND FLOOR", "GROUND FL"), ("APT 4 B", "APT 4B"),
                        ("APT 3 LEFT", "APT 3 LEFT"), ("APT 2 & 3", "APT 2"), ("PRIVATE HOUSE", ""),
                        ("N/A", ""), ("NONE", ""), ("C/O SMITH", ""), ("APT 5 ATTN JONES", "APT 5"),
                        ("4B", "# 4B"), ("#7", "# 7"), ("B", "# B")]:
        assert usps_unit(typed) == want, typed
        assert usps_unit(want) == want, want  # the same text again gives the same result
    # (unit, words left out, why a person must check the row)
    assert unit_parts("PRIVATE HOUSE") == ("", "PRIVATE HOUSE", "")
    assert unit_parts("C/O SMITH") == ("", "C/O SMITH", "left out of the apartment: C/O SMITH")
    assert unit_parts("APT 2 & 3") == ("APT 2", "AND 3", "left out of the apartment: AND 3")
    assert unit_parts("N/A") == ("", "", "")
    assert unit_parts("2 FL 373") == ("FL 2 # 373", "", "not clear what 373 is")
    assert unit_parts("2ND FLOOR #7") == ("FL 2 # 7", "", "")
    assert unit_parts("APT 8G # D # 8G") == ("APT 8G", "D 8G", "apartment 8G typed two times")


def test_words_left_out_of_the_apartment_are_in_the_reason(matcher):
    df = pd.DataFrame({"h": ["12", "12", "12"], "s": ["MAIN ST", "MAIN ST", "MAIN ST APT 3 PRIVATE"],
                       "u": ["PRIVATE HOUSE", "APT4B", ""], "c": ["Albany"] * 3, "z": ["12207"] * 3})
    res = validate(df, {"house": "h", "street": "s", "unit": "u", "city": "c", "zip": "z"}, matcher)
    out = O.build_output(res)
    assert list(out["val_apt_unit"]) == ["", "APT 4B", "APT 3"]
    assert out[O.CORRECTED].iloc[0] == "12 MAIN ST, ALBANY NY 12207"
    assert out[O.CORRECTED].iloc[1] == "12 MAIN ST APT 4B, ALBANY NY 12207"
    assert "left out of the apartment: PRIVATE HOUSE" in res.reason.iloc[0]
    assert "left out of the apartment: PRIVATE" in res.reason.iloc[2]


FRANK_1222_REFERENCE = [
    ("WEST 31ST STREET", "NEW YORK", "10001", range(1, 100)),
    ("PITT STREET", "NEW YORK", "10002", range(1, 200)),
    ("EAST 10TH STREET", "NEW YORK", "10009", range(1, 500)),
    ("BROADWAY", "NEW YORK", "10012", range(400, 700)),
    ("EAST 29TH STREET", "NEW YORK", "10016", range(1, 400)),
]

# Frank's rows, 2026-12-22 (house numbers made up). (input, status, corrected, reason has)
FRANK_1222_CASES = [
    ("4 w 31st hotel wolcott1009 New York NY 10001", "REVIEW", "", ""),
    ("12 Pitt street c/0 BRC F New York NY 10002", "REVIEW", "", "left out of the apartment: C/O BRC F"),
    ("APT 8G 300 E 10th st ave D 8G New York NY 10009", "REVIEW", "", "apartment 8G typed two times"),
    ("500 broadway 2 FL 373 New York NY 10012", "REVIEW", "", "not clear what 373 is"),
    ("500 broadway 2 FL 373, New York NY 10012", "REVIEW", "", "not clear what 373 is"),
    ("29 East 29th sr 10016 306 New York NY", "FIXED", "29 E 29TH ST # 306, NEW YORK NY 10016", ""),
    ("29 East 29th sr 10016 306, New York NY", "FIXED", "29 E 29TH ST # 306, NEW YORK NY 10016", ""),
    ("12 Pitt street, new410", "REVIEW", "", "numbers left out of the city: NEW410"),
    # At most one "#" in an address (Frank, 2026-12-22).
    ("12 Pitt street #2 #7, New York NY 10002", "REVIEW", "", "more than one # in the apartment: # 2 # 7"),
    ("12 Pitt street #2, New York NY 10002", "VALID", "12 PITT ST # 2, NEW YORK NY 10002", ""),
]


@pytest.fixture(scope="module")
def nyc_matcher(tmp_path_factory):
    d = tmp_path_factory.mktemp("units_nyc")
    rows = ["AddressNumber,CompleteStreetName,ZipCode,ZipName,CountyName,Latitude,Longitude"]
    for street, city, z, houses in FRANK_1222_REFERENCE + [("PITT STREET", "NEW", "10002", range(1, 200))]:
        rows.extend(f"{h},{street},{z},{city},,40.7,-73.9" for h in houses)
    (d / "ref.csv").write_text("\n".join(rows) + "\n", encoding="utf-8")
    p = subprocess.run([sys.executable, str(ROOT / "scripts" / "build_reference.py"), str(d / "ref.csv"),
                        "--out", str(d / "ref.duckdb")], capture_output=True, text=True)
    assert p.returncode == 0, p.stdout + p.stderr
    m = StatewideMatcher(d / "ref.duckdb")
    yield m
    m.con.close()


def test_franks_rows_with_unclear_apartments_go_to_review(nyc_matcher):
    res = validate(pd.DataFrame({"a": [c[0] for c in FRANK_1222_CASES]}), {"full": "a"}, nyc_matcher)
    out = O.build_output(res)
    for i, (line, status, corrected, why) in enumerate(FRANK_1222_CASES):
        assert res.status.iloc[i] == status, (line, res.status.iloc[i], res.reason.iloc[i])
        if corrected:
            assert out[O.CORRECTED].iloc[i] == corrected, line
        assert why in res.reason.iloc[i], (line, res.reason.iloc[i])
        assert "# C" not in out[O.CORRECTED].iloc[i] and "# D" not in out[O.CORRECTED].iloc[i], line


def test_cut_off_street_type_stuck_to_the_apartment():
    """Frank, 2026-12-22: 'frederick douglass BO27E' -> '# BO27E'. BO is a cut-off BOULEVARD."""
    for street, unit, want in [("FREDERICK DOUGLASS BO27E", "", ("FREDERICK DOUGLASS", "# 27E")),
                               ("FREDERICK DOUGLASS", "BO27E", ("FREDERICK DOUGLASS", "# 27E")),
                               ("LENOX AV5F", "", ("LENOX", "# 5F")),
                               ("MALCOLM X BL4A", "", ("MALCOLM X", "# 4A"))]:
        a = from_parts("2300", street, unit, "New York", "10027")
        assert (a.street, a.unit) == want, street
        assert a.doubts and "read as street type" in a.doubts[0], street
    # The street has a type of its own, or the text is a unit word: no change.
    for street, unit, want in [("OCEAN PKWY BO2", "", "OCEAN PKWY BO2"), ("MAIN ST", "FL2", "MAIN ST"),
                               ("MAIN ST", "B12", "MAIN ST"), ("MAIN", "PH2", "MAIN")]:
        a = from_parts("1", street, unit, None, None)
        assert a.street == want and not a.doubts, (street, unit)


def test_cut_off_street_type_goes_to_review(nyc_matcher):
    res = validate(pd.DataFrame({"a": ["12 pitt BO27E, New York NY 10002", "12 pitt street BLVD7, New York NY 10002"]}),
                   {"full": "a"}, nyc_matcher)
    assert res.status.iloc[0] == "REVIEW", res.reason.iloc[0]
    assert "BO27E read as street type BO + apartment 27E" in res.reason.iloc[0]
    assert res.std_unit.iloc[0] == "# 27E"
    assert res.option_1.iloc[0] == "12 PITT STREET # 27E, NEW YORK NY 10002"  # Match 1 shows the apartment


def test_position_words_stay_as_typed(nyc_matcher):
    """Frank, 2026-12-22: 'lower rear' became 'LOWR REAR'; he wants the words as typed."""
    lines = ["12 Pitt Street Lower Rear, New York NY 10002", "12 Pitt Street Lower Rear New York NY 10002",
             "12 Pitt Street Upper New York NY 10002", "12 Pitt Street LOWR REAR, New York NY 10002"]
    res = validate(pd.DataFrame({"a": lines}), {"full": "a"}, nyc_matcher)
    out = O.build_output(res)
    assert list(out[O.CORRECTED]) == ["12 PITT ST LOWER REAR, NEW YORK NY 10002",
                                      "12 PITT ST LOWER REAR, NEW YORK NY 10002",
                                      "12 PITT ST UPPER, NEW YORK NY 10002",
                                      "12 PITT ST LOWR REAR, NEW YORK NY 10002"]
    # A town whose name starts with such a word keeps it.
    a = parse_full("10 Main St Upper Jay NY 12987")
    assert (a.city, a.unit) == ("UPPER JAY", "")


# Frank, 2026-12-22: the apartment was missing from "Best match" (Match 1-3).
# House numbers made up. (input, apartment, Match 1 in the output file or "" if not REVIEW)
APT_IN_MATCH_REFERENCE = [
    ("WATER STREET", "NEW YORK", "10002", range(100, 700)),
    ("ADAM CLAYTON POWELL JR BOULEVARD", "NEW YORK", "10027", range(2000, 2400)),
    ("BROADWAY", "NEW YORK", "10012", range(400, 700)),
    ("STATE STREET", "ALBANY", "12207", range(1, 500)),
    ("STATE ROUTE 9W", "ALBANY", "12207", range(1, 500)),
]


@pytest.fixture(scope="module")
def apt_matcher(tmp_path_factory):
    d = tmp_path_factory.mktemp("apt_in_match")
    rows = ["AddressNumber,CompleteStreetName,ZipCode,ZipName,CountyName,Latitude,Longitude"]
    for street, city, z, houses in APT_IN_MATCH_REFERENCE:
        rows.extend(f"{h},{street},{z},{city},,40.7,-73.9" for h in houses)
    (d / "ref.csv").write_text("\n".join(rows) + "\n", encoding="utf-8")
    p = subprocess.run([sys.executable, str(ROOT / "scripts" / "build_reference.py"), str(d / "ref.csv"),
                        "--out", str(d / "ref.duckdb")], capture_output=True, text=True)
    assert p.returncode == 0, p.stdout + p.stderr
    m = StatewideMatcher(d / "ref.duckdb")
    yield m
    m.con.close()


def test_apartment_is_in_every_match_and_never_lost(apt_matcher):
    cases = [
        ("242 waterstreet 1a, manhattan 10002", "# 1A", ""),
        ("2100 adam clayton powell 5h, New York NY 10027", "# 5H", ""),
        ("447 broadway 2 fl 373, New York NY 10012", "FL 2 # 373", "447 BROADWAY FL 2 # 373, NEW YORK NY 10012"),
        ("349 State 5h, Albany NY 12207", "# 5H", "349 STATE ST # 5H, ALBANY NY 12207"),
        # Not an apartment: part of the street name, or only a number.
        ("12 route 9w, Albany NY 12207", "", None),
        ("12 state 12, Albany NY 12207", "", None),
    ]
    res = validate(pd.DataFrame({"a": [c[0] for c in cases]}), {"full": "a"}, apt_matcher)
    out = O.build_output(res)
    for i, (line, unit, match1) in enumerate(cases):
        assert res.std_unit.iloc[i] == unit, (line, res.std_unit.iloc[i], res.reason.iloc[i])
        if match1 is not None:
            assert out[O.MATCHES[0]].iloc[i] == match1, (line, out[O.MATCHES[0]].iloc[i])
        if res.status.iloc[i] == "REVIEW" and unit:
            assert res.option_1.iloc[i] == res.std_address.iloc[i], line


def test_accepting_a_match_writes_the_apartment_once(apt_matcher):
    from validator.choices import apply_choice
    from validator.review_store import restore
    res = validate(pd.DataFrame({"a": ["447 broadway 2 fl 373, New York NY 10012"]}), {"full": "a"}, apt_matcher)
    want = "447 BROADWAY FL 2 # 373, NEW YORK NY 10012"
    done = res.copy()
    assert apply_choice(done, [0], "Match 1") == 1
    assert done.std_address.iloc[0] == want and done.std_street.iloc[0] == "BROADWAY"
    # A choice saved by an older version (match line without the apartment) still loads.
    old = pd.DataFrame({"row": [0], "choose": ["Match 1"], "line": ["447 BROADWAY, NEW YORK NY 10012"]})
    again = res.copy()
    assert restore(again, old) == (1, 0)
    assert again.std_address.iloc[0] == want
