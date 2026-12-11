"""Result type and the rules that turn candidate scores into a status."""
from __future__ import annotations

from dataclasses import dataclass, field

VALID = "VALID"
FIXED = "FIXED"
REVIEW = "REVIEW"
NOT_FOUND = "NOT_FOUND"
EMPTY = "EMPTY"

# A fix is applied automatically only if it is strong AND clearly better
# than the next candidate. Everything else goes to REVIEW. These numbers
# are tuned by tests/test_accuracy.py; a wrong auto-fix costs more than a
# REVIEW row, so stay strict.
AUTO_FIX_MIN = 0.92
AUTO_FIX_GAP = 0.04
REVIEW_MIN = 0.80


@dataclass
class Candidate:
    score: float
    house: str
    street: str
    city: str
    zip: str
    county: str = ""
    lat: float | None = None
    lon: float | None = None
    changes: list[str] = field(default_factory=list)
    house_exact: bool = True
    extra: dict = field(default_factory=dict)

    @property
    def ident(self) -> tuple:
        return (self.house, self.street, self.zip)

    def line(self) -> str:
        return f"{self.house} {self.street}, {self.city} NY {self.zip}".strip()


@dataclass
class Result:
    status: str
    confidence: float = 0.0
    best: Candidate | None = None
    candidates: list[Candidate] = field(default_factory=list)
    source: str = ""
    reason: str = ""


def decide(cands: list[Candidate], source: str, fail_reason: str) -> Result:
    """Choose the status from a list of scored candidates."""
    uniq: dict[tuple, Candidate] = {}
    for c in cands:
        if c.score >= REVIEW_MIN and (c.ident not in uniq or c.score > uniq[c.ident].score):
            uniq[c.ident] = c
    ranked = sorted(uniq.values(), key=lambda c: -c.score)
    if not ranked:
        return Result(NOT_FOUND, 0.0, None, [], source, fail_reason)
    best = ranked[0]
    gap = best.score - (ranked[1].score if len(ranked) > 1 else 0.0)
    if best.score >= AUTO_FIX_MIN and gap >= AUTO_FIX_GAP and best.house_exact:
        return Result(FIXED, round(best.score, 3), best, ranked[:3], source, "; ".join(best.changes))
    why = "several close matches" if gap < AUTO_FIX_GAP else (
        "house number changed" if not best.house_exact else "low match score")
    return Result(REVIEW, round(best.score, 3), best, ranked[:3], source,
                  f"{why}: " + "; ".join(best.changes))
