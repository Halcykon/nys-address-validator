"""Output addresses in USPS Publication 28 form (check of 2026-12-21).

A test of 9,000 real New York addresses found these problems in the output:
- NYC PAD matches had the borough as the city ("QUEENS", "MANHATTAN").
  USPS uses "NEW YORK" for Manhattan and the post office name in Queens.
- Less common street suffixes were written out ("ROCKY GLEN", not "ROCKY GLN").
- Punctuation stayed in the street ("O'BRIEN AVE").
- Some city names had the NYS spelling, not the USPS one ("LEROY", not "LE ROY").
"""
import pytest

from validator import output as O
from validator.usps import NYC_POSTAL_CITY, USPS_SUFFIX, usps_city


@pytest.mark.parametrize("street, expected", [
    ("ROCKY GLEN", "ROCKY GLN"),
    ("SOUTH BLUFF", "SOUTH BLF"),  # the direction is the name, as in "EAST ST"
    ("REGULUS COURSE", "REGULUS CRSE"),
    ("BREEZEWOOD COMMON", "BREEZEWOOD CMN"),
    ("NORTH RIDGE ESTATE", "N RIDGE EST"),
    ("MODENA COUNTRY CLUB", "MODENA COUNTRY CLB"),
    ("O'BRIEN AVENUE", "OBRIEN AVE"),
    ("ST. JAMES PLACE", "ST JAMES PL"),
    # unchanged rules
    ("WEST 42ND STREET", "W 42ND ST"),
    ("PARK AVENUE SOUTH", "PARK AVE S"),
    ("EAST STREET", "EAST ST"),
    ("BROADWAY", "BROADWAY"),
    ("ROUTE 9", "ROUTE 9"),
])
def test_usps_street(street, expected):
    assert O.usps_street(street) == expected


def test_suffix_table_has_the_usps_short_forms():
    for name, short in {"AVENUE": "AVE", "BOULEVARD": "BLVD", "GLEN": "GLN", "CREEK": "CRK",
                        "HOLLOW": "HOLW", "TRACE": "TRCE", "ESTATES": "ESTS", "STREET": "ST"}.items():
        assert USPS_SUFFIX[name] == short


@pytest.mark.parametrize("zip_, city", [
    ("10016", "NEW YORK"), ("11375", "FOREST HILLS"), ("11432", "JAMAICA"), ("11101", "LONG ISLAND CITY"),
    ("11354", "FLUSHING"), ("11201", "BROOKLYN"), ("10451", "BRONX"), ("10301", "STATEN ISLAND"),
    ("11005", "FLORAL PARK"),
])
def test_nyc_postal_city(zip_, city):
    assert NYC_POSTAL_CITY[zip_] == city


def test_no_borough_only_names_for_manhattan_and_queens():
    assert "MANHATTAN" not in NYC_POSTAL_CITY.values()
    assert "QUEENS" not in NYC_POSTAL_CITY.values()
    assert "10000" not in NYC_POSTAL_CITY  # Central Park in PAD: not a USPS ZIP


def test_usps_city_spelling():
    assert usps_city("Leroy", "14482") == "LE ROY"
    assert usps_city("MCGRAW", "13101") == "MC GRAW"
    assert usps_city("LEROY", "14416") == "LEROY"  # only for the ZIP where USPS spells it so
    assert usps_city("albany", "12207") == "ALBANY"
    assert O.usps_line("8807", "KEENEY ROAD", "", "LEROY", "14482") == "8807 KEENEY RD, LE ROY NY 14482"
