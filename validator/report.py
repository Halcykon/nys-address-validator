"""The Excel results report: README, Dashboard, and Data sheets.

Sheet 1 "README" tells how to read the file and how to get the data as CSV.
Sheet 2 "Dashboard" shows what the run did to the original file: counts,
before/after, what the tool fixed, and what is still open, with charts.
Sheet 3 "Data" has all the rows (more sheets "Data 2", ... only if a file
has more rows than one Excel sheet can hold).

The workbook is written in openpyxl's write-only mode, so that 100,000+
rows use little memory and time. The counts are values, not formulas, so
the file shows them in any viewer, also before Excel calculates.
"""
from __future__ import annotations

import io
import math
from datetime import datetime

import pandas as pd
from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.chart import BarChart, Reference
from openpyxl.chart.label import DataLabelList
from openpyxl.chart.marker import DataPoint
from openpyxl.chart.shapes import GraphicalProperties
from openpyxl.drawing.line import LineProperties
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.properties import PageSetupProperties
from openpyxl.workbook.properties import CalcProperties

from .choices import GROUPS, problem_group

EXCEL_MAX_ROWS = 1_048_576  # one header row + this - 1 data rows per sheet

# Colors (reference palette: blue for data, gray for "before", status colors
# only for the status words, always with the word itself).
BLUE = "257DE0"
GRAY = "9C9C9C"
INK = "191919"
INK_2 = "666666"
RULE = "D9D9D9"
TILE = "F3F6FA"
STATUS_FILL = {
    "VALID": "DFF3E2", "FIXED": "DCEBFB", "REVIEW": "FEF0CC", "KEPT": "EFEFEF",
    "REJECTED": "F9DCDC", "HOUSE_NOT_FOUND": "FCE5D8", "NO_SUCH_STREET": "F9DCDC",
    "INCOMPLETE": "FCE5D8", "NOT_FOUND": "F9DCDC", "EMPTY": "EFEFEF",
}

# What each status means (the same words as the app's cards).
STATUS_HELP = [
    ("VALID", "The address is in the reference data as it is. No change."),
    ("FIXED", "The address is corrected. The reason column tells what changed. "
              "\"chosen by user\" = you picked the match."),
    ("REVIEW", "There are possible matches, but a person must choose. "
               "The matches are in option_1 to option_3."),
    ("KEPT", "You kept the address as it was entered."),
    ("REJECTED", "You rejected all the matches."),
    ("HOUSE_NOT_FOUND", "The street exists, but this house number is not in the data. "
                        "It can be real (for example, a new building)."),
    ("NO_SUCH_STREET", "There is no street with this name (or a similar name) in this "
                       "ZIP code or city. Most likely a bad address."),
    ("INCOMPLETE", "The row has no house number, no street, or no ZIP code and no city."),
    ("NOT_FOUND", "No match for another reason."),
    ("EMPTY", "The row has no address."),
]

# The columns that the tool adds. The other columns are from your file.
COLUMN_HELP = [
    ("Original address", "The address as it is in your file: street, apt, city, state, and ZIP."),
    ("Corrected address", "The correct address on one line. Empty if there is no match."),
    ("Result", "OK = correct (or you kept it). FIXED = corrected. CHECK = a person must "
               "choose. NOT FOUND = the tool cannot find or fix it."),
    ("Why", "What changed, or why the row is not OK."),
    ("Suggestions", "For CHECK rows: the possible matches, best first, with \" | \" between them."),
    ("(your columns)", "All the columns of your file, with no change."),
    ("status", "The detailed result. See \"What the status words mean\"."),
    ("confidence", "How sure the tool is about the match, from 0 to 1. 1 = exact."),
    ("std_house ... std_zip", "The parts of the corrected address."),
    ("county", "The county of the matched address."),
    ("latitude, longitude", "The location of the matched address (empty for NYC PAD matches)."),
    ("bbl, bin", "NYC tax lot (BBL) and building number (BIN), from NYC PAD."),
    ("source", "The reference data that gave the match (NYS address points or NYC PAD)."),
    ("option_1 ... option_3", "The same matches as Suggestions, one in each column."),
    ("choose", "Your choice for a CHECK row: Match 1-3, Keep as entered, or Reject."),
    ("source_file", "The name of the input file."),
    ("review_problem", "For CHECK rows: the kind of problem. The Dashboard counts it."),
]

