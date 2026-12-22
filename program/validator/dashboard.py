"""Numbers for the results dashboard in the app: share of each result, and why."""
from __future__ import annotations

import pandas as pd

from .choices import CHANGE_KINDS, GROUPS, problem_group, why_review

# What a corrected row changed, in plain words. One row can have more than one change.
CHANGE_NAMES = {
    "street name": "Street name fixed",
    "alias": "Other name of the street",
    "house number": "House number changed",
    "city": "City or town fixed or added",
    "ZIP": "ZIP code fixed or added",
}
CHOSEN = "Picked by you"
FORM_ONLY = "Only the form (abbreviations, apartment)"
TOP = 6  # most reasons shown for one result; the rest go into "Other reasons"


def pct(n: int, total: int) -> str:
    """'36%', or '<1%' for a small share that is not 0."""
    if not total or not n:
        return "0%"
    p = 100 * n / total
    return "<1%" if p < 1 else f"{p:.0f}%"


def why_counts(status: str, reason: pd.Series) -> tuple[pd.Series, bool]:
    """Counts of the reasons for the rows of one result, largest first.
    The bool is True if one row can be in more than one reason (the counts do not
    add up to the row count)."""
    r = reason.fillna("").astype(str)
    if r.empty:
        return pd.Series(dtype=int), False
    if status == "REVIEW":
        grp = problem_group(r)
        order = [g for g, _ in GROUPS]
        counts = grp.value_counts().reindex(order).dropna().astype(int)
        return counts[counts > 0].sort_values(ascending=False, kind="stable"), False
    if status == "FIXED":
        chosen = r.str.startswith("chosen by user")
        out = {CHOSEN: int(chosen.sum())}
        tool = r[~chosen]
        any_kind = pd.Series(False, index=tool.index)
        for kind, name in CHANGE_NAMES.items():
            m = tool.str.contains(CHANGE_KINDS[kind], regex=True)
            out[name] = int(m.sum())
            any_kind |= m
        out[FORM_ONLY] = int((~any_kind).sum())
        counts = pd.Series(out)
        counts = counts[counts > 0].sort_values(ascending=False, kind="stable")
        return counts, int(counts.sum()) > len(r)
    # Other results: the first part of the reason text ("several close matches: ..." -> ...).
    first = why_review(r).replace("", "(no reason given)")
    counts = first.value_counts()
    if len(counts) > TOP:
        counts = pd.concat([counts.iloc[:TOP - 1],
                            pd.Series({"Other reasons": int(counts.iloc[TOP - 1:].sum())})])
    return counts.astype(int), False
