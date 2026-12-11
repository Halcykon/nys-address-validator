"""NYC addresses through NYC Planning's Geosupport Desktop Edition.

Geosupport is optional. If it is not installed (or the bitness does not
match Python), `load()` returns None and NYC rows use the statewide
DuckDB path instead.

Needs on Windows: Geosupport Desktop Edition 64-bit, GEOFILES set to its
`fls` folder, its `bin` folder on PATH, and `pip install python-geosupport`.
"""
from __future__ import annotations

from .classify import FIXED, VALID, Candidate, Result, decide
from .normalize import Address, street_key
from .router import BOROUGH_LABEL
from .statewide_duckdb import _street_score

SOURCE = "NYC Geosupport"


def load():
    """Return a NycGeosupport object, or None with the reason why not."""
    try:
        from geosupport import Geosupport, GeosupportError  # noqa: F401
        g = Geosupport()
        return NycGeosupport(g), "ok"
    except Exception as e:  # ImportError, OSError (DLL), bitness mismatch
        return None, f"{type(e).__name__}: {e}"


def _get(d: dict, *keys, default=""):
    for k in keys:
        v = d.get(k)
        if isinstance(v, dict):
            continue
        if v not in (None, ""):
            return str(v).strip()
    return default


def _similar_names(result: dict) -> list[str]:
    """Geosupport returns up to 10 similar street names when a name is wrong."""
    for k, v in result.items():
        if "street names" in k.lower() and isinstance(v, list):
            return [str(x).strip() for x in v if str(x).strip()]
    return []


class NycGeosupport:
    def __init__(self, g):
        from geosupport import GeosupportError
        self.g = g
        self.Err = GeosupportError
        try:
            self.release = str(g.help("version") or "")
        except Exception:
            self.release = ""

    def _call(self, house: str, street: str, boro: int) -> dict:
        return self.g["1B"]({"house_number": house, "street_name": street,
                             "borough_code": str(boro)})

    def _cand(self, r: dict, score: float, changes: list[str]) -> Candidate:
        bbl = r.get("BOROUGH BLOCK LOT (BBL)")
        bbl = bbl.get("BOROUGH BLOCK LOT (BBL)", "") if isinstance(bbl, dict) else (bbl or "")
        lat, lon = _get(r, "Latitude"), _get(r, "Longitude")
        return Candidate(
            score=score,
            house=_get(r, "House Number - Display Format", "House Number"),
            street=_get(r, "First Street Name Normalized", "Street Name"),
            city=_get(r, "USPS Preferred City Name", "First Borough Name"),
            zip=_get(r, "ZIP Code"),
            county=BOROUGH_LABEL.get(int(_get(r, "First Borough Code", default="0") or 0), ""),
            lat=float(lat) if lat else None,
            lon=float(lon) if lon else None,
            changes=changes,
            extra={"bbl": str(bbl), "bin": _get(r, "Building Identification Number (BIN)",
                                                 "Building Identification Number (BIN) of Input Address or NAP")},
        )

    def match(self, a: Address, boro: int) -> Result | None:
        """Return a Result, or None when the statewide path should try."""
        house, street = a.house_key, a.street
        if not house or not street:
            return None
        try:
            r = self._call(house, street, boro)
            c = self._cand(r, 1.0, [])
            if a.zip_key and c.zip and c.zip != a.zip_key:
                c.changes.append(f"ZIP {a.zip_key} -> {c.zip}")
                c.score = 0.97
                return Result(FIXED, 0.97, c, [c], SOURCE, "; ".join(c.changes))
            return Result(VALID, 1.0, c, [c], SOURCE, "exact match")
        except self.Err as e:
            res = getattr(e, "result", {}) or {}
            names = _similar_names(res)
            if not names:
                return None  # e.g. house number out of range -> statewide path
            key = street_key(street)
            cands = []
            for n in sorted(names, key=lambda n: -_street_score(key, street_key(n)))[:4]:
                score = _street_score(key, street_key(n))
                if score < 0.80:
                    continue
                try:
                    r = self._call(house, n, boro)
                    cands.append(self._cand(r, score, [f"street '{street}' -> '{n}'"]))
                except self.Err:
                    continue
            if not cands:
                return None
            return decide(cands, SOURCE, "")
