"""Address parsing and normalization.

All matching runs on *keys*: uppercase, USPS abbreviations, no punctuation,
ordinal numbers without suffix ("W 42ND STREET" -> "W 42 ST").
The same functions build the reference keys and the input keys, so both
sides always agree.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import usaddress

# USPS Publication 28 street suffixes (common subset, plus the spellings
# that appear most often in NY data).
SUFFIXES = {
    "ALLEY": "ALY", "ALY": "ALY", "ANNEX": "ANX", "ARCADE": "ARC",
    "AVENUE": "AVE", "AVE": "AVE", "AV": "AVE", "AVN": "AVE", "AVENU": "AVE",
    "BEACH": "BCH", "BOULEVARD": "BLVD", "BLVD": "BLVD", "BOUL": "BLVD",
    "BRIDGE": "BRG", "BROOK": "BRK", "BYPASS": "BYP", "CAUSEWAY": "CSWY",
    "CENTER": "CTR", "CIRCLE": "CIR", "CIR": "CIR", "CIRC": "CIR",
    "CLOSE": "CLOSE", "COURT": "CT", "CT": "CT", "COURTS": "CTS",
    "COVE": "CV", "CRESCENT": "CRES", "CRES": "CRES", "CROSSING": "XING",
    "DRIVE": "DR", "DR": "DR", "DRV": "DR", "EXPRESSWAY": "EXPY", "EXPY": "EXPY",
    "EXTENSION": "EXT", "EXT": "EXT", "FREEWAY": "FWY", "GARDENS": "GDNS",
    "GDNS": "GDNS", "GREEN": "GRN", "HARBOR": "HBR", "HEIGHTS": "HTS",
    "HTS": "HTS", "HIGHWAY": "HWY", "HWY": "HWY", "HILL": "HL", "HOLLOW": "HOLW",
    "ISLAND": "IS", "JUNCTION": "JCT", "KNOLL": "KNL", "LAKE": "LK",
    "LANDING": "LNDG", "LANE": "LN", "LN": "LN", "LOOP": "LOOP", "MALL": "MALL",
    "MANOR": "MNR", "MEADOW": "MDW", "MEADOWS": "MDWS", "MEWS": "MEWS",
    "MOUNT": "MT", "MOUNTAIN": "MTN", "OVAL": "OVAL", "PARK": "PARK",
    "PARKWAY": "PKWY", "PKWY": "PKWY", "PKY": "PKWY", "PASS": "PASS",
    "PATH": "PATH", "PIKE": "PIKE", "PLACE": "PL", "PL": "PL", "PLAZA": "PLZ",
    "PLZ": "PLZ", "POINT": "PT", "PORT": "PRT", "RIDGE": "RDG", "ROAD": "RD",
    "RD": "RD", "ROUTE": "RTE", "RTE": "RTE", "ROW": "ROW", "RUN": "RUN",
    "SLIP": "SLIP", "SQUARE": "SQ", "SQ": "SQ", "STREET": "ST", "ST": "ST",
    "STR": "ST", "STRT": "ST", "TERRACE": "TER", "TER": "TER", "TERR": "TER",
    "TRAIL": "TRL", "TRL": "TRL", "TURNPIKE": "TPKE", "TPKE": "TPKE",
    "VALLEY": "VLY", "VIEW": "VW", "VILLAGE": "VLG", "VISTA": "VIS",
    "WALK": "WALK", "WAY": "WAY", "WY": "WAY",
}

DIRECTIONS = {
    "NORTH": "N", "N": "N", "SOUTH": "S", "S": "S", "EAST": "E", "E": "E",
    "WEST": "W", "W": "W", "NORTHEAST": "NE", "NE": "NE", "NORTHWEST": "NW",
    "NW": "NW", "SOUTHEAST": "SE", "SE": "SE", "SOUTHWEST": "SW", "SW": "SW",
}

WORD_ORDINALS = {
    "FIRST": "1", "SECOND": "2", "THIRD": "3", "FOURTH": "4", "FIFTH": "5",
    "SIXTH": "6", "SEVENTH": "7", "EIGHTH": "8", "NINTH": "9", "TENTH": "10",
    "ELEVENTH": "11", "TWELFTH": "12",
}

# Prefix words that are not directions or suffixes but have short forms.
OTHER_WORDS = {"SAINT": "ST", "MOUNT": "MT", "FORT": "FT"}

UNIT_RE = re.compile(
    r"\s*(?:,\s*)?(?:#|\b(?:APT|APARTMENT|UNIT|STE|SUITE|FL|FLOOR|RM|ROOM|BSMT|PH)\b\.?)\s*([A-Z0-9-]+)?\s*$"
)
ORDINAL_RE = re.compile(r"^(\d+)(ST|ND|RD|TH)$")
NON_ALNUM_RE = re.compile(r"[^A-Z0-9 \-]")


def _clean(text: str | None) -> str:
    if text is None:
        return ""
    s = str(text).upper().strip()
    if s in {"NAN", "NONE", "NULL"}:
        return ""
    s = s.replace(".", "").replace(",", " ").replace("'", "")
    s = NON_ALNUM_RE.sub(" ", s)
    return re.sub(r"\s+", " ", s).strip()


def street_key(street: str | None) -> str:
    """Normalize a street name (with directions and suffix) to a match key."""
    tokens = _clean(street).replace("-", " ").split()
    out: list[str] = []
    last = len(tokens) - 1
    for i, tok in enumerate(tokens):
        m = ORDINAL_RE.match(tok)
        if m:
            tok = m.group(1)
        elif tok in WORD_ORDINALS:
            tok = WORD_ORDINALS[tok]
        elif tok in DIRECTIONS and (i == 0 or i == last or len(tokens) <= 2):
            # Only at the start or end: "NORTH" inside "NORTH STAR LN"
            # stays a word unless it is the first token.
            tok = DIRECTIONS[tok]
        elif tok in SUFFIXES and i == last and i > 0:
            tok = SUFFIXES[tok]
        elif tok in SUFFIXES and i == last - 1 and i > 0 and tokens[last] in DIRECTIONS:
            tok = SUFFIXES[tok]  # "MAIN STREET WEST"
        elif tok in OTHER_WORDS and i < last:
            tok = OTHER_WORDS[tok]
        out.append(tok)
    return " ".join(out)


def street_base(key: str) -> str:
    """Street key without a final suffix (used to detect a missing suffix)."""
    toks = key.split()
    if len(toks) > 1 and toks[-1] in SUFFIXES.values():
        toks = toks[:-1]
    return " ".join(toks)


def house_key(num: str | None) -> str:
    s = _clean(num).replace(" ", "")
    # "123A" stays "123A"; Queens style "37-15" stays "37-15".
    s = re.sub(r"^0+(?=\d)", "", s)
    return s


# Letters that look like digits in a ZIP code ("1220O", "l2207", "1206S").
_ZIP_LOOKALIKE = str.maketrans({"O": "0", "o": "0", "I": "1", "l": "1", "S": "5", "s": "5"})
_ZIP_LOOKALIKE_RE = re.compile(r"[0-9OoIlSs]{5}")


def _zip_text(z: str | None) -> str:
    """The ZIP part of the value: no +4, no words ("NY 12207" -> "12207")."""
    head = str(z or "").split("-")[0].split(".")[0]
    return "".join(t for t in re.split(r"[^0-9A-Za-z]+", head) if t and not t.isalpha())


def _zip_from_lookalike(text: str) -> str:
    """'1220O' -> '12200' if the text is 5 characters of digits and look-alike letters."""
    if _ZIP_LOOKALIKE_RE.fullmatch(text) and sum(ch.isdigit() for ch in text) >= 3:
        return text.translate(_ZIP_LOOKALIKE)
    return ""


def zip_key(z: str | None) -> str:
    s = _zip_text(z)
    if re.search(r"[A-Za-z]", s):
        # A letter in the number. Read a look-alike letter as its digit. Do not
        # delete the letter: "1220O" would become "1220" and then "01220".
        s = _zip_from_lookalike(s)
    if not s:
        return ""
    if len(s) == 9:
        s = s[:5]
    if 3 <= len(s) < 5:
        s = s.zfill(5)  # Excel dropped the leading zero (06390 Fishers Island)
    return s[:5] if len(s) >= 5 else ""


def zip_note(z: str | None) -> str:
    """Text for the reason column when a letter in the ZIP was read as a digit."""
    s = _zip_text(z)
    if re.search(r"[A-Za-z]", s) and _zip_from_lookalike(s):
        return f"ZIP '{s}' read as {zip_key(z)}"
    return ""


def city_key(c: str | None) -> str:
    s = _clean(c)
    toks = [OTHER_WORDS.get(t, t) if t in ("SAINT", "MOUNT", "FORT") else t for t in s.split()]
    return " ".join(toks)


@dataclass
class Address:
    house: str = ""
    street: str = ""       # street text as typed (cleaned)
    unit: str = ""
    city: str = ""
    zip: str = ""
    state: str = ""
    notes: list[str] = field(default_factory=list)

    @property
    def street_key(self) -> str:
        return street_key(self.street)

    @property
    def house_key(self) -> str:
        return house_key(self.house)

    @property
    def zip_key(self) -> str:
        return zip_key(self.zip)

    @property
    def city_key(self) -> str:
        return city_key(self.city)


def split_unit(street_line: str) -> tuple[str, str]:
    s = _clean(street_line)
    m = UNIT_RE.search(s)
    if m and m.start() > 0:
        return s[: m.start()].strip(), (m.group(1) or "").strip()
    return s, ""


def from_parts(house=None, street=None, unit=None, city=None, zip=None, state=None) -> Address:
    """Build an Address from split columns.

    When the house column is empty but the street column starts with a
    number, the number is moved to the house field.
    """
    a = Address(house=_clean(house), city=_clean(city), zip=str(zip or "").strip(),
                state=_clean(state), unit=_clean(unit))
    st, unit_from_street = split_unit(street or "")
    if unit_from_street and not a.unit:
        a.unit = unit_from_street
    if not a.house:
        m = re.match(r"^(\d+[A-Z]?(?:-\d+[A-Z]?)?)\s+(.+)$", st)
        if m:
            a.house, st = m.group(1), m.group(2)
            a.notes.append("house number taken from street column")
    a.street = st
    return a


_US_MAP = {
    "AddressNumber": "house", "AddressNumberPrefix": "house", "AddressNumberSuffix": "house",
    "StreetNamePreDirectional": "street", "StreetNamePreModifier": "street",
    "StreetNamePreType": "street", "StreetName": "street", "StreetNamePostType": "street",
    "StreetNamePostDirectional": "street", "StreetNamePostModifier": "street",
    "OccupancyIdentifier": "unit", "SubaddressIdentifier": "unit",
    "PlaceName": "city", "StateName": "state", "ZipCode": "zip",
}


def parse_full(text: str | None) -> Address:
    """Parse a one-line address ("123 Main St Apt 2, Albany NY 12207")."""
    raw = str(text or "").strip()
    if not raw or raw.upper() in {"NAN", "NONE"}:
        return Address()
    parts: dict[str, list[str]] = {}
    try:
        tagged, _ = usaddress.tag(raw)
        for label, value in tagged.items():
            dest = _US_MAP.get(label)
            if dest:
                parts.setdefault(dest, []).append(value)
    except usaddress.RepeatedLabelError as e:
        for value, label in e.parsed_string:
            dest = _US_MAP.get(label)
            if dest:
                parts.setdefault(dest, []).append(value)
    a = from_parts(
        house=" ".join(parts.get("house", [])).replace(" ", ""),
        street=" ".join(parts.get("street", [])),
        unit=" ".join(parts.get("unit", [])),
        city=" ".join(parts.get("city", [])),
        zip=" ".join(parts.get("zip", [])),
        state=" ".join(parts.get("state", [])),
    )
    # usaddress sometimes leaves a 5-digit ZIP inside the city text.
    if not a.zip:
        m = re.search(r"\b(\d{5})(?:-\d{4})?\s*$", raw)
        if m:
            a.zip = m.group(1)
    return a


def one_line(house: str, street: str, unit: str, city: str, zip_: str, state: str = "NY") -> str:
    line = f"{house} {street}".strip()
    if unit:
        line += f" UNIT {unit}"
    tail = ", ".join(x for x in [city, f"{state} {zip_}".strip()] if x)
    return f"{line}, {tail}" if tail else line