# Groups of statuses for the dashboard.
NOT_FOUND_SET = ("HOUSE_NOT_FOUND", "NO_SUCH_STREET", "INCOMPLETE", "NOT_FOUND")
STATUS_ORDER = ["VALID", "FIXED", "REVIEW", "KEPT", "REJECTED", "HOUSE_NOT_FOUND",
                "NO_SUCH_STREET", "INCOMPLETE", "NOT_FOUND", "EMPTY"]

# Kinds of change in the reason text of a FIXED row, as Excel COUNTIFS
# wildcards (all must match). A row can have more than one.
FIX_KINDS_XL = [
    ("Street name spelling corrected", ["*street '*", "<>*alias*"]),
    ("Street alias changed to the official name", ["*alias*"]),
    ("ZIP code corrected", ["*ZIP ????? -> *"]),
    ("ZIP code added", ["*ZIP added*"]),
    ("City or town corrected", ["*city '*"]),
    ("House number changed", ["*house * -> *"]),
    ("Picked by you in review", ["chosen by user*"]),
]

# A column on the Data sheet: the kind of problem of each REVIEW row.
REVIEW_COL = "review_problem"

# The output (CSV and Data sheet) uses easy names for the main columns.
RENAME = {"input_address": "Original address", "std_address": "Corrected address",
          "reason": "Why"}
RESULT_COL, SUGGEST_COL = "Result", "Suggestions"
# The detailed status -> one of 4 easy results.
RESULT = {"VALID": "OK", "KEPT": "OK", "FIXED": "FIXED", "REVIEW": "CHECK"}
NOT_OK = "NOT FOUND"
# The tool's technical columns, at the end, in this order.
TECH = ["status", "confidence", "std_house", "std_street", "std_unit", "std_city", "std_state",
        "std_zip", "county", "latitude", "longitude", "bbl", "bin", "source",
        "option_1", "option_2", "option_3", "choose", "source_file"]


def arrange(res: pd.DataFrame, first: list[str] | None = None,
            address_cols: list[str] | None = None) -> pd.DataFrame:
    # Call with_review_problem(res) first to get the review_problem column too.
    """The output table in the order that is easy to read.

    1. first: your columns to show first (for example an ID and a name).
    2. Original address, Corrected address, Result, Why, Suggestions.
    3. Your other columns (the address columns of your file at the end of them).
    4. The tool's technical columns.
    No column is removed. The app's own table keeps the short names.
    """
    out = res.copy()
    clash = {c: f"input_{c}" for c in out.columns
             if str(c).lower() in {x.lower() for x in (*RENAME.values(), RESULT_COL, SUGGEST_COL)}}
    out = out.rename(columns=clash)
    first = [clash.get(c, c) for c in (first or [])]
    address_cols = [clash.get(c, c) for c in (address_cols or [])]
    status = out["status"].fillna("") if "status" in out else pd.Series("", index=out.index)
    out[RESULT_COL] = status.map(RESULT).fillna(NOT_OK)
    opts = [c for c in ("option_1", "option_2", "option_3") if c in out]
    if opts:
        joined = out[opts].fillna("").astype(str).agg(lambda r: " | ".join(x for x in r if x), axis=1)
        out[SUGGEST_COL] = joined.where(status.eq("REVIEW"), "")
    else:
        out[SUGGEST_COL] = ""
    out = out.rename(columns=RENAME)
    main = [RENAME["input_address"], RENAME["std_address"], RESULT_COL, RENAME["reason"], SUGGEST_COL]
    tool = set(main) | set(TECH) | {REVIEW_COL}
    first = [c for c in first if c in out and c not in tool]
    addr = [c for c in address_cols if c in out and c not in tool and c not in first]
    rest = [c for c in out.columns if c not in tool and c not in first and c not in addr]
    tech = [c for c in TECH if c in out] + ([REVIEW_COL] if REVIEW_COL in out else [])
    main = [c for c in main if c in out]
    return out[first + main + rest + addr + tech]

