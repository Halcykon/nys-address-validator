"""The user's column order and header names (December 2026)."""
import io

import openpyxl
import pandas as pd

from validator import output as O
from validator.report import build_report, output_table


def _res():
    return pd.DataFrame({
        "Letter ID": ["A1", "A2"], "Person Name": ["Ann", "Bob"], "Mail Class": ["1", "2"],
        "status": ["VALID", "REVIEW"], "reason": ["exact match", "several close matches: house 1 -> 3"],
        "input_address": ["7 LARK ST, ALBANY NY 12207", "1 STATE ST, ALBANY NY 12207"],
        "std_house": ["7", "3"], "std_street": ["LARK STREET", "STATE STREET"], "std_unit": ["", ""],
        "std_city": ["ALBANY", "ALBANY"], "std_zip": ["12207", "12207"],
        "option_1": ["", "3 STATE STREET, ALBANY NY 12207"], "option_2": ["", ""], "option_3": ["", ""],
        "choose": ["", ""], "source_file": ["f.csv", "f.csv"]})


OPTS = dict(id_col="Letter ID", name_col="Person Name", first=["Letter ID", "Person Name"], near=[])


def _layout(cols):
    return O.merge_layout(cols, O.column_groups(cols, OPTS["first"], []), None)


def _source_layout(cols):
    groups = O.column_groups(cols, [], [], source=["Letter ID", "Person Name", "Mail Class"])
    return O.merge_layout(cols, groups, None)


def test_default_layout_keeps_the_standard_order_and_shows_source_columns():
    cols = list(output_table(_res(), **OPTS).columns)
    lay = _source_layout(cols)
    assert [d["col"] for d in lay] == cols
    assert cols[:4] == ["Letter ID", "Person Name", "Mail Class", O.DECISION]
    assert next(d for d in lay if d["col"] == "Mail Class")["show"]
    assert not next(d for d in lay if d["col"] == "val_status_code")["show"]


def test_order_and_names_in_the_csv_table():
    cols = list(output_table(_res(), **OPTS).columns)
    lay = _layout(cols)
    lay.insert(0, lay.pop(next(i for i, d in enumerate(lay) if d["col"] == O.DECISION)))
    lay[1]["header"] = "letter_id"
    out = output_table(_res(), **OPTS, layout=lay)
    assert list(out.columns)[:2] == ["val_mailing_decision", "letter_id"]
    assert len(out.columns) == len(cols)  # nothing removed


def test_empty_or_repeated_name_keeps_the_standard_name():
    lay = [{"col": "a", "header": "x"}, {"col": "b", "header": "X"}, {"col": "c", "header": " "}]
    assert O.layout_headers(lay) == {"a": "x", "b": "b", "c": "c"}


def test_saved_layout_with_new_and_lost_columns():
    saved = [{"col": "gone", "header": "g"}, {"col": "b", "header": "B2", "show": False}]
    lay = O.merge_layout(["a", "b", "c"], {}, saved)
    assert [d["col"] for d in lay] == ["b", "a", "c"] or [d["col"] for d in lay][0] == "b"
    assert lay[0] == {"col": "b", "header": "B2", "show": False}
    assert {d["col"] for d in lay} == {"a", "b", "c"}


def test_excel_uses_the_names_and_order_and_the_formulas_still_count():
    cols = list(output_table(_res(), **OPTS).columns)
    lay = _layout(cols)
    lay.insert(1, lay.pop(next(i for i, d in enumerate(lay) if d["col"] == O.DECISION)))
    dec = next(d for d in lay if d["col"] == O.DECISION)
    dec["header"] = "Mail it?"
    wb = openpyxl.load_workbook(io.BytesIO(build_report(_res(), **OPTS, layout=lay)))
    head = [c.value for c in wb["Data"][1]]
    assert head[:3] == ["Letter ID", "Mail it?", "Person Name"]
    # The Dashboard formulas point at the decision column by its letter (B now).
    f = " ".join(str(c.value) for row in wb["Dashboard"].iter_rows() for c in row if c.value)
    assert "Data!B:B" in f or "'Data'!B:B" in f or "!$B:$B" in f


def test_column_editor_edits_names_checkboxes_and_moves():
    lay = [{"col": c, "header": c, "show": True} for c in "abcd"]
    out, moved = O.apply_layout_edits(lay, {"1": {"Show in the table": False},
                                            "2": {"Name in the output file": " C2 "}})
    assert not moved and [d["show"] for d in out] == [True, False, True, True]
    assert out[2]["header"] == "C2" and lay[1]["show"]  # the old layout is not changed
    out, moved = O.apply_layout_edits(lay, {"3": {"Position": 1}, "0": {"Show in the table": False}})
    assert moved and [d["col"] for d in out] == ["d", "a", "b", "c"] and not out[1]["show"]
    out, moved = O.apply_layout_edits(lay, {"2": {"Position": 3}, "9": {"Position": 1}})
    assert not moved and [d["col"] for d in out] == list("abcd")  # same place; a lost row


def test_old_saved_layout_gets_the_source_columns_first_and_keeps_names():
    cols = list(output_table(_res(), **OPTS).columns)
    groups = O.column_groups(cols, [], [], source=["Letter ID", "Person Name", "Mail Class"])
    old = [{"col": O.DECISION, "header": "Mail it?", "show": True},
           {"col": "Letter ID", "header": "letter_id", "show": True},
           {"col": O.ORIGINAL, "header": O.ORIGINAL, "show": False},
           {"col": "src_Mail Class", "header": "src_Mail Class", "show": False},
           {"col": "src_Person Name", "header": "Name", "show": False}]
    lay = O.upgrade_layout(cols, groups, old)
    assert [d["col"] for d in lay] == cols
    by = {d["col"]: d for d in lay}
    assert by["Letter ID"]["header"] == "letter_id" and by[O.DECISION]["header"] == "Mail it?"
    assert by["Mail Class"] == {"col": "Mail Class", "header": "Mail Class", "show": True}
    assert by["Person Name"]["header"] == "Name" and by["Person Name"]["show"]
    assert not by[O.ORIGINAL]["show"]


def test_a_source_column_with_a_validator_name_gets_the_prefix():
    assert O.source_names(["id", "val_city", "status", "Val_Zip"]) == {
        "id": "id", "val_city": "src_val_city", "Val_Zip": "src_Val_Zip"}
