"""NY Address Validator - local web page (Streamlit).

Start:  streamlit run app.py   (or double-click "Start Validator.bat")
"""
from __future__ import annotations

import io
import re
import time
from pathlib import Path

import pandas as pd
import streamlit as st

from validator import nyc_geosupport
from validator.pipeline import FIELDS, guess_mapping, validate
from validator.statewide_duckdb import StatewideMatcher

ROOT = Path(__file__).parent
DB_MAIN = ROOT / "data" / "ny_addresses.duckdb"
DB_SAMPLE = ROOT / "data" / "sample.duckdb"
STATUS_ORDER = ["VALID", "FIXED", "REVIEW", "NOT_FOUND", "EMPTY"]
LINE_RE = re.compile(r"^(\S+) (.+), (.*) NY (\d{5})$")

st.set_page_config(page_title="NY Address Validator", page_icon="📍", layout="wide")


@st.cache_resource
def get_matcher(path: str) -> StatewideMatcher:
    return StatewideMatcher(path)


@st.cache_resource
def get_nyc():
    return nyc_geosupport.load()


def read_csv(f) -> pd.DataFrame:
    raw = f.getvalue()
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return pd.read_csv(io.BytesIO(raw), dtype=str, encoding=enc, keep_default_na=False)
        except UnicodeDecodeError:
            continue
    raise ValueError("Cannot read the file encoding")


# ---------------------------------------------------------------- sidebar
with st.sidebar:
    st.header("Reference data")
    db = DB_MAIN if DB_MAIN.exists() else (DB_SAMPLE if DB_SAMPLE.exists() else None)
    if db is None:
        st.error("No reference database. Run `scripts\\build_reference.py` first (see README).")
        st.stop()
    matcher = get_matcher(str(db))
    if db == DB_SAMPLE:
        st.warning("Using the SYNTHETIC SAMPLE database. Build the real NYS file for real results.")
    st.caption(f"File: `{db.name}`")
    st.caption(f"Source: {matcher.meta.get('source_file', '?')}")
    st.caption(f"Built: {matcher.meta.get('built_at', '?')}")
    st.caption(f"Addresses: {int(matcher.meta.get('address_count', 0)):,}")

    st.header("NYC PAD")
    if matcher.pad:
        st.caption(f"File: {matcher.meta.get('pad_file', '?')}")
        st.caption(f"Built: {matcher.meta.get('pad_built_at', '?')}")
        st.caption(f"Ranges: {int(matcher.meta.get('pad_ranges', 0)):,} · "
                   f"aliases: {int(matcher.meta.get('pad_aliases', 0)):,}")
    else:
        st.caption("Not loaded. Drag bobaadr.txt onto \"Add NYC PAD.bat\" to add NYC "
                   "street aliases, BBL, and BIN.")

    st.header("NYC Geosupport")
    nyc, nyc_msg = get_nyc()
    use_nyc = False
    if nyc:
        use_nyc = st.toggle("Use Geosupport for NYC rows", value=True)
        st.caption(f"Release: {nyc.release or 'unknown'}")
    else:
        st.caption("Not installed. NYC rows use the NYS address points. This is OK.")
        with st.expander("Details"):
            st.code(nyc_msg)

# ---------------------------------------------------------------- main
st.title("📍 NY Address Validator")
st.write("Drop CSV files. The tool marks each address as **VALID**, **FIXED**, "
         "**REVIEW** (you choose), or **NOT_FOUND**. All work stays on this computer.")

files = st.file_uploader("CSV files", type=["csv", "txt"], accept_multiple_files=True)
if not files:
    st.info("Tip: split columns (house number, street, unit, city, ZIP) give the best results. "
            "One full-address column also works.")
    st.stop()

frames = {}
for f in files:
    try:
        frames[f.name] = read_csv(f)
    except Exception as e:
        st.error(f"{f.name}: {e}")
if not frames:
    st.stop()

# Column mapping per distinct header layout.
st.subheader("1. Check the columns")
layouts: dict[tuple, list[str]] = {}
for name, df in frames.items():
    layouts.setdefault(tuple(df.columns), []).append(name)

mappings: dict[tuple, dict] = {}
labels = {"full": "Full address (one column)", "house": "House number", "street": "Street",
          "unit": "Apt / unit", "city": "City / town", "zip": "ZIP", "state": "State"}