# Statuses of rows that are not correct after the run, in words.
NOT_FIXED_WORDS = [
    ("REVIEW", "Waits for your choice (REVIEW)"),
    ("HOUSE_NOT_FOUND", "Street exists, house number not in the data"),
    ("NO_SUCH_STREET", "No such street in this ZIP code or city"),
    ("INCOMPLETE", "Address parts missing"),
    ("NOT_FOUND", "Not found for another reason"),
    ("REJECTED", "You rejected all the matches"),
    ("KEPT", "You kept it as entered (not checked)"),
    ("EMPTY", "Row has no address"),
]


# ---------------------------------------------------------------- numbers
def summarize(res: pd.DataFrame) -> dict:
    """Numbers that decide the layout (which rows the Dashboard lists).

    The Dashboard itself counts with formulas on the Data sheet.
    """
    status = res["status"].fillna("") if "status" in res else pd.Series("", index=res.index)
    counts = status.value_counts()
    others = [x for x in counts.index if x and x not in STATUS_ORDER]
    return {
        "total": len(res),
        "counts": {x: int(counts.get(x, 0)) for x in STATUS_ORDER + others},
        "file_names": (sorted(res["source_file"].astype(str).unique())
                       if "source_file" in res else []),
    }


def pct(part: int, total: int) -> float:
    return part / total if total else 0.0


# ---------------------------------------------------------------- cell helpers
def _c(ws, value=None, *, bold=False, size=11, color=INK, fill=None, num=None,
       wrap=False, align=None, italic=False, border=False, underline=None):
    c = WriteOnlyCell(ws, value=value)
    c.font = Font(name="Calibri", bold=bold, size=size, color=color, italic=italic,
                  underline=underline)
    if fill:
        c.fill = PatternFill("solid", fgColor=fill)
    if num:
        c.number_format = num
    c.alignment = Alignment(wrap_text=wrap, horizontal=align, vertical="top")
    if border:
        c.border = Border(bottom=Side(style="thin", color=RULE))
    return c


def _link(ws, target: str, text: str, *, button=False):
    """A HYPERLINK formula: it works in write-only mode and in all Excel versions."""
    safe = text.replace('"', '""')
    c = _c(ws, f'=HYPERLINK("{target}","{safe}")', bold=button,
           color="FFFFFF" if button else BLUE, fill=BLUE if button else None,
           underline=None if button else "single", align="center" if button else None)
    return c


# ---------------------------------------------------------------- sheets
def _fit_page(ws, landscape: bool) -> None:
    """Print on one page wide."""
    ws.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.page_setup.orientation = "landscape" if landscape else "portrait"


