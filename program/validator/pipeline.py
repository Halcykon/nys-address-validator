"""Run validation on a DataFrame and build the output table."""
from __future__ import annotations

import re

import pandas as pd

from .classify import EMPTY, FIXED, NOT_FOUND, OUT_OF_STATE, PO_BOX, REVIEW, VALID, Result, split_not_found
from .choices import line_with_unit
from .normalize import Address, city_key, from_parts, parse_full, zip_key, street_display, unit_label, usps_unit, zip_note
from .router import borough_for
from .statewide_duckdb import StatewideMatcher
from .usps import CITY_OTHER_PLACE, city_change, town_problem

FIELDS = ["full", "house", "street", "unit", "city", "state", "zip", "csz"]

_HINTS = {
    "full": [r"^(full_?)?address$", r"address_?line", r"^addr$", r"full", r"location"],
    "house": [r"house", r"^(street_?)?(no|num|number)$", r"bldg", r"building_?n"],
    "street": [r"^street(_?name)?$", r"^st(reet)?_?name", r"^street", r"road", r"address_?1$",
               r"addr_?1$"],
    "unit": [r"unit", r"apt", r"suite", r"address_?2$", r"addr_?2$"],
    # One column with city, state and ZIP ("Albany, NY 12207").
    "csz": [r"city.*(state|st|zip)", r"^csz$", r"city_?state", r"city_?zip"],
    "city": [r"city", r"town", r"borough", r"^boro$", r"municipal", r"place"],
    "zip": [r"zip", r"postal", r"postcode"],
    "state": [r"^state$", r"^st$"],
}


def guess_mapping(columns: list[str]) -> dict[str, str | None]:
    """Guess which CSV columns hold which address part."""
    norm = {c: re.sub(r"[^a-z0-9]+", "_", c.lower()).strip("_") for c in columns}
    used: set[str] = set()
    out: dict[str, str | None] = {}
    for f in ["csz", "zip", "unit", "house", "street", "city", "state", "full"]:
        out[f] = None
        for pat in _HINTS[f]:
            hit = next((c for c in columns if c not in used and re.search(pat, norm[c])), None)
            if hit:
                out[f], _ = hit, used.add(hit)
                break
    if out["full"] and out["street"]:
        out["full"] = None  # prefer split columns when both exist
    return out


_CSZ_RE = re.compile(r"^\s*(?P<city>.*?)[\s,]+(?P<state>[A-Za-z]{2}|N\.Y\.|New York)"
                     r"[\s,]+(?P<zip>\d{5}(?:-?\d{4})?)\s*$", re.IGNORECASE)
_CSZ_NO_ZIP_RE = re.compile(r"^\s*(?P<city>.*?)[\s,]+(?P<state>[A-Za-z]{2})\s*$")


def split_city_line(text) -> tuple[str, str, str]:
    """'Albany, NY 12207' -> ('Albany', 'NY', '12207'). Parts that are not there are ''."""
    t = " ".join(str(text or "").split())
    if not t:
        return "", "", ""
    m = _CSZ_RE.match(t)
    if m:
        return m["city"].strip(" ,"), m["state"].strip(), m["zip"]
    m = re.match(r"^\s*(?P<city>.*?)[\s,]+(?P<zip>\d{5}(?:-?\d{4})?)\s*$", t)
    if m:
        return m["city"].strip(" ,"), "", m["zip"]
    m = _CSZ_NO_ZIP_RE.match(t)
    if m and "," in t:
        return m["city"].strip(" ,"), m["state"].upper(), ""
    return t.strip(" ,"), "", ""


def _value(row, col) -> str:
    if not col:
        return ""
    v = row.get(col, "")
    return "" if v is None or (isinstance(v, float) and pd.isna(v)) else v


