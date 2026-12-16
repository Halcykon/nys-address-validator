"""NY Address Validator - local web page (Streamlit).

Start:  streamlit run app.py   (or double-click "Start Validator.bat")
"""
from __future__ import annotations

import io
import time
from pathlib import Path

import pandas as pd
import streamlit as st

from validator import nyc_geosupport
from validator.choices import CHOICES, GROUPS, apply_choice, highlight, problem_group
from validator.pipeline import FIELDS, guess_mapping, validate
from validator.runtools import (Job, JobBoard, Settings, check_folder, fmt_duration, output_name,
                                remember_mapping, remembered_mapping, save_csv)
from validator.statewide_duckdb import StatewideMatcher

ROOT = Path(__file__).parent
DB_MAIN = ROOT / "data" / "ny_addresses.duckdb"
DB_SAMPLE = ROOT / "data" / "sample.duckdb"
SETTINGS = Settings(ROOT / "data" / "settings.json")
STATUS_ORDER = ["VALID", "FIXED", "REVIEW", "HOUSE_NOT_FOUND", "NO_SUCH_STREET", "INCOMPLETE", "EMPTY"]

st.set_page_config(page_title="NY Address Validator", page_icon="📍", layout="wide")


@st.cache_resource
def get_matcher(path: str) -> StatewideMatcher:
    return StatewideMatcher(path)


@st.cache_resource
def get_nyc():
    return nyc_geosupport.load()


@st.cache_resource
def get_board() -> JobBoard:
    """The latest run. It lives as long as the program, not the browser tab."""
    return JobBoard()


board = get_board()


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

    if (ROOT / "python" / "python.exe").exists():
        st.caption("New data or a new version: open the "
                   "[setup and update page](http://localhost:8502).")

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

    st.header("Save results")
    saved_folder = SETTINGS.get("output_folder", "")
    out_folder = st.text_input(
        "Folder for the results", value=saved_folder,
        placeholder=r"For example \\server\share\addresses or H:\Documents\results",
        help="Copy the folder path from File Explorer (click the address bar) and paste it here. "
             "A network share is OK.").strip().strip('"')
    auto_save = st.toggle("Save the results to this folder after each run",
                          value=bool(SETTINGS.get("auto_save", False)), disabled=not out_folder)
    folder_problem = check_folder(out_folder) if out_folder else None
    if out_folder and folder_problem:
        st.error(folder_problem)
    elif out_folder:
        st.caption("✅ The tool can write in this folder.")
    if (out_folder, auto_save) != (saved_folder, bool(SETTINGS.get("auto_save", False))):
        SETTINGS.set("output_folder", out_folder)
        SETTINGS.set("auto_save", bool(auto_save and out_folder))
    save_folder = out_folder if out_folder and not folder_problem else ""

# ---------------------------------------------------------------- main
st.title("📍 NY Address Validator")
st.write("Drop CSV files. The tool marks each address as **VALID**, **FIXED**, "
         "**REVIEW** (you choose), **HOUSE_NOT_FOUND**, **NO_SUCH_STREET**, or **INCOMPLETE**. "
         "All work stays on this computer.")

def load_job(job: Job) -> None:
    """Put a finished run on the page (once per browser tab)."""
    st.session_state.loaded_job = job.id
    job.picked_up = True
    res = job.result
    st.session_state.result = res
    st.session_state.secs = job.elapsed
    st.session_state.run_names = job.names
    st.session_state.save_name = job.saved_to.name if job.saved_to else output_name(job.names)
    st.session_state.save_msg = (
        ("ok", f"Saved to `{job.saved_to}`") if job.saved_to else
        ("err", f"Auto-save failed: {job.save_error}. Use the Download buttons below.")
        if job.save_error else None)
    st.session_state.review_ids = list(res.index[res.status == "REVIEW"])
    st.session_state.review_pos = 0
    st.session_state.pop("review_name", None)
    st.session_state.pop("xlsx", None)
    st.session_state.pop("csv", None)


@st.fragment(run_every=1.0)
def run_status() -> None:
    """Rows done, speed, and time left. Updates each second without a full reload."""
    job = board.job
    if job is None:
        return
    if not job.running:
        st.rerun(scope="app")
    st.progress(min(job.done / max(job.total, 1), 1.0),
                text=f"{job.current} · {job.text()}" if job.current else job.text())
    st.caption("The run goes on even if you close this tab. Open http://localhost:8501 "
               "again to see it. Do not close the black Validator window."
               + (" The results are saved to your folder when the run ends." if job.save_folder else ""))


job = board.job
if job is not None and job.running:
    st.subheader("Run in progress")
    run_status()
    st.stop()