def _readme(ws, s: dict, csv_name: str, data_sheets: list[str], made: str) -> None:
    ws.sheet_view.showGridLines = False
    _fit_page(ws, False)
    ws.column_dimensions["A"].width = 2
    ws.column_dimensions["B"].width = 26
    ws.column_dimensions["C"].width = 100
    blank = lambda: ws.append([])  # noqa: E731
    ws.append([None, _c(ws, "NY Address Validator: results", bold=True, size=18)])
    ws.append([None, _c(ws, f"Made on {made}. {s['total']:,} rows.", color=INK_2)])
    blank()
    ws.append([None, _c(ws, "This file has 3 parts", bold=True, size=13)])
    ws.append([None, _c(ws, "1. README", bold=True), _c(ws, "This sheet. It tells how to read the data.")])
    ws.append([None, _link(ws, "#'Dashboard'!A1", "2. Dashboard"),
               _c(ws, "The summary: how many addresses were correct, how many the tool fixed, "
                      "and what is still open.", wrap=True)])
    ws.append([None, _link(ws, f"#'{data_sheets[0]}'!A1", "3. Data"),
               _c(ws, "All the rows: your columns and the columns that the tool added. "
                      "Use the filter arrows in the first row to show one status."
                      + (f" The rows continue on the sheets {', '.join(data_sheets[1:])}, "
                         "because one Excel sheet holds at most 1,048,575 rows."
                         if len(data_sheets) > 1 else ""), wrap=True)])
    blank()

    ws.append([None, _c(ws, "Get the data (sheet 3) as a CSV file", bold=True, size=13)])
    ws.row_dimensions[ws._max_row + 1].height = 24
    ws.append([None, _link(ws, csv_name, "Open the CSV file", button=True),
               _c(ws, f"Opens \"{csv_name}\". Click \"Download CSV\" in the validator to get it, "
                      "and keep it in the same folder as this Excel file. It has the same rows "
                      "and columns as sheet 3.", wrap=True)])
    ws.append([None, _c(ws, "Or, in Excel:", bold=True),
               _c(ws, "Click the Data sheet. Click File > Save As (or Save a Copy). "
                      "Select \"CSV UTF-8 (Comma delimited) (*.csv)\". Click Save. "
                      "Excel saves only the sheet that is open.", wrap=True)])
    ws.append([None, _c(ws, "Why no macro button?", bold=True, color=INK_2),
               _c(ws, "A button that makes a CSV needs a macro (.xlsm file). Excel blocks macros "
                      "in files from a browser or a network share, and many offices turn macros "
                      "off. This file has no macros, so it always opens without a warning.",
                  wrap=True, color=INK_2)])
    blank()

    ws.append([None, _c(ws, "How to read the Dashboard", bold=True, size=13)])
    for k, v in [
        ("Correct before", "Rows that were correct in your original file (status VALID)."),
        ("Correct after", "Rows that are correct now: VALID + FIXED. FIXED includes the "
                          "matches that you picked in review."),
        ("Improvement", "Correct after minus correct before, in percent of all rows. "
                        "This is how much of your file the tool fixed."),
        ("Need your choice", "REVIEW rows. Pick a match in the validator, then download again."),
        ("Not found", "HOUSE_NOT_FOUND + NO_SUCH_STREET + INCOMPLETE. The tool cannot fix these."),
        ("What the tool fixed", "The kinds of change in FIXED rows. One row can have more "
                                "than one change, so the sum can be more than the FIXED count."),
        ("The numbers", "They are from the moment you downloaded this file. If you change "
                        "the Data sheet, the Dashboard does not change."),
    ]:
        ws.append([None, _c(ws, k, bold=True), _c(ws, v, wrap=True)])
    blank()

    ws.append([None, _c(ws, "What the status words mean", bold=True, size=13)])
    for k, v in STATUS_HELP:
        ws.append([None, _c(ws, k, bold=True, fill=STATUS_FILL.get(k)), _c(ws, v, wrap=True)])
    blank()

    ws.append([None, _c(ws, "The columns on the Data sheet, in order", bold=True, size=13)])
    ws.append([None, _c(ws, "First the columns that you selected in the validator (for example an "
                            "ID and a name). If your file has a column with the same name as a "
                            "tool column (for example \"status\"), it is renamed to "
                            "\"input_status\".", color=INK_2)])
    for k, v in COLUMN_HELP:
        ws.append([None, _c(ws, k, bold=True), _c(ws, v, wrap=True)])


