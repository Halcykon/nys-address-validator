"""USPS tables for the output address (USPS Publication 28 style).

USPS_CITY_SPELLING: see usps_city().

ny_zip_cities.json: for each New York ZIP code, the city names that USPS
accepts (the first is the USPS preferred name). From a copy of the USPS city
list (zipcodes package, December 2026). See town_problem().

ny_zip_places.json: for each New York ZIP code, the town, village and hamlet
names of its addresses in the NYS Address Points file that USPS does not list
for the ZIP ("CHEEKTOWAGA", "BRIGHTON"). Made with
developer/dev/make_zip_places.py (December 2026). See city_change().

NYC_POSTAL_CITY: the USPS city name for each New York City ZIP code. NYC PAD
has the borough, but USPS does not use "MANHATTAN" or "QUEENS": Manhattan is
"NEW YORK", and Queens ZIPs use the post office name ("JAMAICA", "FLUSHING",
"ASTORIA"). Made in December 2026 from the ZipName column of the NYS Address
Points file and checked against a copy of the USPS city list (they agree for
every ZIP that both have). ZIP 10000, which PAD uses in Central Park, is not a
USPS ZIP and is not in the table.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

# City names that the NYS Address Points file writes as one word where USPS
# writes two ("LEROY" -> "LE ROY"), for the ZIP codes where this was found.
USPS_CITY_SPELLING = {
    ("12912", "AUSABLE FORKS"): "AU SABLE FORKS",
    ("13052", "DERUYTER"): "DE RUYTER",
    ("13084", "LAFAYETTE"): "LA FAYETTE",
    ("13101", "MCGRAW"): "MC GRAW",
    ("13656", "LAFARGEVILLE"): "LA FARGEVILLE",
    ("13801", "MCDONOUGH"): "MC DONOUGH",
    ("14085", "LAKEVIEW"): "LAKE VIEW",
    ("14482", "LEROY"): "LE ROY",
}


def usps_city(city: str, zip_: str) -> str:
    """The city in USPS form: capital letters, the USPS spelling."""
    c = " ".join(str(city or "").upper().split())
    return USPS_CITY_SPELLING.get((str(zip_ or "").strip(), c), c)


NYC_POSTAL_CITY = {
    "10001": "NEW YORK", "10002": "NEW YORK", "10003": "NEW YORK", "10004": "NEW YORK",
    "10005": "NEW YORK", "10006": "NEW YORK", "10007": "NEW YORK", "10009": "NEW YORK",
    "10010": "NEW YORK", "10011": "NEW YORK", "10012": "NEW YORK", "10013": "NEW YORK",
    "10014": "NEW YORK", "10016": "NEW YORK", "10017": "NEW YORK", "10018": "NEW YORK",
    "10019": "NEW YORK", "10020": "NEW YORK", "10021": "NEW YORK", "10022": "NEW YORK",
    "10023": "NEW YORK", "10024": "NEW YORK", "10025": "NEW YORK", "10026": "NEW YORK",
    "10027": "NEW YORK", "10028": "NEW YORK", "10029": "NEW YORK", "10030": "NEW YORK",
    "10031": "NEW YORK", "10032": "NEW YORK", "10033": "NEW YORK", "10034": "NEW YORK",
    "10035": "NEW YORK", "10036": "NEW YORK", "10037": "NEW YORK", "10038": "NEW YORK",
    "10039": "NEW YORK", "10040": "NEW YORK", "10041": "NEW YORK", "10044": "NEW YORK",
    "10045": "NEW YORK", "10048": "NEW YORK", "10055": "NEW YORK", "10065": "NEW YORK",
    "10069": "NEW YORK", "10075": "NEW YORK", "10080": "NEW YORK", "10103": "NEW YORK",
    "10105": "NEW YORK", "10106": "NEW YORK", "10107": "NEW YORK", "10110": "NEW YORK",
    "10111": "NEW YORK", "10112": "NEW YORK", "10115": "NEW YORK", "10118": "NEW YORK",
    "10119": "NEW YORK", "10120": "NEW YORK", "10121": "NEW YORK", "10122": "NEW YORK",
    "10123": "NEW YORK", "10128": "NEW YORK", "10151": "NEW YORK", "10152": "NEW YORK",
    "10153": "NEW YORK", "10154": "NEW YORK", "10155": "NEW YORK", "10158": "NEW YORK",
    "10162": "NEW YORK", "10165": "NEW YORK", "10167": "NEW YORK", "10168": "NEW YORK",
    "10169": "NEW YORK", "10170": "NEW YORK", "10171": "NEW YORK", "10172": "NEW YORK",
    "10173": "NEW YORK", "10174": "NEW YORK", "10175": "NEW YORK", "10176": "NEW YORK",
    "10177": "NEW YORK", "10178": "NEW YORK", "10271": "NEW YORK", "10275": "NEW YORK",
    "10278": "NEW YORK", "10279": "NEW YORK", "10280": "NEW YORK", "10281": "NEW YORK",
    "10282": "NEW YORK", "10301": "STATEN ISLAND", "10302": "STATEN ISLAND",
    "10303": "STATEN ISLAND", "10304": "STATEN ISLAND", "10305": "STATEN ISLAND",
    "10306": "STATEN ISLAND", "10307": "STATEN ISLAND", "10308": "STATEN ISLAND",
    "10309": "STATEN ISLAND", "10310": "STATEN ISLAND", "10312": "STATEN ISLAND",
    "10314": "STATEN ISLAND", "10451": "BRONX", "10452": "BRONX", "10453": "BRONX",
    "10454": "BRONX", "10455": "BRONX", "10456": "BRONX", "10457": "BRONX", "10458": "BRONX",
    "10459": "BRONX", "10460": "BRONX", "10461": "BRONX", "10462": "BRONX", "10463": "BRONX",
    "10464": "BRONX", "10465": "BRONX", "10466": "BRONX", "10467": "BRONX", "10468": "BRONX",
    "10469": "BRONX", "10470": "BRONX", "10471": "BRONX", "10472": "BRONX", "10473": "BRONX",
    "10474": "BRONX", "10475": "BRONX", "10803": "PELHAM", "11001": "FLORAL PARK",
    "11004": "GLEN OAKS", "11005": "FLORAL PARK", "11021": "GREAT NECK", "11040": "NEW HYDE PARK",
    "11101": "LONG ISLAND CITY", "11102": "ASTORIA", "11103": "ASTORIA", "11104": "SUNNYSIDE",
    "11105": "ASTORIA", "11106": "ASTORIA", "11109": "LONG ISLAND CITY", "11201": "BROOKLYN",
    "11203": "BROOKLYN", "11204": "BROOKLYN", "11205": "BROOKLYN", "11206": "BROOKLYN",
    "11207": "BROOKLYN", "11208": "BROOKLYN", "11209": "BROOKLYN", "11210": "BROOKLYN",
    "11211": "BROOKLYN", "11212": "BROOKLYN", "11213": "BROOKLYN", "11214": "BROOKLYN",
    "11215": "BROOKLYN", "11216": "BROOKLYN", "11217": "BROOKLYN", "11218": "BROOKLYN",
    "11219": "BROOKLYN", "11220": "BROOKLYN", "11221": "BROOKLYN", "11222": "BROOKLYN",
    "11223": "BROOKLYN", "11224": "BROOKLYN", "11225": "BROOKLYN", "11226": "BROOKLYN",
    "11228": "BROOKLYN", "11229": "BROOKLYN", "11230": "BROOKLYN", "11231": "BROOKLYN",
    "11232": "BROOKLYN", "11233": "BROOKLYN", "11234": "BROOKLYN", "11235": "BROOKLYN",
    "11236": "BROOKLYN", "11237": "BROOKLYN", "11238": "BROOKLYN", "11239": "BROOKLYN",
    "11241": "BROOKLYN", "11249": "BROOKLYN", "11251": "BROOKLYN", "11354": "FLUSHING",
    "11355": "FLUSHING", "11356": "COLLEGE POINT", "11357": "WHITESTONE", "11358": "FLUSHING",
    "11359": "BAYSIDE", "11360": "BAYSIDE", "11361": "BAYSIDE", "11362": "LITTLE NECK",
    "11363": "LITTLE NECK", "11364": "OAKLAND GARDENS", "11365": "FRESH MEADOWS",
    "11366": "FRESH MEADOWS", "11367": "FLUSHING", "11368": "CORONA", "11369": "EAST ELMHURST",
    "11370": "EAST ELMHURST", "11371": "FLUSHING", "11372": "JACKSON HEIGHTS", "11373": "ELMHURST",
    "11374": "REGO PARK", "11375": "FOREST HILLS", "11377": "WOODSIDE", "11378": "MASPETH",
    "11379": "MIDDLE VILLAGE", "11385": "RIDGEWOOD", "11411": "CAMBRIA HEIGHTS",
    "11412": "SAINT ALBANS", "11413": "SPRINGFIELD GARDENS", "11414": "HOWARD BEACH",
    "11415": "KEW GARDENS", "11416": "OZONE PARK", "11417": "OZONE PARK", "11418": "RICHMOND HILL",
    "11419": "SOUTH RICHMOND HILL", "11420": "SOUTH OZONE PARK", "11421": "WOODHAVEN",
    "11422": "ROSEDALE", "11423": "HOLLIS", "11426": "BELLEROSE", "11427": "QUEENS VILLAGE",
    "11428": "QUEENS VILLAGE", "11429": "QUEENS VILLAGE", "11430": "JAMAICA", "11432": "JAMAICA",
    "11433": "JAMAICA", "11434": "JAMAICA", "11435": "JAMAICA", "11436": "JAMAICA",
    "11691": "FAR ROCKAWAY", "11692": "ARVERNE", "11693": "FAR ROCKAWAY", "11694": "ROCKAWAY PARK",
    "11695": "FAR ROCKAWAY", "11697": "BREEZY POINT",
}


@lru_cache(maxsize=1)
def _zip_places() -> dict[str, list[str]]:
    return json.loads((Path(__file__).with_name("ny_zip_places.json")).read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def _zip_cities() -> dict[str, list[str]]:
    return json.loads((Path(__file__).with_name("ny_zip_cities.json")).read_text(encoding="utf-8"))


def town_problem(city: str, zip_: str) -> str:
    """Text for the reason column if USPS does not use this town for this ZIP
    ('POMONA', '10931' -> "town POMONA is not a USPS town for ZIP 10931 (USPS: HILLBURN)").
    Empty if the town is good, or if the ZIP is not in the list.
    Frank, 2026-12-22: such rows go to 2 CHECK BEFORE MAILING, because the
    NYS data can have the town or the ZIP wrong."""
    names = _zip_cities().get(str(zip_ or "").strip())
    c = usps_city(city, zip_)
    if not names or not c or c in names:
        return ""
    return f"town {c} is not a USPS town for ZIP {zip_} (USPS: {names[0]})"


# Names that mean "New York City" or one of its boroughs. Written with a New
# York City ZIP, they are the same place as the USPS city of that ZIP
# ("QUEENS" with 11432 is JAMAICA), not a different place.
NYC_NAMES = {"NEW YORK", "NEW YORK CITY", "NYC", "NY", "MANHATTAN", "BROOKLYN", "BRONX",
             "THE BRONX", "QUEENS", "STATEN ISLAND", "RICHMOND", "KINGS"} | set(NYC_POSTAL_CITY.values())

# Kinds of city change (see city_change).
CITY_SAME, CITY_ADDED, CITY_OTHER_NAME, CITY_TYPO, CITY_OTHER_PLACE = (
    "", "added", "other name", "typo", "other place")


def city_change(typed: str, out_city: str, zip_: str) -> tuple[str, str]:
    """Compare the city in the input file with the city of the output address.

    Returns (kind, text for the reason column):
    - CITY_SAME: the same city, maybe in other capitals, spaces or short
      forms ("Mt Vernon" for MOUNT VERNON, "Leroy" for LE ROY). Text is empty.
    - CITY_ADDED: the input has no city.
    - CITY_OTHER_NAME: another name of the same place: a name that USPS
      accepts for the ZIP, a borough name in New York City ("QUEENS"), or a
      town, village or hamlet in the ZIP ("CHEEKTOWAGA" for BUFFALO).
    - CITY_TYPO: a spelling error ("ALBNY").
    - CITY_OTHER_PLACE: a different place from the city of the ZIP
      ("BUFFALO" with 12207). The city or the ZIP can be wrong.
    """
    from rapidfuzz import fuzz

    from .normalize import city_key

    out = usps_city(out_city, zip_)
    if not out:
        return CITY_SAME, ""
    t, o = city_key(typed), city_key(out)
    if not t:
        return CITY_ADDED, f"city added: {out}"
    if t == o or t.replace(" ", "") == o.replace(" ", ""):
        return CITY_SAME, ""
    shown = " ".join(str(typed).upper().split())
    names = {city_key(n) for n in _zip_cities().get(str(zip_ or "").strip(), [])}
    if t in names or (zip_ in NYC_POSTAL_CITY and t in {city_key(n) for n in NYC_NAMES}):
        return CITY_OTHER_NAME, f"city '{shown}' -> '{out}' (same place, USPS name)"
    if t in {city_key(n) for n in _zip_places().get(str(zip_ or "").strip(), [])}:
        return CITY_OTHER_NAME, f"city '{shown}' -> '{out}' (town in this ZIP, USPS name)"
    if fuzz.ratio(t, o) >= 80:
        return CITY_TYPO, f"city '{shown}' -> '{out}' (spelling)"
    return CITY_OTHER_PLACE, f"city '{shown}' is not the city of ZIP {zip_} ({out}): the city or the ZIP can be wrong"
