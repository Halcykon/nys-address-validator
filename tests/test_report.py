"""The Excel report: README, Dashboard (formulas on the Data sheet), Data."""
import io
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest
from openpyxl import load_workbook

from validator.choices import apply_choice
from validator.pipeline import guess_mapping, validate
from validator.report import arrange, build_report, summarize, with_review_problem
from validator.statewide_duckdb import StatewideMatcher

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "test_report.duckdb"


@pytest.fixture(scope="module")
def res():
    subprocess.run([sys.executable, str(ROOT / "sample" / "make_sample.py")],
                   check=True, capture_output=True)
    subprocess.run([sys.executable, str(ROOT / "scripts" / "build_reference.py"),
                    str(ROOT / "sample" / "sample_reference.csv"), "--out", str(DB)],
                   check=True, capture_output=True)
    m = StatewideMatcher(DB)
    df = pd.read_csv(ROOT / "sample" / "sample_input.csv", dtype=str, keep_default_na=False)
    out = validate(df, guess_mapping(list(df.columns)), m)
    m.con.close()
    out.insert(0, "source_file", "sample_input.csv")
    out.insert(1, "choose", "")
    return out


def test_arrange_puts_the_main_columns_first(res):
    out = arrange(with_review_problem(res), first=["id"],
                  address_cols=["house_number", "street", "apt", "city", "zip"])
    cols = list(out.columns)
    assert cols[:6] == ["id", "Original address", "Corrected address", "Result", "Why", "Suggestions"]
    assert cols.index("zip") < cols.index("status") < cols.index("review_problem")
    assert len(cols) == len(res.columns) + 3  # nothing removed; Result, Suggestions, review_problem added
    assert set(out["Result"]) <= {"OK", "FIXED", "CHECK", "NOT FOUND"}
    rv = out[out.status == "REVIEW"]
    assert (rv["Suggestions"].str.len() > 0).all()
    assert (out.loc[out.status != "REVIEW", "Suggestions"] == "").all()


def test_arrange_renames_input_columns_with_the_same_name():
    df = pd.DataFrame({"Why": ["x"], "status": ["VALID"], "reason": ["exact match"],
                       "input_address": ["1 A St"], "std_address": ["1 A ST"]})
    out = arrange(df)
    assert "input_Why" in out and list(out["Why"]) == ["exact match"]


def test_report_has_3_sheets_and_formulas_that_count_the_data(res):
    r = res.copy()
    apply_choice(r, r.index[r.status == "REVIEW"][:1], "Match 1")
    r.loc[r.index[0], "reason"] = "=1+1"  # input text must never become a formula
    wb = load_workbook(io.BytesIO(build_report(r, first=["id"])))
    assert wb.sheetnames == ["README", "Dashboard", "Data"]
    dash = wb["Dashboard"]
    formulas = [c.value for row in dash.iter_rows() for c in row
                if isinstance(c.value, str) and c.value.startswith("=")]
    assert sum("COUNTIFS('Data'!" in f for f in formulas) > 20
    assert any("COUNTA('Data'!" in f for f in formulas)
    data = wb["Data"]
    head = [c.value for c in data[1]]
    assert head[:6] == ["id", "Original address", "Corrected address", "Result", "Why", "Suggestions"]
    assert data.max_row == len(r) + 1
    why = head.index("Why") + 1
    assert data.cell(2, why).value == "=1+1" and data.cell(2, why).data_type == "s"
    readme = [c.value for row in wb["README"].iter_rows() for c in row if c.value]
    assert any(str(v).startswith('=HYPERLINK("validated_addresses.csv"') for v in readme)
    assert summarize(r)["counts"]["FIXED"] == int((r.status == "FIXED").sum())


def test_status_column_letter_matches_the_formulas(res):
    wb = load_workbook(io.BytesIO(build_report(res)))
    head = [c.value for c in wb["Data"][1]]
    from openpyxl.utils import get_column_letter
    letter = get_column_letter(head.index("status") + 1)
    tile = wb["Dashboard"]["B6"].value  # "Rows in your file"
    assert f"'Data'!${letter}:${letter}" in tile