def _bar(title: str, cats: Reference, vals: Reference, *, horizontal: bool, height: float,
         width: float = 15.5, colors: list[str] | None = None, percent=False) -> BarChart:
    ch = BarChart()
    ch.type = "bar" if horizontal else "col"
    ch.title = title
    ch.style = 2
    ch.legend = None
    ch.height, ch.width = height, width
    ch.gapWidth = 60
    ch.add_data(vals, titles_from_data=False)
    ch.set_categories(cats)
    ser = ch.series[0]
    ser.graphicalProperties = GraphicalProperties(solidFill=BLUE, ln=LineProperties(noFill=True))
    for i, col in enumerate(colors or []):
        pt = DataPoint(idx=i)
        pt.graphicalProperties = GraphicalProperties(solidFill=col, ln=LineProperties(noFill=True))
        ser.dPt.append(pt)
    ser.dLbls = DataLabelList()
    ser.dLbls.showVal = True
    for k in ("showSerName", "showCatName", "showLegendKey", "showPercent"):
        setattr(ser.dLbls, k, False)
    if percent:
        ser.dLbls.numFmt = "0.0%"
    ch.y_axis.delete = True          # the data labels give the values
    ch.y_axis.majorGridlines = None
    ch.x_axis.delete = False
    ch.x_axis.majorTickMark = "none"
    if horizontal:
        ch.x_axis.scaling.orientation = "maxMin"  # first row at the top
    if percent:
        ch.y_axis.scaling.min = 0
        ch.y_axis.scaling.max = 1
    return ch


class Counter:
    """Excel formulas that count rows on the Data sheet(s).

    Each formula is a COUNTIFS over whole columns of every data sheet, so the
    Dashboard follows the Data sheet: if you change a status there, the counts
    and the charts change too.
    """

    def __init__(self, cols: list[str], sheets: list[str]):
        self.letter = {c: get_column_letter(i + 1) for i, c in enumerate(cols)}
        self.sheets = sheets

    def col(self, sheet: str, name: str) -> str:
        x = self.letter[RENAME.get(name, name)]
        return f"'{sheet}'!${x}:${x}"

    def count(self, *conds: tuple[str, str]) -> str:
        """COUNTIFS(...) + ... for (column, criterion) pairs, without the "="."""
        parts = []
        for sh in self.sheets:
            args = ",".join(f'{self.col(sh, c)},"{crit}"' for c, crit in conds)
            parts.append(f"COUNTIFS({args})")
        return "+".join(parts)

    def rows(self) -> str:
        """All data rows: every row has a status (the header row does not count)."""
        return "+".join(f"(COUNTA({self.col(sh, 'status')})-1)" for sh in self.sheets)


