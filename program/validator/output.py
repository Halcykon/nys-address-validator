"""The output table (CSV and the Excel Data sheet): columns, names, order.

Rules (agreed with the owner, December 2026):
- One header row. Stable snake_case names. The validator's columns start
  with "val_".
- The columns of the input file come first, in their order, with their own
  names (so that joins on the ID keep working). Only a name that is the same
  as a validator column gets the prefix "src_". (Owner, 2026-12-22.)
- One output row for each input row, in the same order. Nothing is removed.
- Addresses in USPS Publication 28 style: capital letters, standard short
  forms (ST, AVE, N), ordinals (42ND), unit on line 2 (APT 3).
- A corrected address is given only when the tool (or the user) is sure:
  "1 OK TO MAIL". All other rows have empty address parts.
"""
from __future__ import annotations

import re

import pandas as pd

from .choices import LINE_RE, line_without_unit, problem_group
from .normalize import DIRECTIONS, SUFFIXES, unit_label
from .usps import usps_city

# ---------------------------------------------------------------- decisions
OK, CHECK, NO = "1 OK TO MAIL", "2 CHECK BEFORE MAILING", "3 DO NOT MAIL"
# status code -> (what happened, in words; mailing decision)
WHAT = {
    "VALID": ("Matched, format only", OK),
    "FIXED": ("Corrected by the tool", OK),
    "FIXED_BY_USER": ("Corrected by your choice", OK),
    "KEPT": ("Kept as entered by you", OK),
    "REVIEW": ("Needs your choice (pick in column val_pick_a_match)", CHECK),
    "HOUSE_NOT_FOUND": ("Street found, house number not found", CHECK),
    "PO_BOX": ("PO Box (not checked)", CHECK),
    "OUT_OF_STATE": ("Out of state (still deliverable, mail as written)", OK),
    "NO_SUCH_STREET": ("Street not found in this city or ZIP", NO),
    "INCOMPLETE": ("Address incomplete", NO),
    "NOT_FOUND": ("Address not found", NO),
    "EMPTY": ("No address in this row", NO),
    "REJECTED": ("Rejected by you", NO),
}
DECISIONS = [OK, CHECK, NO]

# ---------------------------------------------------------------- column names
ID_HINT = re.compile(r"letter.?id|^id$|_id$|^id_|record.?id|member.?id|\bid\b", re.I)
NAME_HINT = re.compile(r"person|full.?name|^name$|recipient|member.?name|^name", re.I)

DECISION = "val_mailing_decision"
ORIGINAL = "original_address"
CORRECTED = "val_corrected_address"
WHAT_COL = "val_what_happened"
DETAILS = "val_details"
# Text of the address cell that is not in the corrected address or the matches
# (Frank, 2026-12-22: never dropped without a note). Sort or clean it in Excel.
LEFTOVER = "val_text_not_used"
PICK = "val_pick_a_match"
MATCHES = ["val_match_1", "val_match_2", "val_match_3"]
PARTS = ["val_street_line", "val_apt_unit", "val_city", "val_state", "val_zip"]
HOUSEHOLD = ["val_same_address_group", "val_rows_at_same_address", "val_same_person_twice"]
ID_REPEAT = "val_id_repeat_count"
TECH = {  # internal name -> output name, in output order
    "status": "val_status_code",
    "confidence": "val_match_score",
    "review_problem": "val_problem_type",
    "choose": "val_your_choice_in_app",
    "county": "val_county",
    "latitude": "val_latitude",
    "longitude": "val_longitude",
    "bbl": "val_nyc_tax_lot_bbl",
    "bin": "val_nyc_building_bin",
    "source": "val_reference_list",
    "source_file": "val_input_file",
}
RUN_DATE = "val_run_date"
# Internal name -> output name, for every column that a formula reads.
OUT_NAME = TECH | {"reason": DETAILS, "input_address": ORIGINAL}
# The app's own columns (they are not columns of the input file).
INTERNAL = {"status", "confidence", "input_address", "std_house", "std_street", "std_unit",
            "std_city", "std_state", "std_zip", "std_address", "county", "latitude",
            "longitude", "bbl", "bin", "source", "reason", "option_1", "option_2", "option_3",
            "choose", "source_file", "review_problem", "unused_text"}

# Column groups: (name, header color, columns). The README shows the same legend.
FRONT, PICKG, PARTSG, HOUSEG, YOURS, TECHG, SRC = (
    "Mailing decision and address", "Pick a match", "Corrected address parts",
    "Same address", "Your columns", "Technical", "Source file")
GROUP_COLOR = {SRC: "BFBFBF", FRONT: "1F4E79", PICKG: "C55A11", PARTSG: "117A65",
               HOUSEG: "6C3483", YOURS: "44546A", TECHG: "7F7F7F"}
