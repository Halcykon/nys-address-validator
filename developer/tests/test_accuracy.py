"""Accuracy test on the synthetic sample: golden set + generated typos.

The key number is the WRONG-FIX rate: rows marked FIXED (or VALID) whose
result is not the true address. It must stay near zero.
"""
import random
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

from validator.normalize import street_key
from validator.pipeline import validate
from validator.statewide_duckdb import StatewideMatcher

ROOT = Path(__file__).resolve().parents[2] / "program"


@pytest.fixture(scope="module", params=["plain", "with_pad"])
def matcher(request):
    """Run every accuracy test without and with the NYC PAD tables."""
    db = ROOT.parent / "data" / f"test_accuracy_{request.param}.duckdb"
    subprocess.run([sys.executable, str(ROOT / "sample" / "make_sample.py")],
                   check=True, capture_output=True)
    subprocess.run([sys.executable, str(ROOT / "scripts" / "build_reference.py"),
                    str(ROOT / "sample" / "sample_reference.csv"), "--out", str(db)],
                   check=True, capture_output=True)
    if request.param == "with_pad":
        subprocess.run([sys.executable, str(ROOT / "scripts" / "build_pad.py"),
                        str(ROOT / "sample" / "sample_pad_bobaadr.txt"), "--db", str(db)],
                       check=True, capture_output=True)
    m = StatewideMatcher(db)
    assert (m.pad is not None) == (request.param == "with_pad")
    yield m
    m.con.close()


def _ref():
    return pd.read_csv(ROOT / "sample" / "sample_reference.csv", dtype=str).fillna("")


def _street(r):
    return " ".join(x for x in [r.StreetNamePreDirectional, r.StreetName, r.StreetNamePostType] if x)


def _typo(s: str, rng: random.Random) -> str:
    letters = [i for i, ch in enumerate(s) if ch.isalpha()]
    i = rng.choice(letters)
    kind = rng.choice(["swap", "drop", "dup"])
    if kind == "swap" and i + 1 < len(s) and s[i + 1].isalpha():
        return s[:i] + s[i + 1] + s[i] + s[i + 2:]
    if kind == "drop":
        return s[:i] + s[i + 1:]
    return s[:i] + s[i] + s[i:]


MAPPING = {"house": "h", "street": "s", "city": "c", "zip": "z", "unit": None, "state": None, "full": None}


def test_golden_all_valid(matcher):
    ref = _ref().sample(300, random_state=1)
    df = pd.DataFrame({"h": ref.AddressNumber, "s": [_street(r) for r in ref.itertuples()],
                       "c": ref.ZipName, "z": ref.ZipCode})
    out = validate(df, MAPPING, matcher)
    assert (out.status == "VALID").mean() == 1.0


def test_typos_no_wrong_fixes(matcher):
    rng = random.Random(3)
    ref = _ref().sample(300, random_state=2)
    rows, truth = [], []
    for r in ref.itertuples():
        st = _street(r)
        kind = rng.choice(["street", "suffix_drop", "zip", "nozip", "city"])
        h, s, c, z = r.AddressNumber, st, r.ZipName, r.ZipCode
        if kind == "street":
            s = _typo(st, rng)
        elif kind == "suffix_drop":
            s = " ".join(x for x in [r.StreetNamePreDirectional, r.StreetName] if x)
        elif kind == "zip":
            z = z[:3] + z[4] + z[3]
        elif kind == "nozip":
            z = ""
        elif kind == "city":
            c = _typo(c, rng)
            z = ""
        rows.append({"h": h, "s": s, "c": c, "z": z})
        truth.append((h, street_key(st), r.ZipCode))
    out = validate(pd.DataFrame(rows), MAPPING, matcher)

    wrong = fixed = review = 0
    for (h, sk, z), o in zip(truth, out.itertuples()):
        if o.status in ("VALID", "FIXED"):
            fixed += 1
            if (o.std_house, street_key(o.std_street), o.std_zip) != (h, sk, z):
                wrong += 1
        elif o.status == "REVIEW":
            review += 1
    n = len(truth)
    print(f"\nauto-fixed {fixed}/{n} ({fixed / n:.0%}), review {review}, wrong fixes {wrong}")
    assert wrong / n <= 0.01
    assert fixed / n >= 0.80
