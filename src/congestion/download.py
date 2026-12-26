"""The raw data: monthly trip files of the city, its map of the taxi zones, and the MTA's counts of vehicles.

Files that are there already are kept, so an interrupted download simply continues. A file gets its name only when it
has arrived completely.
"""

import shutil
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from pathlib import Path

import certifi

from congestion import settings, silver

CITY = "https://d37ci6vzurychx.cloudfront.net/"
ZONE_FILES = ("taxi_zones.zip", "taxi_zone_lookup.csv")

#: Vehicles entering the charged area, counted by the MTA's cameras; one row per month and kind of vehicle.
ENTRIES = "https://data.ny.gov/resource/t6yz-b64h.csv?" + urllib.parse.urlencode(
    {
        "$select": "date_trunc_ym(toll_date) as month, vehicle_class, sum(crz_entries) as entries, "
        "count(distinct toll_date) as days",
        "$group": "month, vehicle_class",
        "$order": "month, vehicle_class",
        "$limit": 5000,
    }
)

TRIES = 4


def wanted() -> dict[str, str]:
    """File name and address of everything that is needed."""
    trips = [silver.raw_file(Path(), s, m).name for s in settings.SOURCES for m in settings.months()]
    files = {name: f"{CITY}trip-data/{name}" for name in trips}
    files |= {name: f"{CITY}misc/{name}" for name in ZONE_FILES}
    return files | {"entries.csv": ENTRIES}


def fetch(address: str, target: Path, wait: Callable[[float], None] = time.sleep) -> None:
    """One file, with a second, third and fourth try after a break. A short file is an error, not a result."""
    part = target.with_name(target.name + ".part")
    trusted = ssl.create_default_context(cafile=certifi.where())
    for attempt in range(1, TRIES + 1):
        try:
            with urllib.request.urlopen(address, timeout=60, context=trusted) as answer, part.open("wb") as file:
                shutil.copyfileobj(answer, file, length=1 << 20)
                expected = answer.headers.get("Content-Length")
            if expected is None or part.stat().st_size == int(expected):
                part.replace(target)
                return
            problem = f"{part.stat().st_size} of {expected} bytes"
        except urllib.error.HTTPError as error:
            if error.code in (403, 404):
                raise  # the city has not published this month yet
            problem = str(error)
        except OSError as error:
            problem = str(error)
        if attempt < TRIES:
            wait(5 * attempt**2)
    part.unlink(missing_ok=True)
    message = f"{target.name} did not arrive after {TRIES} tries: {problem}"
    raise ConnectionError(message)


def run(raw: Path, say: Callable[[str], None] = print) -> int:
    """Download what is missing, one file after the other. Returns the number of new files."""
    raw.mkdir(parents=True, exist_ok=True)
    missing = {name: address for name, address in wanted().items() if not (raw / name).exists()}
    for number, (name, address) in enumerate(missing.items(), start=1):
        say(f"{number} of {len(missing)}: {name}")
        fetch(address, raw / name)
    return len(missing)
