"""Find a real address inside messy address text (Frank, 2026-12-22).

This is a last pass for rows that the normal match could not find as typed:
"3 349 State St", "12207 349 State St", "349STATE ST", "349 State St XQ7
CALL MOM". It does not try to know why the extra text is there. It looks
for a house number followed by a street name that the reference data has
at that house number, in the ZIP (or the city when there is no usable ZIP).

Whatever text is not part of the address is "left over":
  - nothing left over, or only a repeat (the house number or street typed
    again, the row's ZIP, city or NY)       -> Corrected
  - a normal apartment after the street     -> Corrected, with the apartment
  - anything else                           -> Review, with the text shown
  - two or more different real addresses    -> Review, each one a match
A street found only by a close spelling is never corrected here: Review.
The left-over text is never dropped silently; it goes in its own column.
"""
from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field

import pandas as pd
from rapidfuzz import fuzz
from rapidfuzz.distance import JaroWinkler

from .normalize import (DIRECTIONS, SUFFIXES, UNIT_STRONG, USPS_UNIT, _clean, city_key, house_key, street_key,
                        unit_parts)

NOTE_FOUND = "address found in the text"
NOTE_REPEAT = "repeated text left out"
NOTE_UNUSED = "text not used"
NOTE_SEVERAL = "more than one real address in the text"
NOTE_CLOSE = "street found by a close spelling"
NOTE_QUEENS = "house number read in another way"

MAX_STREET_WORDS = 6
CLOSE_MIN = 0.90          # close spelling: a match, but Review only

_HOUSE_TOK = re.compile(r"\d+[A-Z]?|\d+-\d+[A-Z]?")
_ORDINAL = re.compile(r"\d+(ST|ND|RD|TH)")
_GLUED_NUM_WORD = re.compile(r"(\d+(?:-\d+)?)([A-Z]{3,})")   # 349STATE -> 349 STATE, 75-11ROOSEVELT
_GLUED_WORD_NUM = re.compile(r"([A-Z]{2,})(\d+[A-Z]?)")  # APT4B -> APT 4B, WEST115 -> WEST 115
# Words that are split from a number glued to them: "APT4B", "WEST115", "AVE4G".
_SPLIT_WORDS = set(USPS_UNIT) | UNIT_STRONG | set(SUFFIXES) | set(SUFFIXES.values()) | set(DIRECTIONS) | \
    set(DIRECTIONS.values())
_STATE_WORDS = {"NY", "N Y", "NEW YORK"}


def tokens(text: str) -> list[str]:
    """Words of the address text. '#' is a word. Glued number and word are split."""
    s = str(text or "").upper().replace("#", " HASHMARK ")
    s = re.sub(r"(?<=\d)/(?=\d)", "FRACSLASH", s)
    out = []
    for t in _clean(s).replace("FRACSLASH", "/").split():
        if t == "HASHMARK":
            out.append("#")
            continue
        m = _GLUED_NUM_WORD.fullmatch(t)
        if m and not _ORDINAL.fullmatch(t):
            out += [m.group(1), m.group(2)]
            continue
        m = _GLUED_WORD_NUM.fullmatch(t)
        if m and m.group(1) in _SPLIT_WORDS:
            out += [m.group(1), m.group(2)]
            continue
        out.append(t)
    return out


def _ordinal_ok(n: str, suf: str) -> bool:
    k = int(n)
    want = "TH" if k % 100 in (11, 12, 13) else {1: "ST", 2: "ND", 3: "RD"}.get(k % 10, "TH")
    return suf == want


