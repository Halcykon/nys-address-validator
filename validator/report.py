"""The Excel results report: README, Dashboard, and Data sheets.

Sheet 1 "README" tells how to read the file and how to get the data as CSV.
Sheet 2 "Dashboard" shows what the run did to the original file: counts,
before/after, what the tool fixed, and what is still open, with charts.
Sheet 3 "Data" has all the rows (more sheets "Data 2", ... only if a file
has more rows than one Excel sheet can hold).

The workbook is written in openpyxl's write-only mode, so that 100,000+
rows use little memory and time. Every number on the Dashboard is a
COUNTIFS formula on the Data sheet (the owner's rule: no fixed numbers), so
the Dashboard follows edits on the Data sheet. Excel calculates them when it
opens the file. The columns of the Data sheet come from output.build_output().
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
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.properties import PageSetupProperties
from openpyxl.workbook.properties import CalcProperties

from . import output as O
from .choices import GROUPS

EXCEL_MAX_ROWS = 1_048_576  # one header row + this - 1 data rows per sheet

# Colors (reference palette: blue for data, gray for "before", status colors
# only for the status words, always with the word itself).
BLUE = "257DE0"
GRAY = "9C9C9C"
INK = "191919"
INK_2 = "666666"
RULE = "D9D9D9"
TILE = "F3F6FA"
DECISION_FILL = {"1 OK TO MAIL": "DFF3E2", "2 CHECK BEFORE MAILING": "FEF0CC",
                 "3 DO NOT MAIL": "F9DCDC"}
# Bars for the 3 decisions: status colors (good / warning / critical), with labels.
DECISION_BAR = {"1 OK TO MAIL": "0AAC23", "2 CHECK BEFORE MAILING": "FBB315",
                "3 DO NOT MAIL": "DC3C3D"}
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
               "The matches are in val_match_1 to val_match_3."),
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

# The columns of the Data sheet, with their meaning, in order.
COLUMN_HELP = [
    (O.DECISION, "Can we mail this letter? 1 OK TO MAIL, 2 CHECK BEFORE MAILING, 3 DO NOT MAIL."),
    ("(your front columns)", "The columns of your file that you selected to show first, for "
                             "example the letter ID (the join key) and the person name. "
                             "Names unchanged."),
    (O.ORIGINAL, "The full address as it was in your file: street, apt, city, state, ZIP."),
    (O.CORRECTED, "The address to mail to (USPS style). Empty if no address is sure."),
    (O.WHAT_COL, "What the tool did, in words (for example \"Corrected by the tool\")."),
    (O.DETAILS, "The exact change or problem (for example \"street 'STAET ST' -> 'STATE ST'\")."),
    (O.PICK, "Excel only: a dropdown to pick the correct address for rows that need a choice."),
    ("val_street_line", "Corrected house number and street (for example 49 STATE ST)."),
    ("val_apt_unit", "Corrected apartment or unit (for example APT 3)."),
    ("val_city, val_state, val_zip", "Corrected city, state (NY), and 5-digit ZIP code."),
    (O.HOUSEHOLD[0], "The same code on all rows with the same corrected address and apartment."),
    (O.HOUSEHOLD[1], "How many rows go to this address. 1 = only this row."),
    (O.HOUSEHOLD[2], "YES = the same person name is at this address on another row "
                     "(most likely a duplicate letter)."),
    ("(your other front columns)", "Columns that you selected to keep after the validator's "
                                   "columns, for example the source row."),
    (O.TECH["status"], "Short code for val_what_happened. See \"Status codes\"."),
    ("val_match_1 ... val_match_3", "The possible addresses, best first, for rows that need a "
                                    "choice. The dropdown in val_pick_a_match shows them."),
    (O.TECH["confidence"], "How sure the tool is about the best match, from 0 to 1 (1 = exact)."),
    (O.TECH["review_problem"], "For rows that need a choice: the kind of problem."),
    (O.TECH["choose"], "The choice that you made in the app (Match 1-3, Keep, Reject)."),
    ("val_county", "County of the matched address."),
    ("val_latitude, val_longitude", "Map location of the matched address (empty for NYC PAD)."),
    ("val_nyc_tax_lot_bbl, val_nyc_building_bin", "NYC property and building numbers (NYC PAD)."),
    (O.TECH["source"], "Which official list matched (NYS address points or NYC PAD)."),
    (O.TECH["source_file"], "Name of the file that the row came from."),
    (O.ID_REPEAT, "How many rows have this ID. 1 = unique. 0 = the ID is empty."),
    (O.RUN_DATE, "Date of the run."),
    ("src_...", "All other columns of your input file, unchanged, with the prefix src_."),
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

REVIEW_COL = "review_problem"  # internal name; on the Data sheet: val_problem_type


# Statuses of rows that are not correct after the run, in words.
NOT_FIXED_WORDS = [
    ("REVIEW", "Needs your choice"),
    ("HOUSE_NOT_FOUND", "Street exists, house number not in the data"),
    ("NO_SUCH_STREET", "No such street in this ZIP code or city"),
    ("INCOMPLETE", "Address parts missing"),
    ("NOT_FOUND", "Not found for another reason"),
    ("REJECTED", "You rejected all the matches"),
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


def _readme(ws, s: dict, csv_name: str, data_sheets: list[str], made: str,
            groups: list[tuple[str, list[str]]]) -> None:
    ws.sheet_view.showGridLines = False
    _fit_page(ws, False)
    ws.column_dimensions["A"].width = 2
    ws.column_dimensions["B"].width = 34
    ws.column_dimensions["C"].width = 100
    blank = lambda: ws.append([])  # noqa: E731
    head = lambda text: ws.append([None, _c(ws, text, bold=True, size=13)])  # noqa: E731
    line = lambda k, v, **kw: ws.append([None, _c(ws, k, bold=True, **kw), _c(ws, v, wrap=True)])  # noqa: E731
    ws.append([None, _c(ws, "NY Address Validator: results", bold=True, size=18)])
    ws.append([None, _c(ws, f"Made on {made}. {s['total']:,} rows.", color=INK_2)])
    blank()
    head("This file has 3 parts")
    ws.append([None, _c(ws, "1. README", bold=True), _c(ws, "This sheet. It tells how to read the data.")])
    ws.append([None, _link(ws, "#'Dashboard'!A1", "2. Dashboard"),
               _c(ws, "The summary: how many addresses were correct, how many the tool fixed, "
                      "what is still open, and which letters go to the same address.", wrap=True)])
    ws.append([None, _link(ws, f"#'{data_sheets[0]}'!A1", "3. Data"),
               _c(ws, "All the rows, one row for each row of your file, in the same order. "
                      "Use the filter arrows in the first row to show one group of rows."
                      + (f" The rows continue on the sheets {', '.join(data_sheets[1:])}, "
                         "because one Excel sheet holds at most 1,048,575 rows."
                         if len(data_sheets) > 1 else ""), wrap=True)])
    blank()

    head("Get the data (sheet 3) as a CSV file")
    ws.row_dimensions[ws._max_row + 1].height = 24
    ws.append([None, _link(ws, csv_name, "Open the CSV file", button=True),
               _c(ws, f"Opens \"{csv_name}\". Click \"Download CSV\" in the validator to get it, "
                      "and keep it in the same folder as this Excel file. It has the same rows "
                      "and columns as sheet 3 (with no dropdown).", wrap=True)])
    line("Or, in Excel:", "Click the Data sheet. Click File > Save As (or Save a Copy). Select "
                          "\"CSV UTF-8 (Comma delimited) (*.csv)\". Click Save. Excel saves only "
                          "the sheet that is open.")
    line("Open a CSV in Excel", "Use Data > From Text/CSV, not a double-click, so that IDs and "
                                "ZIP codes keep their leading zeros (00123).")
    ws.append([None, _c(ws, "Why no macro button?", bold=True, color=INK_2),
               _c(ws, "A button that makes a CSV needs a macro (.xlsm file). Excel blocks macros "
                      "in files from a browser or a network share, and many offices turn macros "
                      "off. This file has no macros, so it always opens without a warning.",
                  wrap=True, color=INK_2)])
    blank()

    head("The mailing decision (first column of the Data sheet)")
    for k, v in [
        (O.OK, "The address is correct as entered, the tool corrected it, you picked a match "
               "in the app, or you kept it as entered. Mail to val_corrected_address."),
        (O.CHECK, "A person must check: the tool found possible matches, or the street exists "
                  "but the house number is not in the official data (it can be a new building)."),
        (O.NO, "No such street, address parts are missing, the row is empty, or you rejected "
               "all matches."),
    ]:
        line(k, v, fill=DECISION_FILL[k])
    blank()

    head("Pick a match in Excel (rows that need a choice)")
    line("How", "On the Data sheet, click the cell in val_pick_a_match. Click the arrow. Pick "
                "the correct address. The list shows val_match_1 to val_match_3.")
    line("Note", "A pick in Excel fills only that cell. It does not change the mailing decision "
                 "or the address parts. To apply picks to all columns, pick the matches in the "
                 "validator app and download again.")
    blank()

    head("Column colors (header row of the Data sheet)")
    ws.append([None, _c(ws, "There is one header row, so filters, joins, and CSV exports work. "
                            "The header color shows the group. Click + or - above the header to "
                            "show or hide a group.", color=INK_2)])
    for name, cols in groups:
        shown = ", ".join(cols[:6]) + (f", ... ({len(cols)} columns)" if len(cols) > 6 else "")
        ws.append([None, _c(ws, name, bold=True, color="FFFFFF", fill=O.GROUP_COLOR[name]),
                   _c(ws, f"{O.GROUP_HELP[name]} Columns: {shown}", wrap=True)])
    blank()

    head("How to read the Dashboard")
    for k, v in [
        ("Correct before", "Rows that were correct in your original file (status VALID)."),
        ("OK to mail", "Rows with mailing decision 1 OK TO MAIL: VALID, FIXED (by the tool or "
                       "by your choice), and rows that you kept."),
        ("Improvement", "OK to mail minus correct before, in percent of all rows. This is how "
                        "much of your file the validator made ready to mail."),
        ("What the validator fixed", "The kinds of change in FIXED rows. One row can have more "
                                     "than one change, so the sum can be more than the FIXED count."),
        ("Same address", "Rows that go to an address that other rows also go to, and likely "
                         "duplicate letters (the same name at the same address)."),
        ("The numbers", "All numbers are formulas that count the rows on the Data sheet. If you "
                        "change the Data sheet, they change too."),
    ]:
        line(k, v)
    blank()

    head("Status codes (val_status_code)")
    for k, v in STATUS_HELP:
        line(k, v, fill=STATUS_FILL.get(k))
    blank()

    head("The columns of the Data sheet, in order")
    for k, v in COLUMN_HELP:
        line(k, v)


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
    Dashboard follows the Data sheet: if you change a value there, the counts
    and the charts change too. Column names are the app's internal names; they
    are mapped to the names on the Data sheet.
    """

    def __init__(self, cols: list[str], sheets: list[str]):
        self.letter = {c: get_column_letter(i + 1) for i, c in enumerate(cols)}
        self.sheets = sheets

    def has(self, name: str) -> bool:
        return O.OUT_NAME.get(name, name) in self.letter

    def col(self, sheet: str, name: str) -> str:
        x = self.letter[O.OUT_NAME.get(name, name)]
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
    row = 0

    def put(cells, height=None):
        nonlocal row
        ws.append(cells)
        row += 1
        if height:
            ws.row_dimensions[row].height = height

    st = lambda v: k.count(("status", v))  # noqa: E731
    dec = lambda v: k.count((O.DECISION, v))  # noqa: E731
    by_user = k.count(("status", "FIXED"), ("reason", "chosen by user*"))

    put([None, _c(ws, "Dashboard: what the validator did to your file", bold=True, size=18)], 30)
    put([None, _c(ws, title_note, color=INK_2)])
    put([None, _c(ws, "All numbers on this sheet are formulas that count the rows on the Data "
                      "sheet. If you change the Data sheet, they change too.", color=INK_2, italic=True)])
    put([])

    # KPI tiles: label / number / percent. Each tile: (first column, width in columns).
    spots = [(2, 1), (3, 2), (6, 2), (9, 2), (12, 2), (15, 2)]
    num_row = row + 2
    names = ["total", "before", "fixed", "ok", "check", "no"]
    ref = {n: f"${get_column_letter(c)}${num_row}" for n, (c, _) in zip(names, spots)}
    T = ref["total"]
    tiles = [
        ("Rows in your file", k.rows(), None, INK),
        ("Correct before", st("VALID"), None, INK),
        ("Fixed", st("FIXED"), None, INK),
        ("1 OK to mail", dec(O.OK), DECISION_FILL[O.OK], BLUE),
        ("2 Check before mailing", dec(O.CHECK), DECISION_FILL[O.CHECK], INK),
        ("3 Do not mail", dec(O.NO), DECISION_FILL[O.NO], INK),
    ]
    lines = [[None] * 16 for _ in range(3)]
    for (label, formula, fill, color), (start, w), name in zip(tiles, spots, names):
        fill = fill or TILE
        for ln in lines:
            for j in range(w):
                ln[start - 1 + j] = _c(ws, None, fill=fill)
        lines[0][start - 1] = _c(ws, label, color=INK_2, fill=fill)
        lines[1][start - 1] = _c(ws, "=" + formula, bold=True, size=22, fill=fill, num="#,##0",
                                 align="left", color=color)
        if name != "total":
            lines[2][start - 1] = _c(ws, f"=IF({T}=0,0,{ref[name]}/{T})", color=INK_2, fill=fill,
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

    P = lambda x: f'TEXT(IF({T}=0,0,{x}/{T}),"0.0%")'  # noqa: E731
    auto = f"{ref['fixed']}-({by_user})"  # fixed by the tool, not by your choice
    N = lambda x: f'TEXT({x},"#,##0")'  # noqa: E731
    put([None, _c(ws, f'="Before: "&{P(ref["before"])}&" of the rows were correct. Now: "&'
                      f'{P(ref["ok"])}&" are OK to mail. The validator fixed "&{N(ref["fixed"])}&'
                      f'" rows ("&{P(ref["fixed"])}&" of the file): "&{N(auto)}&'
                      f'" automatically and "&{N(by_user)}&" by your choice."',
                  bold=True, size=13)], 22)
    put([None, _c(ws, f'=IF({ref["check"]}=0,"No rows need a check.",'
                      f'{N(ref["check"])}&" rows need a check before mailing. Pick a match for '
                      f'them in the validator, and the ""OK to mail"" number goes up.")', color=INK_2)])
    put([])

    def section(title: str, header: list[str], rows: list[tuple[str, str, str]], *,
                chart=None, note: str = "", fills: list[str] | None = None):
        """A small table in B:D (label, count formula, share formula) and its chart."""
        put([None, _c(ws, title, bold=True, size=13)], 20)
        if note:
            put([None, _c(ws, note, color=INK_2, italic=True)])
        top = row + 1
        put([None] + [_c(ws, h, bold=True, color=INK_2, border=True) for h in header])
        for i, (label, cnt, share) in enumerate(rows):
            r = row + 1
            put([None, _c(ws, label, border=True, fill=(fills or [None] * len(rows))[i]),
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

    def hbar(title, colors=None):
        return lambda a, b: _bar(title, rng(2, a, b), rng(3, a, b), horizontal=True,
                                 height=max(5, 0.9 * (b - a + 1) + 2.5), colors=colors)

    # 1. Before / after.
    section("Correct addresses: before and after", ["", "Rows", "Share"],
            [("Correct in your original file", ref["before"], T),
             ("OK to mail after the validator", ref["ok"], T),
             ("Improvement", f"{ref['ok']}-{ref['before']}", T)],
            chart=lambda a, b: _bar("Share of rows with a correct address", rng(2, a, a + 1),
                                    rng(4, a, a + 1), horizontal=False, height=8,
                                    colors=[GRAY, BLUE], percent=True))

    # 2. Mailing decision.
    section("Mailing decision", ["Decision", "Rows", "Share"],
            [(x, ref[n], T) for x, n in zip(O.DECISIONS, ["ok", "check", "no"])],
            fills=[DECISION_FILL[x] for x in O.DECISIONS],
            chart=hbar("Rows by mailing decision", colors=[DECISION_BAR[x] for x in O.DECISIONS]))

    # 3. What happened to each row.
    shown = [x for x in O.WHAT if x != "NOT_FOUND" or s["counts"].get(x)]
    rows3 = []
    for x in shown:
        if x == "FIXED":
            rows3.append((O.WHAT[x][0], f"{st('FIXED')}-({by_user})", T))
        elif x == "FIXED_BY_USER":
            rows3.append((O.WHAT[x][0], by_user, T))
        else:
            rows3.append((O.WHAT[x][0].split(" (")[0], st(x), T))
    rows3 += [(x, st(x), T) for x, v in s["counts"].items() if v and x not in O.WHAT]
    section("What happened to each row", ["What happened", "Rows", "Share"], rows3,
            chart=hbar("Rows by what happened"))

    # 4. What the tool fixed (wildcard tests on the reason text of FIXED rows).
    fx = ref["fixed"]
    section("What the validator fixed", ["Kind of change", "Rows", "Of FIXED"],
            [(name, k.count(("status", "FIXED"), *[("reason", p) for p in pats]), fx)
             for name, pats in FIX_KINDS_XL],
            note="One row can have more than one change.", chart=hbar("Changes in FIXED rows"))

    # 5. What still needs a choice (the val_problem_type column).
    rv = f"({st('REVIEW')})"
    picked = k.count(("status", "REVIEW"), (O.PICK, "<>"))
    section("Needs your choice, by kind of problem", ["Kind of problem", "Rows", "Of these"],
            [(name, k.count(("status", "REVIEW"), (REVIEW_COL, name)), rv) for name, _ in GROUPS]
            + [("Picked in Excel (val_pick_a_match)", picked, rv)],
            chart=hbar("Rows that need a choice, by kind of problem"))

    # 6. Could not fix.
    section("What the validator could not fix", ["Reason", "Rows", "Of all rows"],
            [(w, st(x), T) for x, w in NOT_FIXED_WORDS
             if x != "NOT_FOUND" or s["counts"].get(x)],
            note="These rows have no correct address yet.",
            chart=hbar("Rows not fixed, by reason"))

    # 7. Same address and IDs.
    same = [("Rows that share an address with other rows", k.count((O.HOUSEHOLD[1], ">1")), T),
            ("Likely duplicate letters (same name, same address)",
             k.count((O.HOUSEHOLD[2], "YES")), T)]
    if k.has(O.ID_REPEAT):
        same += [("Rows with an ID that is used more than once", k.count((O.ID_REPEAT, ">1")), T),
                 ("Rows with an empty ID", k.count((O.ID_REPEAT, "0")), T)]
    section("Same address and IDs", ["Check", "Rows", "Of all rows"], same,
            note="Only flags: no row is removed. Rows with a repeated or empty ID can break a "
                 "join on the ID.")

    # 8. By input file.
    if len(s["file_names"]) > 1 and k.has("source_file"):
        put([None, _c(ws, "By input file", bold=True, size=13)], 20)
        put([None] + [_c(ws, h, bold=True, color=INK_2, border=True) for h in
                      ["File", "Rows", "Correct before", "", "OK to mail", "Check", "Do not mail",
                       "OK to mail %"]])
        for f in s["file_names"]:
            r = row + 1
            ff = f.replace('"', '""')
            fc = lambda *c: k.count(("source_file", ff), *c)  # noqa: E731
            put([None, _c(ws, f, border=True),
                 _c(ws, "=" + fc(), num="#,##0", border=True),
                 _c(ws, "=" + fc(("status", "VALID")), num="#,##0", border=True),
                 _c(ws, None, border=True),
                 _c(ws, "=" + fc((O.DECISION, O.OK)), num="#,##0", border=True),
                 _c(ws, "=" + fc((O.DECISION, O.CHECK)), num="#,##0", border=True),
                 _c(ws, "=" + fc((O.DECISION, O.NO)), num="#,##0", border=True),
                 _c(ws, f"=IF(C{r}=0,0,F{r}/C{r})", num="0.0%", border=True)])


def _data_sheets(wb, data: pd.DataFrame, groups: dict[str, str]) -> list:
    per = EXCEL_MAX_ROWS - 1
    n_sheets = max(1, math.ceil(len(data) / per))
    cols = [str(c) for c in data.columns]
    L = {c: get_column_letter(i + 1) for i, c in enumerate(cols)}
    widths = {O.DECISION: 24, O.ORIGINAL: 42, O.CORRECTED: 42, O.WHAT_COL: 30, O.DETAILS: 45,
              O.PICK: 42, "val_street_line": 28, "val_city": 16, "val_zip": 8, "val_state": 8,
              O.HOUSEHOLD[0]: 14, O.HOUSEHOLD[1]: 12, O.HOUSEHOLD[2]: 12}
    sheets = []
    for s_i in range(n_sheets):
        ws = wb.create_sheet("Data" if s_i == 0 else f"Data {s_i + 1}")
        sheets.append(ws.title)
        ws.freeze_panes = "B2"
        ws.sheet_properties.outlinePr.summaryRight = False  # the +/- button sits left of a group
        ws.column_dimensions.max_outline = 2  # openpyxl writes the sheet format before the columns
        for i, c in enumerate(cols, 1):
            ws.column_dimensions[get_column_letter(i)].width = widths.get(
                c, 34 if c in O.MATCHES else max(10, min(len(c) + 2, 24)))
        # Groups that fold with the +/- buttons above the header: the technical
        # and source columns (level 1), and the source columns on their own (level 2).
        for c in cols:
            if groups[c] in (O.TECHG, O.SRC):
                ws.column_dimensions[L[c]].outline_level = 1 if groups[c] == O.TECHG else 2
        part = data.iloc[s_i * per:(s_i + 1) * per]
        last = len(part) + 1
        ws.auto_filter.ref = f"A1:{get_column_letter(len(cols))}{last}"
        dcol = L[O.DECISION]
        for val, color in DECISION_FILL.items():
            ws.conditional_formatting.add(
                f"{dcol}2:{dcol}{last}", CellIsRule(operator="equal", formula=[f'"{val}"'],
                                                    fill=PatternFill("solid", bgColor=color)))
        # The dropdown: a list from the 3 match cells of the same row.
        if last > 1:
            dv = DataValidation(type="list", formula1=f"${L[O.MATCHES[0]]}2:${L[O.MATCHES[-1]]}2",
                                allow_blank=True, showErrorMessage=False, showInputMessage=True,
                                promptTitle="Pick a match",
                                prompt="Pick the correct address from the list.")
            dv.add(f"{L[O.PICK]}2:{L[O.PICK]}{last}")
            ws.data_validations.append(dv)
        head = []
        for c in cols:
            cell = WriteOnlyCell(ws, value=c)
            g = groups[c]
            cell.font = Font(bold=True, color=INK if g == O.SRC else "FFFFFF")
            cell.fill = PatternFill("solid", fgColor=O.GROUP_COLOR[g])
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


def output_table(res: pd.DataFrame, *, id_col: str | None = None, name_col: str | None = None,
                 first: list[str] | None = None, near: list[str] | None = None,
                 now: datetime | None = None) -> pd.DataFrame:
    """The table of the CSV and the Data sheet (the same columns)."""
    return O.build_output(res, id_col=id_col, name_col=name_col, first=first, near=near,
                          run_date=(now or datetime.now()).strftime("%Y-%m-%d"))


def build_report(res: pd.DataFrame, *, run_seconds: float | None = None,
                 reference: str = "", csv_name: str = "validated_addresses.csv",
                 id_col: str | None = None, name_col: str | None = None,
                 first: list[str] | None = None, near: list[str] | None = None,
                 now: datetime | None = None) -> bytes:
    """The Excel report as bytes (README, Dashboard, Data).

    res is the app's result table (internal column names). The other
    arguments go to output.build_output().
    """
    now = now or datetime.now()
    made = now.strftime("%Y-%m-%d %H:%M")
    s = summarize(res)
    files = s["file_names"]
    note = []
    if files:
        note.append("File: " + ", ".join(files[:3]) + (f" and {len(files) - 3} more" if len(files) > 3 else ""))
    note.append(f"{s['total']:,} rows")
    if run_seconds is not None:
        note.append(f"run time {run_seconds / 60:.1f} min" if run_seconds >= 90 else f"run time {run_seconds:.0f} s")
    if reference:
        note.append(f"reference data: {reference}")
    note.append(f"made on {made}")

    data = output_table(res, id_col=id_col, name_col=name_col, first=first, near=near, now=now)
    cols = [str(c) for c in data.columns]
    first_ok = [c for c in (first or []) if c in cols]
    near_ok = [c for c in (near or []) if c in cols]
    groups = O.column_groups(cols, first_ok, near_ok)
    legend = [(g, [c for c in cols if groups[c] == g]) for g in O.GROUP_COLOR]
    legend = [(g, cs) for g, cs in legend if cs]

    wb = Workbook(write_only=True)
    # Excel calculates the Dashboard formulas when it opens the file.
    wb.calculation = CalcProperties(fullCalcOnLoad=True)
    ws1 = wb.create_sheet("README")
    ws2 = wb.create_sheet("Dashboard")
    data_titles = [("Data" if k == 0 else f"Data {k + 1}")
                   for k in range(max(1, math.ceil(len(data) / (EXCEL_MAX_ROWS - 1))))]
    _readme(ws1, s, csv_name, data_titles, made, legend)
    _dashboard(ws2, s, " · ".join(note), Counter(cols, data_titles))
    _data_sheets(wb, data, groups)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