for cols, names in layouts.items():
    with st.expander(f"Columns for: {', '.join(names)}", expanded=True):
        guess = guess_mapping(list(cols))
        opts = ["(none)"] + list(cols)
        m = {}
        grid = st.columns(len(FIELDS))
        for g, fld in zip(grid, FIELDS):
            default = opts.index(guess[fld]) if guess.get(fld) in opts else 0
            v = g.selectbox(labels[fld], opts, index=default, key=f"{hash(cols)}-{fld}")
            m[fld] = None if v == "(none)" else v
        if not (m["full"] or m["street"]):
            st.warning("Select a Street column or a Full address column.")
        mappings[cols] = m
        st.dataframe(frames[names[0]].head(3), use_container_width=True, hide_index=True)

# Run.
st.subheader("2. Validate")
total = sum(len(df) for df in frames.values())
if st.button(f"Validate {total:,} rows", type="primary"):
    bar = st.progress(0.0, text="Working ...")
    t0 = time.time()
    outs, done = [], 0
    for name, df in frames.items():
        m = mappings[tuple(df.columns)]
        if not (m["full"] or m["street"]):
            continue
        base = done

        def prog(p, base=base, n=len(df)):
            bar.progress(min((base + p * n) / total, 1.0), text=f"{name} ...")

        o = validate(df, m, matcher, nyc if use_nyc else None, progress=prog)
        o.insert(0, "source_file", name)
        outs.append(o)
        done += len(df)
    bar.empty()
    if outs:
        res = pd.concat(outs, ignore_index=True)
        res.insert(1, "choose", "")
        st.session_state.result = res
        st.session_state.secs = time.time() - t0

if "result" not in st.session_state:
    st.stop()

res: pd.DataFrame = st.session_state.result
st.caption(f"Done in {st.session_state.secs:.1f} s")

# Summary cards.
counts = res.status.value_counts()
cards = st.columns(len(STATUS_ORDER))
for c, s in zip(cards, STATUS_ORDER):
    c.metric(s, f"{counts.get(s, 0):,}")

st.subheader("3. Check the results")
show = st.multiselect("Show status", STATUS_ORDER, default=["FIXED", "REVIEW", "NOT_FOUND"])
view = res[res.status.isin(show)]
key_cols = ["source_file", "choose", "status", "confidence", "std_address", "reason",
            "option_1", "option_2", "option_3"]
orig_cols = [c for c in res.columns if c not in key_cols and not c.startswith("std_")
             and c not in ("county", "latitude", "longitude", "bbl", "bin", "source")]
edited = st.data_editor(
    view[key_cols + orig_cols],
    use_container_width=True,
    hide_index=True,
    disabled=[c for c in key_cols + orig_cols if c != "choose"],
    column_config={
        "choose": st.column_config.SelectboxColumn(
            "Choose", help="For REVIEW rows: pick option 1-3, or keep the original",
            options=["", "option 1", "option 2", "option 3", "keep original", "reject"]),
        "confidence": st.column_config.ProgressColumn("Confidence", min_value=0, max_value=1),
    },
    key="editor",
)

if st.button("Apply my choices"):
    n = 0
    for idx, row in edited.iterrows():
        ch = row["choose"]
        if not ch:
            continue
        res.at[idx, "choose"] = ch
        if ch.startswith("option"):
            line = res.at[idx, f"option_{ch[-1]}"]
            mm = LINE_RE.match(line or "")
            if mm:
                res.loc[idx, ["std_house", "std_street", "std_city", "std_zip"]] = mm.groups()
                res.at[idx, "std_state"] = "NY"
                res.at[idx, "std_address"] = line
                res.at[idx, "status"] = "FIXED"
                res.at[idx, "reason"] = f"chosen by user ({ch})"
                n += 1
        elif ch == "keep original":
            res.at[idx, "status"] = "KEPT"
            res.at[idx, "reason"] = "kept by user"
            n += 1
        elif ch == "reject":
            res.at[idx, "status"] = "NOT_FOUND"
            res.at[idx, "reason"] = "rejected by user"
            n += 1
    st.session_state.result = res
    st.success(f"Applied {n} choices.")
    st.rerun()

# Download.
st.subheader("4. Download")
c1, c2 = st.columns(2)
c1.download_button("Download CSV", res.to_csv(index=False).encode("utf-8-sig"),
                   "validated_addresses.csv", "text/csv")
xbuf = io.BytesIO()
with pd.ExcelWriter(xbuf, engine="openpyxl") as xw:
    res.to_excel(xw, index=False, sheet_name="All")
    for s in ["REVIEW", "NOT_FOUND"]:
        part = res[res.status == s]
        if len(part):
            part.to_excel(xw, index=False, sheet_name=s)
c2.download_button("Download Excel", xbuf.getvalue(), "validated_addresses.xlsx",
                   "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