def _starts(toks: list[str]) -> list[tuple[int, int, str, str, list[str]]]:
    """(first word of the house number, first word of the street, house key, guess,
    words to put before the street) to try.

    guess is '' when the house number is as typed. Otherwise it says how the number
    was read; such a reading is never Corrected here, only shown for Review.
    """
    out = []
    for i, t in enumerate(toks):
        if _HOUSE_TOK.fullmatch(t) and not _ORDINAL.fullmatch(t):
            out.append((i, i + 1, house_key(t), "", []))
            # A Queens house number typed with a space: "37 15 81 ST" -> 37-15
            if t.isdigit() and i + 1 < len(toks) and toks[i + 1].isdigit() and len(toks[i + 1]) <= 3:
                out.append((i, i + 2, f"{house_key(t)}-{toks[i + 1]}", f"'{t} {toks[i + 1]}'", []))
            # A Queens house number that lost its hyphen: "3715 81 ST" -> 37-15
            if t.isdigit() and len(t) in (4, 5):
                out.append((i, i + 1, f"{house_key(t[:-2])}-{t[-2:]}", f"'{t}'", []))
            # A direction glued to the house number: "196S ALLEN ST" -> 196 S ALLEN ST
            m = re.fullmatch(r"(\d+)([NSEW])", t)
            if m:
                out.append((i, i + 1, house_key(m.group(1)), "", [m.group(2)]))
        # A house number glued to a numbered street: "28105TH AVE" -> 28 105TH AVE (a guess)
        m = re.fullmatch(r"(\d{2,})(ST|ND|RD|TH)", t)
        if m:
            d = m.group(1)
            for k in range(1, len(d)):
                if d[k] != "0" and _ordinal_ok(d[k:], m.group(2)):
                    out.append((i, i + 1, house_key(d[:k]), f"'{t}'", [d[k:] + m.group(2)]))
    return out


def _close(a: str, b: str) -> float:
    if a == b:
        return 1.0
    return max(JaroWinkler.normalized_similarity(a, b), fuzz.ratio(a, b) / 100.0)


@dataclass
class Hit:
    start: int
    s: int            # first street word
    end: int          # one past the last street word
    rec: tuple        # (house, street_key, street_display, city_display, zip, county, lat, lon)
    score: float      # 1.0 exact street, 0.98 another spelling, lower: close spelling
    guess: str = ""   # the typed house number, if it was read in another way ("'37 15'")


@dataclass
class Found:
    hits: list[Hit]
    unit: str = ""
    repeat: list[str] = field(default_factory=list)
    leftover: str = ""

    @property
    def sure(self) -> bool:
        return len(self.hits) == 1 and self.hits[0].score >= 0.98 and not self.leftover


def candidate_keys(toks: list[str]) -> set[str]:
    return {h for _, _, h, _, _ in _starts(toks)}


def lookup(con, rows: list[tuple[int, set[str], str, str]]) -> dict[int, list[tuple]]:
    """Reference records for (row, house keys, ZIP, city key), in one SQL join.

    The city is used only when the row has no ZIP or the ZIP is not in the data.
    """
    data = [(i, h, z, c) for i, hs, z, c in rows for h in hs]
    out: dict[int, list[tuple]] = defaultdict(list)
    if not data:
        return out
    df = pd.DataFrame(data, columns=["i", "house", "zip", "city_key"])
    con.register("fit_inp", df)
    try:
        q = ("SELECT DISTINCT f.i, r.house, r.street_key, r.street_display, r.city_display, r.zip, "
             "r.county, r.lat, r.lon FROM fit_inp f JOIN addresses r ON r.house = f.house AND "
             "(r.zip = f.zip OR (f.city_key <> '' AND r.city_key = f.city_key AND f.zip = ''))")
        for i, *rec in con.execute(q).fetchall():
            out[i].append(tuple(rec))
    finally:
        con.unregister("fit_inp")
    return out


