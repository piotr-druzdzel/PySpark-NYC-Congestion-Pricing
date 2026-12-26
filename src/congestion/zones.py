"""The 263 taxi zones of New York, and what each of them means for the question.

The trip records name zones, not streets, and nothing in them says which zones belong to the Congestion Relief Zone.
But the trips tell: a trip that starts and ends in the same zone pays the charge if that zone is
inside. ``reference/zones.csv`` keeps the answer; :mod:`congestion.zone_table` made it.
"""

import csv
from dataclasses import dataclass
from importlib import resources

CHARGED, EDGE, AIRPORT, FREE = "charged", "edge", "airport", "free"

#: Newark, JFK, LaGuardia. Their trips depend on the building sites at the terminals more than on the city's traffic.
AIRPORTS = frozenset({1, 132, 138})


@dataclass(frozen=True)
class Zone:
    """One taxi zone.

    ``miles`` is the shortest distance from its border to the charged area. ``part`` numbers the 16 parts into which the
    rest of the city is cut, with a similar number of trips starting in each; it is 0 for zones that belong to none.
    """

    number: int
    borough: str
    name: str
    kind: str
    miles: float
    part: int


def classify(number: int, share_paid: float) -> str:
    """The kind of a zone from the share of its inner trips that paid the charge.

    More than 90 % of the trips pay inside the area and at most 3 % well outside; zones cut by 60th Street lie between.
    The limit is lower than 90 % because of Battery Park, the southern tip of the area, with only a few such trips.
    """
    if number in AIRPORTS:
        return AIRPORT
    if share_paid >= 0.75:
        return CHARGED
    return EDGE if share_paid >= 0.1 else FREE


def reference(name: str) -> str:
    """The text of a file that comes with the package."""
    return resources.files("congestion").joinpath("reference", name).read_text(encoding="utf-8")


def load() -> list[Zone]:
    """All zones, from the table that comes with the package."""
    rows = csv.DictReader(reference("zones.csv").splitlines())
    return [Zone(int(r["zone"]), r["borough"], r["name"], r["kind"], float(r["miles"]), int(r["part"])) for r in rows]