def _dashboard(ws, s: dict, title_note: str, k: Counter) -> None:
    ws.sheet_view.showGridLines = False
    _fit_page(ws, True)
    for col, v in {"A": 2, "B": 40, "C": 12, "D": 10, "E": 3}.items():
        ws.column_dimensions[col].width = v
    for col in range(6, 17):
        ws.column_dimensions[get_column_letter(col)].width = 11
    has_file = "source_file" in k.letter
    row = 0

    def put(cells, height=None):
        nonlocal row
        ws.append(cells)
        row += 1
        if height:
            ws.row_dimensions[row].height = height

    st = lambda v: k.count(("status", v))  # noqa: E731
    nf = "+".join(st(v) for v in NOT_FOUND_SET)

    put([None, _c(ws, "Dashboard: what the validator did to your file", bold=True, size=18)], 30)
    put([None, _c(ws, title_note, color=INK_2)])
    put([None, _c(ws, "All numbers on this sheet are formulas that count the rows on the Data "
                      "sheet. If you change the Data sheet, they change too.", color=INK_2, italic=True)])
    put([])

    # KPI tiles: label / number / percent. Each tile: (first column, width in columns).
    spots = [(2, 1), (3, 2), (6, 2), (9, 2), (12, 2), (15, 2)]
    num_row = row + 2
    ref = {name: f"${get_column_letter(c)}${num_row}" for name, (c, _) in
           zip(["total", "before", "fixed", "after", "review", "nf"], spots)}
    T = ref["total"]
    tiles = [
        ("Rows in your file", k.rows(), False),
        ("Correct before", st("VALID"), True),
        ("Fixed", st("FIXED"), True),
        ("Correct after", f"{ref['before']}+{ref['fixed']}", True),
        ("Need your choice", st("REVIEW"), True),
        ("Not found", nf, True),
    ]
    lines = [[None] * 16 for _ in range(3)]
    for (label, formula, share), (start, w), name in zip(tiles, spots, ref):
        for line in lines:
            for j in range(w):
                line[start - 1 + j] = _c(ws, None, fill=TILE)
        lines[0][start - 1] = _c(ws, label, color=INK_2, fill=TILE)
        lines[1][start - 1] = _c(ws, "=" + formula, bold=True, size=22, fill=TILE, num="#,##0",
                                 align="left", color=BLUE if name == "after" else INK)
        if share:
            lines[2][start - 1] = _c(ws, f"=IF({T}=0,0,{ref[name]}/{T})", color=INK_2, fill=TILE,
                                     num='0.0%" of rows"', align="left")
    put(lines[0], 18)
    put(lines[1], 32)
    put(lines[2], 18)
    for start, w in spots:
        if w > 1:
            a, b = get_column_letter(start), get_column_letter(start + w - 1)
            for r in (row - 2, row - 1, row):
                ws.merged_cells.add(f"{a}{r}:{b}{r}")
    put([])

    by_user = k.count(("status", "FIXED"), ("reason", "chosen by user*"))
    P = lambda x: f'TEXT(IF({T}=0,0,{x}/{T}),"0.0%")'  # noqa: E731
    N = lambda x: f'TEXT({x},"#,##0")'  # noqa: E731
    put([None, _c(ws, f'="Before: "&{P(ref["before"])}&" of the rows were correct. After: "&'
                      f'{P(ref["after"])}&". The validator fixed "&{N(ref["fixed"])}&" rows ("&'
                      f'{P(ref["fixed"])}&" of the file): "&{N(f"{ref["fixed"]}-({by_user})")}&'
                      f'" automatically and "&{N(by_user)}&" by your choice."',
                  bold=True, size=13)], 22)
    put([None, _c(ws, f'=IF({ref["review"]}=0,"No rows wait for your choice.",'
                      f'{N(ref["review"])}&" rows still wait for your choice. Pick a match for them '
                      f'in the validator, and the ""Correct after"" number goes up.")', color=INK_2)])
    put([])

    def section(title: str, header: list[str], rows: list[tuple[str, str, str]], *,
                chart=None, note: str = ""):
        """A small table in B:D (label, count formula, share formula) and its chart."""
        put([None, _c(ws, title, bold=True, size=13)], 20)
        if note:
            put([None, _c(ws, note, color=INK_2, italic=True)])
        top = row + 1
        put([None] + [_c(ws, h, bold=True, color=INK_2, border=True) for h in header])
        for label, cnt, share in rows:
            r = row + 1
            put([None, _c(ws, label, border=True),
                 _c(ws, "=" + cnt, num="#,##0", border=True),
                 _c(ws, f"=IF({share}=0,0,C{r}/{share})", num="0.0%", border=True)])
        need = 0
        if chart is not None and rows:
            ch = chart(top + 1, row)
            ws.add_chart(ch, f"F{top}")
            need = math.ceil(ch.height / 0.53) + 1  # a row is about 0.53 cm high
        for _ in range(max(0, need - (row - top + 1))):
            put([])
        put([])

    def rng(col: int, first: int, last: int) -> Reference:
        return Reference(ws, min_col=col, min_row=first, max_col=col, max_row=last)

    def hbar(title):
        return lambda a, b: _bar(title, rng(2, a, b), rng(3, a, b), horizontal=True,
                                 height=max(5, 0.9 * (b - a + 1) + 2.5))

    # 1. Before / after.
    section("Correct addresses: before and after", ["", "Rows", "Share"],
            [("Correct in your original file", ref["before"], T),
             ("Correct after the validator", ref["after"], T),
             ("Improvement", f"{ref['after']}-{ref['before']}", T)],
            chart=lambda a, b: _bar("Share of rows with a correct address", rng(2, a, a + 1),
                                    rng(4, a, a + 1), horizontal=False, height=8,
                                    colors=[GRAY, BLUE], percent=True))

    # 2. Status of each row.
    shown = [x for x in STATUS_ORDER if x != "NOT_FOUND" or s["counts"].get(x)]
    shown += [x for x, v in s["counts"].items() if v and x not in STATUS_ORDER]
    section("Result for each row", ["Status", "Rows", "Share"],
            [(x, st(x), T) for x in shown], chart=hbar("Rows by status"))

    # 3. What the tool fixed (wildcard tests on the reason text of FIXED rows).
    fx = ref["fixed"]
    section("What the validator fixed", ["Kind of change", "Rows", "Of FIXED"],
            [(name, k.count(("status", "FIXED"), *[("reason", p) for p in pats]), fx)
             for name, pats in FIX_KINDS_XL],
            note="One row can have more than one change.", chart=hbar("Changes in FIXED rows"))

    # 4. What still waits for a choice (the review_problem column of the Data sheet).
    rv = ref["review"]
    section("Waiting for your choice (REVIEW), by kind of problem",
            ["Kind of problem", "Rows", "Of REVIEW"],
            [(name, k.count(("status", "REVIEW"), (REVIEW_COL, name)), rv) for name, _ in GROUPS],
            chart=hbar("REVIEW rows by kind of problem"))

    # 5. What the validator could not fix, by reason.
    section("What the validator could not fix", ["Reason", "Rows", "Of all rows"],
            [(w, st(x), T) for x, w in NOT_FIXED_WORDS
             if x != "NOT_FOUND" or s["counts"].get(x)],
            note="These rows have no correct address yet.",
            chart=hbar("Rows not fixed, by reason"))

    # 6. By input file.
    if has_file and len(s["file_names"]) > 1:
        put([None, _c(ws, "By input file", bold=True, size=13)], 20)
        put([None] + [_c(ws, h, bold=True, color=INK_2, border=True) for h in
                      ["File", "Rows", "VALID", "", "FIXED", "REVIEW", "Not found", "Correct after"]])
        for f in s["file_names"]:
            r = row + 1
            ff = f.replace('"', '""')
            fc = lambda x: k.count(("source_file", ff), ("status", x))  # noqa: E731
            put([None, _c(ws, f, border=True),
                 _c(ws, "=" + k.count(("source_file", ff)), num="#,##0", border=True),
                 _c(ws, "=" + fc("VALID"), num="#,##0", border=True), _c(ws, None, border=True),
                 _c(ws, "=" + fc("FIXED"), num="#,##0", border=True),
                 _c(ws, "=" + fc("REVIEW"), num="#,##0", border=True),
                 _c(ws, "=" + "+".join(fc(x) for x in NOT_FOUND_SET), num="#,##0", border=True),
                 _c(ws, f"=IF(C{r}=0,0,(D{r}+F{r})/C{r})", num="0.0%", border=True)])