def find(toks: list[str], recs: list[tuple], other_spellings=None) -> list[Hit]:
    """All real addresses in the words: for each house number, the longest street after it."""
    # house -> street key -> records (one street can be in two ZIPs of one city)
    by_house: dict[str, dict[str, list[tuple]]] = defaultdict(lambda: defaultdict(list))
    for rec in recs:
        if rec not in by_house[rec[0]][rec[1]]:
            by_house[rec[0]][rec[1]].append(rec)
    hits: list[Hit] = []
    for start, s, h, guess, pre in _starts(toks):
        streets = by_house.get(h)
        if not streets:
            continue
        best: list[Hit] | None = None
        for end in range(s + (0 if pre else 1), min(len(toks), s + MAX_STREET_WORDS) + 1):
            span = pre + toks[s:end]
            if not span:
                continue
            if not any(ch.isalpha() for ch in "".join(span)) or "#" in span:
                continue
            if span[0] in UNIT_STRONG:
                continue
            sk = street_key(" ".join(span))
            score, rec = 0.0, None
            if sk in streets:
                score, rec = 1.0, streets[sk]
            elif other_spellings:
                alt = [k for k in other_spellings(sk) if k in streets]
                if alt:
                    score, rec = 0.98, streets[alt[0]]
            if not rec and not span[0].isdigit():
                # A close spelling ("STATE STREEET"): only words with letters, and
                # the first letter the same.
                close = [(_close(sk, k), k) for k in streets if k[:1] == sk[:1]]
                close = [x for x in close if x[0] >= CLOSE_MIN]
                if close:
                    sc, k = max(close)
                    score, rec = min(sc, 0.95), streets[k]
            if rec and guess:
                score = min(score, 0.97)  # "37 15" read as 37-15: a guess, never Corrected here
            if rec and (best is None or (score, end) >= (best[0].score, best[0].end)):
                best = [Hit(start, s, end, r, score, guess) for r in rec]
        if best:
            hits += best
    return hits


def _repeat_words(row_zip: str, row_city: str, rec: tuple) -> set[str]:
    words = set(_STATE_WORDS) | {"NY", "NEW", "YORK"}
    for v in (row_zip, rec[4]):
        if v:
            words.add(v[:5])
    for c in (row_city, rec[3]):
        words |= set(city_key(c).split())
    return words


def judge(toks: list[str], hits: list[Hit], row_zip: str, row_city: str) -> Found:
    """Sort the words that are not the address into repeats, an apartment, and left-over text."""
    # The same address found two times is one address ("349 STATE ST 349 STATE ST").
    uniq: dict[tuple, Hit] = {}
    for h in hits:
        key = (h.rec[0], h.rec[1], h.rec[4])
        if key not in uniq or h.score > uniq[key].score:
            uniq[key] = h
    top = sorted(uniq.values(), key=lambda h: (-h.score, h.start))
    if not top:
        return Found([])
    main = top[0]
    # Words inside any found copy of the main address are a repeat of it.
    same = [h for h in hits if (h.rec[0], h.rec[1], h.rec[4]) == (main.rec[0], main.rec[1], main.rec[4])]
    used = set(range(main.start, main.end))
    rep_idx = {k for h in same if h is not main for k in range(h.start, h.end)}
    addr_words = set(toks[main.start:main.end])
    rep_words = _repeat_words(row_zip, row_city, main.rec)
    before = [k for k in range(main.start) if k not in rep_idx]
    after = [k for k in range(main.end, len(toks)) if k not in rep_idx]
    repeat = [toks[k] for k in sorted(rep_idx - used)]
    left: list[str] = []
    for k in before:
        t = toks[k]
        if t in addr_words or t in rep_words:
            repeat.append(t)
        else:
            left.append(t)
    # After the street: the city, state and ZIP at the end are a repeat; the rest is
    # the apartment if it reads as one.
    tail = [toks[k] for k in after]
    while tail and tail[-1] in rep_words:
        repeat.insert(len(repeat), tail.pop())
    # A word typed two times in a row ("APT 5 5") is one word.
    dedup: list[str] = []
    for t in tail:
        if dedup and t == dedup[-1] and not t.isalpha():
            repeat.append(t)
            continue
        dedup.append(t)
    unit = ""
    if dedup:
        u, dropped, unsure = unit_parts(" ".join(dedup))
        if u and not dropped and not unsure:
            unit = u
        else:
            left += dedup
    found = Found(top, unit=unit, repeat=repeat, leftover=" ".join(left))
    return found
