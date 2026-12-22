"""Result names must be true (Frank, 2026-12-22).

"Correct as entered" was wrong: rows with that name could have a city added,
a city typo fixed, or even another city. Now:
- VALID = "Matched, format only": only capitals, short forms and the
  apartment format can differ. House number, street, city and ZIP are the same.
- FIXED = "Corrected": a city added or corrected, a ZIP read from a typo, or a
  street alias is a correction, and the details column says what changed.
- A city that is a different place from the city of the ZIP -> REVIEW
  (pipeline.CITY_OTHER_PLACE_REVIEW), because the city or the ZIP can be wrong.
"""
import pandas as pd
import pytest

from validator import output as O
from validator import pipeline
from validator.classify import VALID, Candidate, Result
from validator.usps import (CITY_ADDED, CITY_OTHER_NAME, CITY_OTHER_PLACE, CITY_SAME, CITY_TYPO,
                            city_change)


def test_output_names():
    assert O.WHAT["VALID"][0] == "Matched, format only"
    assert "Correct as entered" not in {w for w, _ in O.WHAT.values()}


@pytest.mark.parametrize("typed, city, zip_, kind", [
    ("Albany", "ALBANY", "12207", CITY_SAME),
    ("Mt Vernon", "MOUNT VERNON", "10550", CITY_SAME),
    ("Leroy", "LEROY", "14482", CITY_SAME),            # USPS: LE ROY, only a space differs
    ("", "ALBANY", "12207", CITY_ADDED),
    ("Albny", "ALBANY", "12207", CITY_TYPO),
    ("Queens", "JAMAICA", "11432", CITY_OTHER_NAME),   # borough name: the same place
    ("New York", "BROOKLYN", "11201", CITY_OTHER_NAME),
    ("Manhattan", "NEW YORK", "10016", CITY_OTHER_NAME),
    ("Dix Hills", "HUNTINGTON", "11746", CITY_OTHER_NAME),  # a name USPS accepts for the ZIP
    ("Brighton", "ROCHESTER", "14618", CITY_OTHER_NAME),   # a town in the ZIP
    ("Buffalo", "ALBANY", "12207", CITY_OTHER_PLACE),
    ("Queens", "ALBANY", "12207", CITY_OTHER_PLACE),   # borough names count only in NYC ZIPs
])
def test_city_change(typed, city, zip_, kind):
    assert city_change(typed, city, zip_)[0] == kind


class Fake:
    """Every address matches exactly: 349 STATE STREET, ALBANY 12207."""
    def match(self, addrs, progress=None):
        return [Result(VALID, 1.0, c, [c], "NYS address points", "exact match")
                for a in addrs for c in [Candidate(1.0, a.house, "STATE STREET", "ALBANY", "12207")]]


def run(cities):
    df = pd.DataFrame([{"s": "349 State St", "c": c, "z": "12207"} for c in cities])
    return pipeline.validate(df, {"street": "s", "city": "c", "zip": "z"}, Fake())


def test_city_decides_the_result():
    res = run(["albany", "", "Albny", "Buffalo"])
    assert list(res.status) == ["VALID", "FIXED", "FIXED", "REVIEW"]
    assert res.reason.iloc[0] == "exact match"
    assert res.reason.iloc[1] == "city added: ALBANY"
    assert res.reason.iloc[2] == "city 'ALBNY' -> 'ALBANY' (spelling)"
    assert "city 'BUFFALO' is not the city of ZIP 12207 (ALBANY)" in res.reason.iloc[3]
    assert res.option_1.iloc[3]  # the match is Match 1 for the person who checks it
    out = O.build_output(res)
    assert list(out.val_what_happened[:3]) == ["Matched, format only", "Corrected by the tool",
                                               "Corrected by the tool"]
    assert out.val_mailing_decision.iloc[3] == O.CHECK


def test_other_place_rule_can_be_turned_off(monkeypatch):
    monkeypatch.setattr(pipeline, "CITY_OTHER_PLACE_REVIEW", False)
    res = run(["Buffalo"])
    assert res.status.iloc[0] == "FIXED"
    assert "BUFFALO" in res.reason.iloc[0] and "exact match" not in res.reason.iloc[0]