def with_review_problem(res: pd.DataFrame) -> pd.DataFrame:
    """res + the column review_problem: the kind of problem of each REVIEW row."""
    out = res.copy()
    kind = pd.Series("", index=res.index)
    if "status" in res and "reason" in res:
        rv = res["status"].eq("REVIEW")
        if rv.any():
            kind[rv] = problem_group(res.loc[rv, "reason"])
    out[REVIEW_COL] = kind
    return out


def _data_sheets(wb, res: pd.DataFrame) -> list:
    per = EXCEL_MAX_ROWS - 1
    n_sheets = max(1, math.ceil(len(res) / per))
    cols = [str(c) for c in res.columns]
    status_col = get_column_letter(cols.index("status") + 1) if "status" in cols else None
    widths = {REVIEW_COL: 28, "status": 17, "Original address": 42, "Corrected address": 42,
              "Why": 45, RESULT_COL: 11, SUGGEST_COL: 60,
              "option_1": 34, "option_2": 34, "option_3": 34, "confidence": 11}
    sheets = []
    for k in range(n_sheets):
        ws = wb.create_sheet("Data" if k == 0 else f"Data {k + 1}")
        sheets.append(ws.title)
        ws.freeze_panes = "A2"
        for i, c in enumerate(cols, 1):
            ws.column_dimensions[get_column_letter(i)].width = widths.get(c, max(10, min(len(c) + 2, 24)))
        part = res.iloc[k * per:(k + 1) * per]
        last = len(part) + 1
        ws.auto_filter.ref = f"A1:{get_column_letter(len(cols))}{last}"
        if status_col:
            rng = f"{status_col}2:{status_col}{last}"
            for st, color in STATUS_FILL.items():
                ws.conditional_formatting.add(
                    rng, CellIsRule(operator="equal", formula=[f'"{st}"'],
                                    fill=PatternFill("solid", bgColor=color)))
        head = []
        for c in cols:
            cell = WriteOnlyCell(ws, value=c)
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="44546A")
            head.append(cell)
        ws.append(head)
        # Plain values: fast. NaN -> empty cell. Text that starts with "=" stays text.
        obj = part.astype(object).where(part.notna(), None)
        for values in obj.itertuples(index=False, name=None):
            ws.append([_text(ws, v) if isinstance(v, str) and v.startswith("=") else v
                       for v in values])
    return sheets