GROUP_HELP = {
    FRONT: "The mailing decision, your ID columns, the original and corrected address, and any "
           "text from the address that the tool did not use.",
    PICKG: "For rows that need a choice: a dropdown (Excel) with the 3 possible addresses.",
    PARTSG: "The corrected address in separate parts (USPS style). Only for OK TO MAIL rows.",
    HOUSEG: "Rows that go to the same address, and possible duplicates.",
    YOURS: "Your columns that you selected to keep after the validator's columns.",  # not used now
    TECHG: "Codes and details for filters, checks, and maps, and the 3 possible addresses "
           "(val_match_1 to val_match_3) that the dropdown shows.",
    SRC: "All the columns of your input file, first, in their order, with no change.",
}


# ---------------------------------------------------------------- USPS style
# One-line meanings for the README (for people who are not technical).
GROUP_SHORT = {
    FRONT: "The decision, the address, and what changed.",
    PICKG: "Pick the right address from the list.",
    PARTSG: "The corrected address in parts.",
    HOUSEG: "Rows that go to the same address.",
    YOURS: "Your columns.",
    TECHG: "Details. Click - above the column to hide.",
    SRC: "The columns from your file.",
}


def usps_street(street: str) -> str:
    """'WEST 42ND STREET' -> 'W 42ND ST', 'PARK AVENUE SOUTH' -> 'PARK AVE S'.

    A direction that is the street name stays a word ('EAST STREET' -> 'EAST ST').
    """
    t = " ".join(str(street or "").upper().split()).split()
    if len(t) < 2:
        return " ".join(t)
    last = len(t) - 1
    if len(t) >= 3 and t[last] in DIRECTIONS and t[last - 1] in SUFFIXES:  # postdirectional
        t[last] = DIRECTIONS[t[last]]
        last -= 1
    if t[0] in DIRECTIONS and (last >= 2 or t[last] not in SUFFIXES):     # predirectional
        t[0] = DIRECTIONS[t[0]]
    if last > 0 and t[last] in SUFFIXES:
        t[last] = SUFFIXES[t[last]]
    return " ".join(t)


def usps_line(house: str, street: str, unit: str, city: str, zip_: str) -> str:
    line1 = " ".join(x for x in (str(house or "").strip(), usps_street(street)) if x)
    if unit:
        line1 = f"{line1} {unit_label(unit)}"
    return f"{line1}, {usps_city(city, zip_)} NY {zip_}".strip()


def usps_option(line: str, unit: str = "") -> str:
    """A match line '334 STATE STREET # 5H, ALBANY NY 12207' in USPS style, with the apartment."""
    m = re.match(LINE_RE, line_without_unit(line, unit))
    if not m:
        return str(line or "")
    return usps_line(m.group(1), m.group(2), unit, m.group(3).strip(), m.group(4))


# ---------------------------------------------------------------- the table
def guess_column(cols: list[str], hint: re.Pattern) -> str | None:
    return next((c for c in cols if hint.search(str(c))), None)


def _norm(s: pd.Series) -> pd.Series:
    return s.fillna("").astype(str).str.upper().str.replace(r"[^A-Z0-9 ]", " ", regex=True) \
        .str.split().str.join(" ")