def row_address(row, m: dict) -> Address:
    def val(f):
        return _value(row, m.get(f))

    city, state, zip_ = val("city"), val("state"), val("zip")
    if m.get("csz"):  # a column with "City, ST 12345": the split columns win
        c2, s2, z2 = split_city_line(val("csz"))
        city, state, zip_ = city or c2, state or s2, zip_ or z2

    if m.get("full"):
        a = parse_full(val("full"))
        if _cell_parse_lost_text(a, city, zip_):
            # Frank's files: the address cell has only the street line, and the city and
            # ZIP are in their own columns. The parser read part of the cell as a city
            # ("100 STATE ST APT 3" -> city "APT 3") or the ZIP as an apartment. That text
            # would be lost: read the cell as a street line instead.
            a = from_parts(street=val("full"), unit=val("unit"), city=city, zip=zip_, state=state)
            a.raw = " ".join(str(x) for x in (val("full"), val("unit")) if str(x).strip())
            return a
        # Split columns (when also mapped) win over what the parser found.
        for f, v in (("unit", val("unit")), ("city", city), ("zip", zip_), ("state", state)):
            if v != "" and str(v).strip():
                setattr(a, f, str(v))
        a.raw = " ".join(str(x) for x in (val("full"), val("unit")) if str(x).strip())
        return a
    a = from_parts(val("house"), val("street"), val("unit"), city, zip_, state)
    a.raw = " ".join(str(x) for x in (val("house"), val("street"), val("unit")) if str(x).strip())
    return a


def _cell_parse_lost_text(a: Address, city, zip_) -> bool:
    """True if the City or ZIP column would replace text that the parser found in the
    address cell, and that text is not the same city or ZIP (so it would be lost)."""
    col_city, col_zip = city_key(city), zip_key(zip_)
    if not (col_city or col_zip):
        return False
    if a.city and col_city and city_key(a.city) != col_city:
        return True
    if a.city and not col_city:
        return True
    unit_words = usps_unit(a.unit).replace("#", " ").split()
    return bool(col_zip) and col_zip in unit_words


def row_unit(r: Result, a: Address) -> str:
    """The apartment of the output. An address found in messy text has the apartment
    found there; the parser's reading of that text is not used."""
    if r.found_in_text:
        return usps_unit(r.unit)
    return usps_unit(" ".join(x for x in (a.unit, r.unit) if x))


def unused_text(r: Result, a: Address) -> str:
    """Text of the address cell that is not in the output address (never dropped silently)."""
    if r.found_in_text:
        return r.leftover
    left = []
    for x in a.remarks:
        for head in ("text before the house number left out: ", "left out of the apartment: "):
            if x.startswith(head):
                left.append(x[len(head):])
    return " ".join(left)


def input_line(row, m: dict) -> str:
    """The address as it is in the input file, on one line (for comparison).
    Each part is shown one time only, also when two mapped columns hold it."""
    def val(f):
        return " ".join(str(_value(row, m.get(f))).split())

    full = val("full")
    street = full or " ".join(x for x in (val("house"), val("street")) if x)
    unit = val("unit")
    if unit and unit.upper() not in street.upper():
        street = f"{street} {unit}"
    tail = val("csz") or " ".join(x for x in (val("city"), val("state"), val("zip")) if x)
    if full and tail and tail.upper().replace(",", "") in full.upper().replace(",", ""):
        tail = ""  # the full address has the city, state and ZIP already
    return ", ".join(x for x in (street, tail) if x)


def _cols(r: Result, a: Address, raw: str = "") -> dict:
    b = r.best
    unit = row_unit(r, a)
    remarks = [] if r.found_in_text else a.remarks
    d = {
        "status": r.status,
        "confidence": r.confidence,
        "input_address": raw,
        "std_house": b.house if b else "",
        "std_street": street_display(b.street) if b else "",
        "std_unit": unit,
        "std_city": b.city if b else "",
        "std_state": "NY" if b else "",
        "std_zip": b.zip if b else "",
        "std_address": (b.line() if b else ""),
        "county": b.county if b else "",
        "latitude": b.lat if b else None,
        "longitude": b.lon if b else None,
        "bbl": (b.extra.get("bbl", "") if b else ""),
        "bin": (b.extra.get("bin", "") if b else ""),
        "source": r.source,
        "reason": "; ".join(dict.fromkeys(x for x in (*r.reason.split("; "), *remarks, zip_note(a.zip)) if x)),
        "unused_text": unused_text(r, a),
    }
    if b and unit:
        d["std_address"] = d["std_address"].replace(",", f" {unit_label(unit)},", 1)
    for k in range(3):
        # With the apartment, so the user sees the whole address (Frank, 2026-12-22).
        d[f"option_{k + 1}"] = (line_with_unit(r.candidates[k].line(), unit)
                                if k < len(r.candidates) and r.status == "REVIEW" else "")
    return d


