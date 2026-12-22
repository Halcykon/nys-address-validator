"""An apartment typed before the house number, with no unit word:
"3B 512 West 143rd St 3B" and "706 1525 Walton Ave" (Frank, 2026-12-22).

The text alone cannot tell "apartment 706, house 1525" from a Queens house
number typed with a space ("37 15 81st St") or a stray number. The reference
data decides: a reading is used only if the data has that house on that
street. See StatewideMatcher.match and two_numbers.
"""
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

from validator.normalize import Address
from validator.pipeline import validate
from validator.statewide_duckdb import StatewideMatcher, two_numbers

ROOT = Path(__file__).resolve().parents[2] / "program"

# NYS Address Points columns. Queens houses have the first part in
# PrefixAddressNumber ("37-"), as in the real file.
REF = """PrefixAddressNumber,AddressNumber,CompleteStreetName,ZipCode,ZipName,CountyName
,512,West 143rd Street,10031,New York,New York
,1525,Walton Avenue,10452,Bronx,Bronx
37-,15,81st Street,11372,Jackson Heights,Queens
37-,46,81st Street,11372,Jackson Heights,Queens
,400,East 30th Street,10016,New York,New York
,12,Myrtle Avenue,11550,Hempstead,Nassau
,42,Myrtle Avenue,11550,Hempstead,Nassau
A,203,Snowpine Village,14731,Ellicottville,Cattaraugus
"""


@pytest.fixture(scope="module")
def matcher(tmp_path_factory):
    d = tmp_path_factory.mktemp("apt_first")
    (d / "ref.csv").write_text(REF)
    db = d / "ref.duckdb"
    subprocess.run([sys.executable, str(ROOT / "scripts" / "build_reference.py"), str(d / "ref.csv"),
                    "--out", str(db)], check=True, capture_output=True)
    m = StatewideMatcher(db)
    yield m
    m.con.close()


def run(matcher, *lines):
    df = pd.DataFrame({"full": list(lines)})
    mp = {f: None for f in ("house", "street", "unit", "city", "state", "zip", "csz")} | {"full": "full"}
    return validate(df, mp, matcher)


def test_same_apartment_before_and_after_is_fixed(matcher):
    out = run(matcher, "3B 512 West 143rd St 3B, New York NY 10031",
              "3b 512 west 143rd st 3b, New York, NY 10031")
    for _, r in out.iterrows():
        assert r.status == "FIXED"
        assert r.std_address == "512 WEST 143RD STREET # 3B, NEW YORK NY 10031"
        assert "read as the apartment" in r.reason


def test_apartment_only_before_goes_to_review(matcher):
    r = run(matcher, "706 1525 Walton Ave, Bronx NY 10452").iloc[0]
    assert r.status == "REVIEW"
    assert r.std_address == "1525 WALTON AVENUE # 706, BRONX NY 10452"
    assert r.option_1.startswith("1525 WALTON AVENUE")


def test_two_different_apartments_go_to_review(matcher):
    r = run(matcher, "3B 512 West 143rd St 4C, New York NY 10031").iloc[0]
    assert r.status == "REVIEW"
    assert r.std_house == "512"


def test_both_numbers_are_houses_review_with_both(matcher):
    """12 and 42 Myrtle Ave both exist: the tool must not choose."""
    r = run(matcher, "12 42 Myrtle Ave 12, Hempstead NY 11550").iloc[0]
    assert r.status == "REVIEW"
    # The matches show the apartment too (PR 32).
    assert {r.option_1.split(",")[0], r.option_2.split(",")[0]} == {"42 MYRTLE AVENUE # 12",
                                                                     "12 MYRTLE AVENUE # 12"}


def test_queens_house_typed_with_a_space_is_not_an_apartment(matcher):
    r = run(matcher, "37 15 81st St, Jackson Heights NY 11372").iloc[0]
    assert r.status == "REVIEW"
    assert r.std_house == "37-15"
    assert r.std_unit == ""


def test_queens_house_number_from_prefix_column(matcher):
    """The build reads PrefixAddressNumber: '15 81 ST' alone is not a Queens address."""
    out = run(matcher, "37-15 81st St, Jackson Heights NY 11372", "15 81st St, Jackson Heights NY 11372",
              "203 Snowpine Village, Ellicottville NY 14731")
    assert list(out.status)[0] == "VALID"
    assert list(out.status)[1] != "VALID"
    assert list(out.status)[2] == "VALID"  # a letter prefix ("A") is not part of the house number


def test_apartment_before_queens_house(matcher):
    r = run(matcher, "4F 37-46 81st St 4F, Jackson Heights NY 11372").iloc[0]
    assert r.status == "FIXED"
    assert r.std_address == "37-46 81ST STREET # 4F, JACKSON HEIGHTS NY 11372"


def test_found_as_typed_is_not_changed(matcher):
    out = run(matcher, "400 E 30th St, New York NY 10016", "512 West 143rd St 3B, New York NY 10031")
    assert list(out.status) == ["VALID", "FIXED"]
    assert "two numbers" not in " ".join(out.reason)


@pytest.mark.parametrize("house,street,expect", [
    ("3B", "512 WEST 143RD ST 3B", ("3B", "512", "WEST 143RD ST 3B")),
    ("706", "1525 WALTON AVE", ("706", "1525", "WALTON AVE")),
    ("4F", "21-54 45TH AVE", ("4F", "21-54", "45TH AVE")),
    ("400", "30TH ST", None),        # ordinal street
    ("12", "1/2 MAIN ST", None),     # fraction
    ("12-14", "MAIN ST", None),      # range
    ("400", "30 ST", None),          # only a suffix after the number
    ("400", "E 30 ST", None),
])
def test_two_numbers_form(house, street, expect):
    assert two_numbers(Address(house=house, street=street)) == expect
