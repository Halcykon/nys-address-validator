"""Find the real address in messy address text (Frank, 2026-12-22).

Frank's files have the house number, street and apartment in one column, and the
city and ZIP in their own columns. The text often has extra words or numbers. The
tool does not try to know the kind of error: it looks for a real house number and
street of the reference data in the text. A repeat (house typed twice, the ZIP in
front) is corrected; other left-over text goes to review and is shown in
val_text_not_used, never dropped without a note.
"""
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

from validator import output as O
from validator.find_in_text import tokens
from validator.pipeline import validate
from validator.statewide_duckdb import StatewideMatcher

ROOT = Path(__file__).resolve().parents[2] / "program"

REF = """AddressNumber,CompleteStreetName,ZipCode,ZipName,CountyName
100,State Street,12207,Albany,Albany
5,Main Street,12207,Albany,Albany
8,South Allen Street,12208,Albany,Albany
88,South Allen Street,12208,Albany,Albany
20,Clintwood Drive,14620,Rochester,Monroe
120,Clintwood Drive,14620,Rochester,Monroe
27,Peninsula Boulevard,11550,Hempstead,Nassau
22,Parkwood Street,12203,Albany,Albany
22,Parkwood Street,12208,Albany,Albany
555,Front Street,11550,Hempstead,Nassau
196,South Allen Street,12208,Albany,Albany
"""


@pytest.fixture(scope="module")
def matcher(tmp_path_factory):
    d = tmp_path_factory.mktemp("fit")
    (d / "ref.csv").write_text(REF)
    db = d / "ref.duckdb"
    subprocess.run([sys.executable, str(ROOT / "scripts" / "build_reference.py"), str(d / "ref.csv"),
                    "--out", str(db)], check=True, capture_output=True)
    m = StatewideMatcher(db)
    yield m
    m.con.close()


def run(matcher, rows):
    """rows: (address, city, zip). Mapped like Frank's file."""
    df = pd.DataFrame(rows, columns=["Address", "City", "Zip"])
    mp = {f: None for f in ("house", "street", "unit", "state", "csz")} | \
        {"full": "Address", "city": "City", "zip": "Zip"}
    return validate(df, mp, matcher)


def one(matcher, addr, city="Albany", zip_="12207"):
    return run(matcher, [(addr, city, zip_)]).iloc[0]


@pytest.mark.parametrize("addr,repeat", [
    ("12207 100 State St", "12207"),           # the ZIP typed in front
    ("100 100 State St", "100"),               # the house number typed twice
    ("100 State St 100 State St", "100 STATE ST"),  # the address typed twice
    ("100 State St Albany NY", ""),            # the city and state in the address cell
])
def test_a_repeat_is_corrected(matcher, addr, repeat):
    r = one(matcher, addr)
    assert r.status in ("FIXED", "VALID"), (addr, r.status, r.reason)
    assert r.std_address == "100 STATE STREET, ALBANY NY 12207"
    assert r.unused_text == ""
    if repeat:
        assert f"repeated text left out: {repeat}" in r.reason


def test_house_number_glued_to_the_street(matcher):
    r = one(matcher, "100STATE ST")
    assert r.status == "FIXED" and r.std_address == "100 STATE STREET, ALBANY NY 12207"
    r = one(matcher, "555FRONT STREET", "Hempstead", "11550")
    assert r.status == "FIXED" and r.std_house == "555"
    r = one(matcher, "196S ALLEN ST", "Albany", "12208")
    assert r.status == "FIXED" and r.std_street == "SOUTH ALLEN STREET"


def test_other_text_goes_to_review_and_is_shown(matcher):
    r = one(matcher, "100 State St XQ7 CALL MOM")
    assert r.status == "REVIEW"
    assert r.option_1.startswith("100 STATE STREET")
    assert r.unused_text == "XQ7 CALL MOM"
    out = O.build_output(run(matcher, [("100 State St XQ7 CALL MOM", "Albany", "12207")]))
    assert out[O.LEFTOVER].iloc[0] == "XQ7 CALL MOM"
    assert out["val_problem_type"].iloc[0] == "Extra text in the address"


def test_a_number_in_front_goes_to_review(matcher):
    # Frank: "3" in front can be a code or an apartment. A person decides.
    for addr in ("3 100 State St", "01 100 State St", "34 100 State St"):
        r = one(matcher, addr)
        assert r.status == "REVIEW", addr
        assert "100 STATE STREET" in r.option_1


def test_two_numbers_typed_apart_are_not_one_house_number(matcher):
    # The parser joined "8 8" into 88 and "01 20" into 120, both real houses.
    r = one(matcher, "8 8 S Allen Street", "Albany", "12208")
    assert r.status == "FIXED" and r.std_house == "8"
    r = one(matcher, "01 20 Clintwood Drive", "Rochester", "14620")
    assert not (r.status in ("VALID", "FIXED") and r.std_house == "120")


def test_apartment_in_the_cell_is_kept_with_a_city_column(matcher):
    # The parser read "Apt. 3" as the city; the City column then replaced it.
    r = one(matcher, "100 State St.,  Apt. 3")
    assert r.status == "VALID" and r.std_unit == "APT 3"
    r = one(matcher, "100 State St APT4B")
    assert r.std_unit == "APT 4B" and r.status in ("VALID", "FIXED")
    r = one(matcher, "100 State St APT 5 5")
    assert r.std_unit == "APT 5" and r.status in ("VALID", "FIXED")


def test_words_the_parser_does_not_know_are_not_lost(matcher):
    r = one(matcher, "27 Peninsula Boulevard 2nd fl do not use", "Hempstead", "11550")
    assert r.status == "REVIEW"
    assert "DO NOT USE" in r.unused_text
    r = one(matcher, "100 State St 4738468214")
    assert "4738468214" not in r.std_unit  # a phone number is not an apartment


def test_two_real_addresses_go_to_review_with_both(matcher):
    r = one(matcher, "100 State St 5 Main St")
    assert r.status == "REVIEW"
    opts = {r.option_1.split(",")[0], r.option_2.split(",")[0]}
    assert opts == {"100 STATE STREET", "5 MAIN STREET"}


def test_same_street_in_two_zips_of_the_city(matcher):
    r = one(matcher, "22 22 Parkwood St", "Albany", "")
    assert r.status == "REVIEW"
    assert {r.option_1[-5:], r.option_2[-5:]} == {"12203", "12208"}


def test_no_real_address_is_not_ok_to_mail(matcher):
    for addr in ("9999 State St", "3 9999 State St", "9999 9999 State St XQ7", "9999STATE ST"):
        assert one(matcher, addr).status not in ("VALID", "FIXED"), addr


def test_tokens():
    assert tokens("349STATE St, APT4B #2") == ["349", "STATE", "ST", "APT", "4B", "#", "2"]
    assert tokens("75-11ROOSEVELT AVE") == ["75-11", "ROOSEVELT", "AVE"]
    assert tokens("10 1/2 MAIN ST XQ7") == ["10", "1/2", "MAIN", "ST", "XQ7"]