# A city in the file that is a different place from the city of the ZIP
# ("349 State St, Buffalo 12207": 12207 is ALBANY). True: REVIEW, because the
# city or the ZIP can be wrong. False: corrected to the city of the ZIP, with a
# note in the reason column. (Suggested 2026-12-22; Frank can turn it off.)
CITY_OTHER_PLACE_REVIEW = True


def to_review(r: Result, why: str) -> None:
    """Send a match to REVIEW: a person checks it. The match stays Match 1."""
    r.status = REVIEW
    r.reason = "; ".join(x for x in (r.reason, why) if x)
    if r.best not in r.candidates:
        r.candidates = [r.best, *r.candidates]


def to_fixed(r: Result, note: str) -> None:
    """Frank, 2026-12-22: VALID ("matched, only format changed") must be true.
    A city that is added or changed, or a ZIP read from a typo, is a correction."""
    if r.status == VALID:
        r.status = FIXED
        r.reason = r.reason.replace("exact match", "").strip("; ")
    r.reason = "; ".join(x for x in (note, r.reason) if x)


def validate(df: pd.DataFrame, mapping: dict, matcher: StatewideMatcher,
             nyc=None, progress=None, phase=None) -> pd.DataFrame:
    """progress(p) gets 0..1 for the whole run. phase(text) gets the name of
    the step that runs now. Either callback can raise to stop the run."""
    def say(text):
        if phase:
            phase(text)

    def step(lo, hi):  # progress of one part of the run, as part of the whole
        return (lambda p: progress(lo + (hi - lo) * p)) if progress else None

    say("Reading the addresses")
    records = df.to_dict("records")  # much faster than iterrows for big files
    read = step(0.0, 0.1)
    addrs = []
    for k, row in enumerate(records):
        addrs.append(row_address(row, mapping))
        if read and k % 2000 == 0:
            read(k / max(len(records), 1))
    results: list[Result | None] = [None] * len(addrs)

    todo = []
    for i, a in enumerate(addrs):
        if a.out_of_state:
            results[i] = Result(OUT_OF_STATE, 0, None, [], "",
                                f"out of state ({a.state}): still deliverable, mail as written; "
                                "the tool checks New York addresses only")
            continue
        if a.po_box:
            results[i] = Result(PO_BOX, 0, None, [], "",
                                "PO Box: the reference data has street addresses only, not checked")
            continue
        if not (a.house or a.street or re.search(r"[A-Za-z0-9]", a.raw)):
            results[i] = Result(EMPTY, 0, None, [], "", "no address in this row")
            continue
        if nyc is not None:
            boro = borough_for(a)
            if boro:
                r = nyc.match(a, boro)
                if r is not None:
                    results[i] = r
                    continue
        todo.append(i)

    if todo:
        say("Matching the addresses")
        sub = matcher.match([addrs[i] for i in todo], progress=step(0.1, 0.95))
        for i, r in zip(todo, sub):
            results[i] = r
    for r in results:
        if r.status == NOT_FOUND:
            r.status = split_not_found(r.reason)
    for r, a in zip(results, addrs):
        # The apartment or the city text is not clear ("2 FL 373", "C/O BRC F",
        # "NEW410", "# 2 # 7"): a person checks it.
        doubts = [] if r.found_in_text else list(a.doubts)
        # Frank, 2026-12-22: an address has at most one "#". More: a person checks it.
        unit = row_unit(r, a)
        if unit.count("#") > 1:
            doubts.append(f"more than one # in the apartment: {unit}")
        if r.status in (VALID, FIXED) and r.best and doubts:
            to_review(r, "; ".join(doubts))
        # A letter in the ZIP was read as a digit ("122O7"): a correction.
        if r.status == VALID and zip_note(a.zip):
            to_fixed(r, "")
        # The city in the file is not the city of the output address.
        if r.status in (VALID, FIXED) and r.best:
            kind, note = city_change(a.city, r.best.city, r.best.zip)
            if kind == CITY_OTHER_PLACE and CITY_OTHER_PLACE_REVIEW:
                to_review(r, note)
            elif kind:
                to_fixed(r, note)
        # The town of the match is not a USPS town for its ZIP: a person checks it.
        if r.status in (VALID, FIXED) and r.best:
            why = town_problem(r.best.city, r.best.zip)
            if why:
                to_review(r, why)

    say("Making the results table")
    build = step(0.95, 1.0)
    rows = []
    for k, (r, a, row) in enumerate(zip(results, addrs, records)):
        rows.append(_cols(r, a, input_line(row, mapping)))
        if build and k % 5000 == 0:
            build(k / max(len(records), 1))
    if progress:
        progress(1.0)
    extra = pd.DataFrame(rows, index=df.index)
    return pd.concat([rename_reserved(df, list(extra.columns)), extra], axis=1)