if job is not None and not job.running and st.session_state.get("loaded_job") != job.id:
    if job.error:
        if st.session_state.get("started_job") == job.id:
            st.error(f"The run stopped with an error: {job.error}")
            st.session_state.loaded_job = job.id
    elif st.session_state.get("started_job") == job.id:
        load_job(job)
    else:
        ended = time.strftime("%H:%M", time.localtime(job.finished))
        st.info(f"A run of {job.total:,} rows ({', '.join(job.names)}) ended at {ended}."
                + (f" It is saved to `{job.saved_to}`." if job.saved_to else ""))
        if st.button("Open the results of that run"):
            load_job(job)
            st.rerun()

files = st.file_uploader("CSV files", type=["csv", "txt"], accept_multiple_files=True)
if not files and "result" not in st.session_state:
    st.info("Tip: split columns (house number, street, unit, city, ZIP) give the best results. "
            "One full-address column also works.")
    st.stop()

frames = {}
for f in files or []:
    try:
        frames[f.name] = read_csv(f)
    except Exception as e:
        st.error(f"{f.name}: {e}")

if frames:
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
            saved = remembered_mapping(SETTINGS, cols)
            guess = saved or guess_mapping(list(cols))
            if saved:
                st.caption("✅ These are the columns you used last time for a file with the same "
                           "column names. Change them if they are wrong.")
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
    total = sum(len(df) for df in frames.values()
                if mappings[tuple(df.columns)]["full"] or mappings[tuple(df.columns)]["street"])
    if save_folder and auto_save:
        st.caption(f"The results will be saved to `{save_folder}` when the run ends.")
    if st.button(f"Validate {total:,} rows", type="primary", disabled=total == 0):
        for cols, m in mappings.items():
            if m["full"] or m["street"]:
                remember_mapping(SETTINGS, cols, m)
        work_frames = {n: d for n, d in frames.items()
                       if mappings[tuple(d.columns)]["full"] or mappings[tuple(d.columns)]["street"]}
        work_maps = {n: mappings[tuple(d.columns)] for n, d in work_frames.items()}
        nyc_ = nyc if use_nyc else None
        folder_ = save_folder if auto_save else ""

        def work(job: Job) -> pd.DataFrame:
            outs = []
            for name, df in work_frames.items():
                base = job.done
                job.current = name

                def prog(p, base=base, n=len(df)):
                    job.done = min(base + int(p * n), job.total)

                o = validate(df, work_maps[name], matcher, nyc_, progress=prog)
                o.insert(0, "source_file", name)
                outs.append(o)
                job.done = base + len(df)
            res = pd.concat(outs, ignore_index=True)
            res.insert(1, "choose", "")
            if folder_:
                job.current = "Saving to your folder"
                try:
                    job.saved_to = save_csv(res, folder_, output_name(job.names))
                except OSError as e:
                    job.save_error = str(e)
            return res

        new_job = Job(total, list(work_frames))
        new_job.save_folder = folder_
        if board.start(new_job, work):
            st.session_state.started_job = new_job.id
            st.rerun()
        else:
            st.warning("Another run is going. Wait until it ends.")

if "result" not in st.session_state:
    st.stop()

res: pd.DataFrame = st.session_state.result
st.caption(f"Done in {fmt_duration(st.session_state.secs)}")
msg = st.session_state.get("save_msg")
if msg:
    (st.success if msg[0] == "ok" else st.error)(msg[1])

# Summary cards.
counts = res.status.value_counts()
HELP = {
    "VALID": "The address is in the reference data as it is.",
    "FIXED": "The tool corrected the address. The reason column tells what changed.",
    "REVIEW": "Possible matches, but you must choose.",
    "HOUSE_NOT_FOUND": "The street exists, but this house number is not in the data. "
                       "It can be real (for example, a new building).",
    "NO_SUCH_STREET": "No street with this name, or a similar name, in this ZIP or city. "
                      "Most likely a bad address.",
    "INCOMPLETE": "No house number, no street, or no ZIP and no city.",
    "EMPTY": "The row has no address.",
}
row1 = ["VALID", "FIXED", "REVIEW"] + [s_ for s_ in ("KEPT", "REJECTED") if counts.get(s_, 0)]
row2 = ["HOUSE_NOT_FOUND", "NO_SUCH_STREET", "INCOMPLETE", "EMPTY"] + (
    ["NOT_FOUND"] if counts.get("NOT_FOUND", 0) else [])
for row_ in (row1, row2):
    for c, s_ in zip(st.columns(max(len(row1), len(row2))), row_):
        c.metric(s_.replace("_", " "), f"{counts.get(s_, 0):,}", help=HELP.get(s_))

# Friendly names for the result columns (the downloaded file keeps the
# short names, so other tools can read it).
LABELS = {
    "choose": "✏️ Your choice",
    "status": "Status",
    "confidence": "Confidence",
    "input_address": "Address as entered",
    "std_address": "Corrected address",
    "option_1": "Match 1",
    "option_2": "Match 2",
    "option_3": "Match 3",
    "reason": "What changed / why",
    "source": "Data source",
    "source_file": "Input file",
}


