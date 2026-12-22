"""Input columns whose names the validator or the app also uses."""
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

from validator.pipeline import guess_mapping, rename_reserved, validate
from validator.statewide_duckdb import StatewideMatcher

ROOT = Path(__file__).resolve().parents[2] / "program"
DB = ROOT.parent / "data" / "test_pipeline.duckdb"


@pytest.fixture(scope="module")
def matcher():
    subprocess.run([sys.executable, str(ROOT / "sample" / "make_sample.py")],
                   check=True, capture_output=True)
    subprocess.run([sys.executable, str(ROOT / "scripts" / "build_reference.py"),
                    str(ROOT / "sample" / "sample_reference.csv"), "--out", str(DB)],
                   check=True, capture_output=True)
    m = StatewideMatcher(DB)
    yield m
    m.con.close()


def test_rename_reserved_keeps_validator_names():
    df = pd.DataFrame(columns=["id", "status", "Choose", "source_file", "input_status", "zip"])
    out = rename_reserved(df, ["status", "reason"])
    assert list(out.columns) == ["id", "input_status_2", "input_Choose",
                                 "input_source_file", "input_status", "zip"]


def test_reserved_input_columns_do_not_break_the_app(matcher):
    ref = pd.read_csv(ROOT / "sample" / "sample_reference.csv", dtype=str)
    h = ref[(ref.StreetName == "LARK") & (ref.ZipCode == "12207")].AddressNumber.iloc[0]
    df = pd.DataFrame([{
        "house_number": h, "street": "Lark St", "city": "Albany", "zip": "12207",
        "status": "active", "choose": "x", "source_file": "crm.xlsx", "reason": "move-in",
    }])
    out = validate(df, guess_mapping(list(df.columns)), matcher)

    # The validator's own columns have their normal names and values.
    assert out["status"].iloc[0] == "VALID"
    assert out["reason"].iloc[0] == "exact match"
    # The input values are kept, under new names.
    assert out["input_status"].iloc[0] == "active"
    assert out["input_choose"].iloc[0] == "x"
    assert out["input_source_file"].iloc[0] == "crm.xlsx"
    assert out["input_reason"].iloc[0] == "move-in"
    assert out.columns.is_unique

    # The same two inserts that app.py does. These raised ValueError before.
    out.insert(0, "source_file", "upload.csv")
    out.insert(1, "choose", "")
    assert out.columns.is_unique
