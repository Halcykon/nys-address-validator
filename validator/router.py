"""Decide if an address is inside New York City (borough) or not."""
from __future__ import annotations

from .normalize import Address

# Borough codes used by Geosupport: 1 Manhattan, 2 Bronx, 3 Brooklyn,
# 4 Queens, 5 Staten Island.
BOROUGH_NAMES = {
    "MANHATTAN": 1, "NEW YORK": 1, "NEW YORK CITY": 1, "NYC": 1,
    "BRONX": 2, "THE BRONX": 2,
    "BROOKLYN": 3,
    "QUEENS": 4,
    "STATEN ISLAND": 5,
}

# Postal "city" names used in Queens (USPS uses the neighborhood).
QUEENS_PLACES = {
    "ASTORIA", "LONG ISLAND CITY", "LIC", "FLUSHING", "JAMAICA", "BAYSIDE",
    "FOREST HILLS", "REGO PARK", "ELMHURST", "EAST ELMHURST", "JACKSON HEIGHTS",
    "CORONA", "WOODSIDE", "SUNNYSIDE", "MASPETH", "MIDDLE VILLAGE", "RIDGEWOOD",
    "GLENDALE", "WOODHAVEN", "RICHMOND HILL", "SOUTH RICHMOND HILL", "OZONE PARK",
    "SOUTH OZONE PARK", "HOWARD BEACH", "KEW GARDENS", "FRESH MEADOWS",
    "HOLLIS", "QUEENS VILLAGE", "BELLEROSE", "GLEN OAKS", "FLORAL PARK",
    "LITTLE NECK", "DOUGLASTON", "WHITESTONE", "COLLEGE POINT", "OAKLAND GARDENS",
    "SAINT ALBANS", "ST ALBANS", "SPRINGFIELD GARDENS", "ROSEDALE", "CAMBRIA HEIGHTS",
    "LAURELTON", "FAR ROCKAWAY", "ARVERNE", "ROCKAWAY PARK", "BREEZY POINT",
    "ROCKAWAY BEACH",
}


def _zip_borough(z: str) -> int | None:
    if len(z) != 5 or not z.isdigit():
        return None
    p3, n = z[:3], int(z)
    if p3 in ("100", "101", "102"):
        return 1
    if p3 == "103":
        return 5
    if p3 == "104":
        return 2
    if p3 == "112":
        return 3
    if p3 in ("113", "114", "116"):
        return 4
    if 11101 <= n <= 11120 or n in (11004, 11005):
        return 4
    return None


def borough_for(a: Address) -> int | None:
    """Return the borough code (1-5), or None if not NYC.

    The ZIP decides first. The city name decides when the ZIP is empty or
    not a NYC ZIP (a typo in the ZIP must not send a Brooklyn row upstate).
    """
    b = _zip_borough(a.zip_key)
    if b:
        return b
    c = a.city_key.replace("SAINT ", "ST ")
    if c in BOROUGH_NAMES:
        # "NEW YORK" with a non-NYC ZIP is probably the state name in the
        # city column; do not route it to Manhattan.
        if c in ("NEW YORK", "NYC", "NEW YORK CITY") and a.zip_key and not b:
            return None
        return BOROUGH_NAMES[c]
    if c in QUEENS_PLACES:
        return 4
    return None


BOROUGH_LABEL = {1: "MANHATTAN", 2: "BRONX", 3: "BROOKLYN", 4: "QUEENS", 5: "STATEN ISLAND"}