def build_output(res: pd.DataFrame, *, id_col: str | None = None, name_col: str | None = None,
                 first: list[str] | None = None, near: list[str] | None = None,
                 run_date: str = "") -> pd.DataFrame:
    """The output table from the app's result table (internal names).

    The columns of the input file come first, in their order (source_names).
    first, near: older options; the input columns are always first now.
    """
    n = len(res)
    idx = res.index
    get = lambda c: (res[c].fillna("").astype(str) if c in res  # noqa: E731
                     else pd.Series([""] * n, index=idx))
    status = get("status")
    reason = get("reason")
    by_user = status.eq("FIXED") & reason.str.startswith("chosen by user")
    code = status.where(~by_user, "FIXED_BY_USER")
    what = code.map(lambda s: WHAT.get(s, (s.replace("_", " ").capitalize(), NO)))
    decision = what.str[1]
    ok = decision.eq(OK)
    # Kept and out-of-state rows: mail as written (no match in the NY data).
    kept = status.isin(["KEPT", "OUT_OF_STATE"])
    has_match = ok & ~kept

    out = pd.DataFrame(index=idx)
    for c, name in source_names(res.columns).items():
        out[name] = res[c]
    out[DECISION] = decision
    original = get("input_address")
    corrected = pd.Series(
        [usps_line(h, s, u, c, z) if m else ""
         for h, s, u, c, z, m in zip(get("std_house"), get("std_street"), get("std_unit"),
                                     get("std_city"), get("std_zip"), has_match)], index=idx)
    out[ORIGINAL] = original
    out[CORRECTED] = corrected.where(~kept, original.str.upper())
    out[WHAT_COL] = what.str[0]
    out[DETAILS] = reason
    out[LEFTOVER] = get("unused_text")
    out[PICK] = ""
    review = status.eq("REVIEW")
    out["val_street_line"] = pd.Series(
        [" ".join(x for x in (h.strip(), usps_street(s)) if x) for h, s in
         zip(get("std_house"), get("std_street"))], index=idx).where(has_match, "")
    out["val_apt_unit"] = get("std_unit").map(lambda u: unit_label(u) if u else "").where(has_match, "")
    out["val_city"] = pd.Series([usps_city(c, z) for c, z in zip(get("std_city"), get("std_zip"))],
                                index=idx).where(has_match, "")
    out["val_state"] = pd.Series("NY", index=idx).where(has_match, "")
    out["val_zip"] = get("std_zip").where(has_match, "")

    # Same address: rows with the same corrected address (with the unit).
    key = out[CORRECTED].where(ok, "")
    grp = key[key != ""]
    codes = pd.Series(pd.factorize(grp)[0], index=grp.index)
    out[HOUSEHOLD[0]] = ("H" + (codes + 1).astype(str).str.zfill(6)).reindex(idx).fillna("")
    sizes = grp.map(grp.value_counts())
    out[HOUSEHOLD[1]] = sizes.reindex(idx).astype("Int64")
    if name_col and name_col in res:
        nm = _norm(res[name_col])
        pair = (key + "|" + nm)[(key != "") & (nm != "")]
        twice = pair.map(pair.value_counts()) > 1
        out[HOUSEHOLD[2]] = twice.map({True: "YES", False: "NO"}).reindex(idx).fillna("")
    else:
        out[HOUSEHOLD[2]] = ""

    out[TECH["status"]] = status
    # The 3 matches are technical columns: the dropdown in val_pick_a_match shows them.
    for k, col in enumerate(MATCHES, 1):
        unit = get("std_unit").fillna("").astype(str)
        out[col] = pd.Series([usps_option(ln, u) for ln, u in zip(get(f"option_{k}").fillna("").astype(str), unit)],
                             index=idx).where(review, "")
    for c in ["confidence", "review_problem", "choose", "county", "latitude", "longitude",
              "bbl", "bin", "source", "source_file"]:
        if c == "review_problem":
            kind = pd.Series("", index=idx)
            if review.any():
                kind[review] = problem_group(reason[review])
            out[TECH[c]] = kind
        elif c in res:
            out[TECH[c]] = res[c]
    if id_col and id_col in res:
        ids = res[id_col].fillna("").astype(str).str.strip()
        rep = ids.map(ids.value_counts()).where(ids != "", 0)
        out[ID_REPEAT] = rep.astype(int)
    out[RUN_DATE] = run_date
    return out


OURS = {DECISION, ORIGINAL, CORRECTED, WHAT_COL, DETAILS, LEFTOVER, PICK, ID_REPEAT, RUN_DATE,
        *MATCHES, *PARTS, *HOUSEHOLD, *TECH.values()}


def source_names(columns) -> dict:
    """Input column -> its name in the output, in the order of the input file.
    The name stays the same; only a name that a validator column uses gets "src_"."""
    out = {}
    taken = {c.lower() for c in OURS}
    for c in columns:
        if c in INTERNAL:
            continue
        name, k = str(c), 2
        if name.lower() in taken:
            name = f"src_{c}"
            while name.lower() in taken:
                name, k = f"src_{c}_{k}", k + 1
        taken.add(name.lower())
        out[c] = name
    return out


def column_groups(cols: list[str], first: list[str], near: list[str],
                  source=None) -> dict[str, str]:
    """Column name -> group name (for the header colors and the README).
    source: the output names of the input columns (else: the columns before
    the mailing decision)."""
    if source is None:
        source = cols[:cols.index(DECISION)] if DECISION in cols else []
    source = set(source)
    g = {}
    for c in cols:
        if c in source:
            g[c] = SRC
        elif c in (DECISION, ORIGINAL, CORRECTED, WHAT_COL, DETAILS, LEFTOVER):
            g[c] = FRONT
        elif c == PICK:
            g[c] = PICKG
        elif c in PARTS:
            g[c] = PARTSG
        elif c in HOUSEHOLD:
            g[c] = HOUSEG
        else:
            g[c] = TECHG
    return g