def changed(n: int) -> None:
    st.session_state.result = res
    st.session_state.pop("xlsx", None)
    st.session_state.pop("csv", None)
    st.toast(f"Saved {n:,} choices.")


st.subheader("3. Check the results")
pending = res[res.status == "REVIEW"]
st.write(f"**{len(pending):,} rows need your choice (REVIEW).** "
         "Pick a fix one row at a time, or apply one choice to a group of rows.")
tab_one, tab_bulk, tab_all = st.tabs(["👉 Review one by one", "⚡ Bulk choices", "📋 All rows (table)"])

# ---- one row at a time: the input and the matches side by side.
with tab_one:
    ids = [i for i in st.session_state.get("review_ids", []) if i in res.index]
    group_name = st.session_state.get("review_name")
    if group_name:
        n1, n2 = st.columns([3, 1])
        n1.info(f"Reviewing the group: **{group_name}**")
        if n2.button("Show all REVIEW rows"):
            st.session_state.review_ids = list(res.index[res.status == "REVIEW"])
            st.session_state.review_pos = 0
            st.session_state.pop("review_name", None)
            st.rerun()
    if not ids:
        st.success("No REVIEW rows.")
    else:
        pos = min(st.session_state.get("review_pos", 0), len(ids) - 1)
        idx = ids[pos]
        row = res.loc[idx]
        done = int((res.loc[ids, "status"] != "REVIEW").sum())
        st.progress(done / len(ids), text=f"Row {pos + 1:,} of {len(ids):,} · {done:,} decided")
        left, right = st.columns(2)
        with left:
            st.caption("Address as entered")
            st.markdown(f"### {row['input_address'] or '(empty)'}")
            st.caption(f"Why REVIEW: {row['reason']}")
            st.caption(f"File: {row.get('source_file', '')} · status now: **{row['status']}**")
        with right:
            st.caption("Pick the correct address. **Bold** words differ from your input.")
            opts, labels = [], []
            for k in (1, 2, 3):
                line = row.get(f"option_{k}", "")
                if line:
                    opts.append(f"Match {k}")
                    labels.append(f"Match {k}: {highlight(line, row['input_address'])}")
            opts += ["Keep as entered", "Reject"]
            labels += ["Keep my address as entered", "None of these: mark REJECTED"]
            current = row["choose"] if row["choose"] in opts else opts[0]
            pick = st.radio("Choice", opts, index=opts.index(current), key=f"pick-{idx}",
                            format_func=lambda o: labels[opts.index(o)], label_visibility="collapsed")
        b1, b2, b3, _ = st.columns([1, 1.4, 1, 4])
        if b1.button("◀ Back", disabled=pos == 0):
            st.session_state.review_pos = pos - 1
            st.rerun()
        if b2.button("Save and next ▶", type="primary"):
            changed(apply_choice(res, [idx], pick))
            st.session_state.review_pos = min(pos + 1, len(ids) - 1)
            st.rerun()
        if b3.button("Skip ▶", disabled=pos == len(ids) - 1):
            st.session_state.review_pos = pos + 1
            st.rerun()

# ---- one choice for many rows: REVIEW rows in groups of the same problem.
with tab_bulk:
    if pending.empty:
        st.success("No REVIEW rows left.")
    else:
        if st.session_state.get("review_name"):
            st.success(f"**{st.session_state.review_name}** are ready in the **👉 Review one by one** tab.")
        st.caption("The REVIEW rows are in groups of the same kind of problem. "
                   "For each group, accept the best match for all rows, keep all rows as entered, "
                   "or open the rows one by one.")
        with st.expander("Only part of the rows (optional)"):
            g1, g2 = st.columns(2)
            min_conf = g1.slider("Only rows with confidence of at least", 0.0, 1.0, 0.0, 0.01)
            files_ = sorted(pending.source_file.unique()) if "source_file" in pending else []
            sel_file = g2.multiselect("Only these input files", files_, placeholder="All files")
        part = pending[pending.confidence >= min_conf]
        if sel_file:
            part = part[part.source_file.isin(sel_file)]
        grp = problem_group(part.reason)
        for gi, (name, help_) in enumerate(GROUPS):
            rows = part[grp == name]
            if rows.empty:
                continue
            with st.container(border=True):
                h1, h2 = st.columns([3, 1])
                h1.markdown(f"#### {name}")
                h1.caption(help_)
                h2.metric("Rows", f"{len(rows):,}")
                ex = rows.iloc[0]
                st.markdown(f"Example: `{ex['input_address']}` → {highlight(ex['option_1'], ex['input_address'])}")
                k1, k2, k3, _ = st.columns([1.3, 1.2, 1, 2])
                if k1.button(f"Accept Match 1 for all {len(rows):,}", key=f"acc-{gi}", type="primary"):
                    changed(apply_choice(res, rows.index, "Match 1"))
                    st.rerun()
                if k2.button(f"Keep all {len(rows):,} as entered", key=f"keep-{gi}"):
                    changed(apply_choice(res, rows.index, "Keep as entered"))
                    st.rerun()
                if k3.button("Review these", key=f"rev-{gi}"):
                    st.session_state.review_ids = list(rows.index)
                    st.session_state.review_pos = 0
                    st.session_state.review_name = f"{name} ({len(rows):,} rows)"
                    st.rerun()
                with st.expander("See the first rows of this group"):
                    st.dataframe(rows[["confidence", "input_address", "option_1", "reason"]].head(50),
                                 use_container_width=True, hide_index=True,
                                 column_config={k: LABELS[k] for k in ["input_address", "option_1", "reason"]}
                                 | {"confidence": st.column_config.ProgressColumn(
                                     "Confidence", min_value=0, max_value=1)})