# Columns that the app adds to the result table.
APP_COLUMNS = ["source_file", "choose"]


def rename_reserved(df: pd.DataFrame, output_cols: list[str]) -> pd.DataFrame:
    """Rename input columns whose names the validator or the app uses.

    The validator's own columns keep their names, because the app reads
    them by name ("status", "choose", ...). An input column "status"
    becomes "input_status" (then "input_status_2", ... if that is taken).
    """
    reserved = {c.lower() for c in output_cols + APP_COLUMNS}
    taken = {str(c).lower() for c in df.columns} | reserved
    ren = {}
    for c in df.columns:
        if str(c).lower() in reserved:
            new, n = f"input_{c}", 2
            while new.lower() in taken:
                new, n = f"input_{c}_{n}", n + 1
            ren[c] = new
            taken.add(new.lower())
    return df.rename(columns=ren) if ren else df


# A run where many rows fail in the same way is usually a wrong column choice
# (for example a "City, State ZIP" column chosen as City), not bad addresses.
FAIL_SHARE = 0.20
FAIL_MIN_ROWS = 20


def map_warning(res: pd.DataFrame) -> str:
    """A plain warning when too many rows could not be read or found, or ''.

    Counts the rows with an address (not EMPTY, PO_BOX or OUT_OF_STATE) whose
    status is NO_SUCH_STREET or INCOMPLETE.
    """
    if "status" not in res or not len(res):
        return ""
    status = res["status"].fillna("")
    reason = res["reason"].fillna("").astype(str) if "reason" in res else pd.Series("", index=res.index)
    base = ~status.isin(["EMPTY", "PO_BOX", "OUT_OF_STATE"])
    n = int(base.sum())
    if n < FAIL_MIN_ROWS:
        return ""
    no_area = (base & reason.str.startswith("ZIP and city not found")).sum()
    failed = (base & status.isin(["NO_SUCH_STREET", "INCOMPLETE"])).sum()
    if failed / n <= FAIL_SHARE:
        return ""
    pct = f"{failed / n:.0%}"
    if no_area / n > FAIL_SHARE / 2:
        why = (f"For {no_area:,} rows the tool found no known ZIP code or city. This usually "
               "means that the wrong column is selected for City or ZIP. If one column has "
               "city, state and ZIP together, select it as **City, state and ZIP (one column)**.")
    else:
        why = ("This usually means that a wrong column is selected for the house number, "
               "the street or the full address.")
    return (f"**{failed:,} of {n:,} rows ({pct}) are \"Street not found\" or \"Incomplete\".** "
            f"{why} Check the columns in step 1 and validate again.")


def city_problem(values: pd.Series) -> bool:
    """True if a City column mostly holds ZIP codes or 'NY' ("ALBANY NY 12207")."""
    v = values.astype(str).str.strip()
    v = v[v != ""]
    return bool(len(v)) and v.str.contains(r"\b\d{5}\b|\bNY\b", case=False, regex=True).mean() >= 0.5