# ---------------------------------------------------------------- column layout
# The user's column order, header names, and which columns the app's table shows.
# A layout is a list of {"col": output name, "header": name to write, "show": bool}
# in the order of the file. The CSV, the Excel Data sheet, and the app's table use it.
def default_layout(cols: list[str], groups: dict[str, str]) -> list[dict]:
    return [{"col": c, "header": c, "show": groups.get(c) != TECHG} for c in cols]


# 2: the columns of the input file first (2026-12-22). A saved layout of an older
# version gets the new standard order, with the names and checkboxes it had.
LAYOUT_VERSION = 2


def upgrade_layout(cols: list[str], groups: dict[str, str], saved) -> list[dict]:
    """An older saved layout in the new standard order. The names that the user typed
    and the show/hide choices are kept. An input column that was at the end
    ("src_X") is now "X", at the front, and shown."""
    have = set(cols)
    old = {}
    for d in saved or []:
        if not isinstance(d, dict) or not d.get("col"):
            continue
        col, moved = str(d["col"]), False
        if col not in have and col.startswith("src_") and col[4:] in have:
            col, moved = col[4:], True
        header = str(d.get("header") or "").strip()
        if header in ("", str(d["col"])):
            header = col
        old.setdefault(col, {"col": col, "header": header,
                             "show": True if moved else bool(d.get("show", True))})
    return [old.get(d["col"], d) for d in default_layout(cols, groups)]


def merge_layout(cols: list[str], groups: dict[str, str], saved) -> list[dict]:
    """The saved layout for these columns. Saved columns that the output no longer has
    are dropped; new output columns go after the column that is before them in the
    standard order (at the end if that is not possible)."""
    have = set(cols)
    out: list[dict] = []
    seen: set[str] = set()
    for d in saved or []:
        if not isinstance(d, dict) or d.get("col") not in have or d["col"] in seen:
            continue
        seen.add(d["col"])
        out.append({"col": d["col"], "header": str(d.get("header") or "").strip() or d["col"],
                    "show": bool(d.get("show", True))})
    for i, d in enumerate(default_layout(cols, groups)):
        if d["col"] in seen:
            continue
        prev = next((k for k, x in enumerate(out) if i and x["col"] == cols[i - 1]), None)
        out.insert(len(out) if prev is None else prev + 1, d)
        seen.add(d["col"])
    return out


def apply_layout_edits(layout: list[dict], edited_rows) -> tuple[list[dict], bool]:
    """The layout with the edits of the column editor (st.data_editor "edited_rows":
    row position -> {column label: new value}). Returns (new layout, moved), where
    moved is True if a position number changed (then the editor must show the new order)."""
    lay = [dict(d) for d in layout]
    moves = []
    for pos, ch in sorted((edited_rows or {}).items(), key=lambda x: int(x[0])):
        if not 0 <= int(pos) < len(lay) or not isinstance(ch, dict):
            continue
        d = lay[int(pos)]
        if "Name in the output file" in ch:
            d["header"] = str(ch["Name in the output file"] or "").strip() or d["col"]
        if "Show in the table" in ch:
            d["show"] = bool(ch["Show in the table"])
        if ch.get("Position") is not None and int(ch["Position"]) != int(pos) + 1:
            moves.append((d["col"], int(ch["Position"])))
    for col, to in moves:
        i = next(k for k, x in enumerate(lay) if x["col"] == col)
        d = lay.pop(i)
        lay.insert(max(0, min(to - 1, len(lay))), d)
    return lay, bool(moves)


def layout_headers(layout: list[dict], reserved=()) -> dict[str, str]:
    """Output name -> header. An empty or repeated header keeps the output name."""
    used = {str(r).lower() for r in reserved}
    out = {}
    for d in layout:
        h = " ".join(str(d.get("header") or "").split()) or d["col"]
        if h.lower() in used:
            h = d["col"]
        k = 2
        base = h
        while h.lower() in used:
            h, k = f"{base}_{k}", k + 1
        used.add(h.lower())
        out[d["col"]] = h
    return out


def layout_order(cols: list[str], layout: list[dict] | None) -> list[str]:
    """The columns in layout order. Columns not in the layout keep their place at the end."""
    if not layout:
        return list(cols)
    order = [d["col"] for d in layout if d.get("col") in set(cols)]
    return order + [c for c in cols if c not in set(order)]


def apply_layout(df: pd.DataFrame, layout: list[dict] | None) -> pd.DataFrame:
    """The output table in the user's column order, with the user's header names.
    No column is removed: the "show" flag is for the app's table only."""
    if not layout:
        return df
    order = layout_order([str(c) for c in df.columns], layout)
    names = layout_headers([d for d in layout if d.get("col") in set(order)])
    return df[order].rename(columns=names)