def _text(ws, v: str) -> WriteOnlyCell:
    """A cell that keeps "=..." as text, so that input data never becomes a formula."""
    c = WriteOnlyCell(ws, value=v)
    c.data_type = "s"
    return c


def build_report(res: pd.DataFrame, *, run_seconds: float | None = None,
                 reference: str = "", csv_name: str = "validated_addresses.csv",
                 first: list[str] | None = None, address_cols: list[str] | None = None,
                 now: datetime | None = None) -> bytes:
    """The Excel report as bytes (README, Dashboard, Data).

    res is the app's result table (short column names); first and
    address_cols go to arrange().
    """
    made = (now or datetime.now()).strftime("%Y-%m-%d %H:%M")
    s = summarize(res)
    files = sorted(res["source_file"].astype(str).unique()) if "source_file" in res else []
    note = []
    if files:
        note.append("File: " + ", ".join(files[:3]) + (f" and {len(files) - 3} more" if len(files) > 3 else ""))
    note.append(f"{s['total']:,} rows")
    if run_seconds is not None:
        note.append(f"run time {run_seconds / 60:.1f} min" if run_seconds >= 90 else f"run time {run_seconds:.0f} s")
    if reference:
        note.append(f"reference data: {reference}")
    note.append(f"made on {made}")

    data = arrange(with_review_problem(res), first, address_cols)
    wb = Workbook(write_only=True)
    # Excel calculates the Dashboard formulas when it opens the file.
    wb.calculation = CalcProperties(fullCalcOnLoad=True)
    ws1 = wb.create_sheet("README")
    ws2 = wb.create_sheet("Dashboard")
    data_titles = [("Data" if k == 0 else f"Data {k + 1}")
                   for k in range(max(1, math.ceil(len(data) / (EXCEL_MAX_ROWS - 1))))]
    _readme(ws1, s, csv_name, data_titles, made)
    _dashboard(ws2, s, " · ".join(note), Counter([str(c) for c in data.columns], data_titles))
    _data_sheets(wb, data)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