# ---- the full table, editable in the choice column.
with tab_all:
    show = st.multiselect("Show status", STATUS_ORDER + ["KEPT", "REJECTED", "NOT_FOUND"],
                          default=["FIXED", "REVIEW", "HOUSE_NOT_FOUND", "NO_SUCH_STREET"])
    view = res[res.status.isin(show)]
    key_cols = ["choose", "status", "confidence", "input_address", "std_address", "reason",
                "option_1", "option_2", "option_3", "source_file"]
    orig_cols = [c for c in res.columns if c not in key_cols and not c.startswith("std_")
                 and c not in ("county", "latitude", "longitude", "bbl", "bin", "source")]
    st.info("Only the **✏️ Your choice** column can be changed: click a cell in it, pick a value, "
            "and then click **Save my choices**. The other columns are read-only.")
    edited = st.data_editor(
        view[key_cols + orig_cols],
        use_container_width=True,
        hide_index=True,
        disabled=[c for c in key_cols + orig_cols if c != "choose"],
        column_config={k: LABELS[k] for k in key_cols if k in LABELS} | {
            "choose": st.column_config.SelectboxColumn(
                LABELS["choose"], help="For REVIEW rows: pick Match 1-3, Keep as entered, or Reject",
                options=[""] + CHOICES, width="medium"),
            "confidence": st.column_config.ProgressColumn("Confidence", min_value=0, max_value=1),
        },
        key="editor",
    )
    if st.button("Save my choices", type="primary"):
        new = edited["choose"].fillna("")
        diff = new[(new != "") & (new != res.loc[new.index, "choose"].fillna(""))]
        n = sum(apply_choice(res, diff.index[diff == ch], ch) for ch in CHOICES)
        changed(n)
        st.rerun()

# Download.
st.subheader("4. Download")
if save_folder:
    name_ = st.session_state.get("save_name") or output_name(st.session_state.get("run_names", []))
    s1, s2 = st.columns([1, 3])
    if s1.button("💾 Save to my folder", help="Writes the CSV, with your choices, to the folder "
                 "in the sidebar. It replaces the file of this run if it is there."):
        with st.spinner("Saving ..."):
            try:
                st.session_state.save_msg = ("ok", f"Saved to `{save_csv(res, save_folder, name_)}`")
                st.session_state.save_name = name_
            except OSError as e:
                st.session_state.save_msg = ("err", f"Could not save: {e}")
        st.rerun()
    s2.caption(f"File: `{name_}` in `{save_folder}`. Click again after you make choices, "
               "so the saved file has them.")
c1, c2 = st.columns(2)
if "csv" not in st.session_state:  # big files: make the CSV once, not on each click
    st.session_state.csv = res.to_csv(index=False).encode("utf-8-sig")
c1.download_button("Download CSV", st.session_state.csv,
                   "validated_addresses.csv", "text/csv")
# Excel takes long for big files, so make it only when asked.
if "xlsx" not in st.session_state:
    if c2.button("Prepare Excel file"):
        with st.spinner("Making the Excel file ..."):
            xbuf = io.BytesIO()
            with pd.ExcelWriter(xbuf, engine="openpyxl") as xw:
                res.to_excel(xw, index=False, sheet_name="All")
                for s_ in ["REVIEW", "HOUSE_NOT_FOUND", "NO_SUCH_STREET", "INCOMPLETE"]:
                    part = res[res.status == s_]
                    if len(part):
                        part.to_excel(xw, index=False, sheet_name=s_)
            st.session_state.xlsx = xbuf.getvalue()
        st.rerun()
else:
    c2.download_button("Download Excel", st.session_state.xlsx, "validated_addresses.xlsx",
                       "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
