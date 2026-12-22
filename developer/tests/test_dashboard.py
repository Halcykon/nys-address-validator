import pandas as pd

from validator.dashboard import CHOSEN, FORM_ONLY, pct, why_counts


def test_pct():
    assert pct(0, 10) == "0%"
    assert pct(1, 300) == "<1%"
    assert pct(51, 140) == "36%"
    assert pct(3, 0) == "0%"


def test_review_groups_add_up():
    r = pd.Series(["several close matches: house 330 -> 334",
                   "the address is in another town with a similar ZIP code: ZIP 10063 -> 10036",
                   "several close matches: house 330 -> 334"])
    counts, overlap = why_counts("REVIEW", r)
    assert not overlap
    assert counts.sum() == len(r)
    assert counts.index[0] == "House number changed"


def test_fixed_changes_can_overlap():
    r = pd.Series(["street 'DELAWRE AVE' -> 'DELAWARE AVENUE'; ZIP added: 14202",
                   "street 'PEARL' -> 'PEARL STREET'",
                   "chosen by user (Match 1)",
                   "apartment written in USPS form"])
    counts, overlap = why_counts("FIXED", r)
    assert overlap
    assert counts["Street name fixed"] == 2
    assert counts["ZIP code fixed or added"] == 1
    assert counts[CHOSEN] == 1
    assert counts[FORM_ONLY] == 1


def test_other_results_use_first_part_of_reason():
    r = pd.Series(["no similar street in this ZIP/city"] * 3 + [""])
    counts, overlap = why_counts("NO_SUCH_STREET", r)
    assert not overlap and counts.sum() == 4
    assert counts.iloc[0] == 3


def test_many_reasons_are_cut_to_top():
    r = pd.Series([f"reason {i}" for i in range(10)])
    counts, _ = why_counts("INCOMPLETE", r)
    assert len(counts) == 6 and counts.sum() == 10 and "Other reasons" in counts.index


def test_empty():
    counts, overlap = why_counts("VALID", pd.Series([], dtype=str))
    assert counts.empty and not overlap
