"""What is measured, and where the data lie."""

import os
from dataclasses import dataclass
from datetime import date
from pathlib import Path

FIRST_MONTH = "2023-01"
LAST_MONTH = "2026-10"
CHARGE_STARTS = date(2025, 1, 5)

#: Every trip is compared with the same trip in this year, the last one without the charge.
BASE_YEAR = 2024

#: A trip is "far" from the charged area if both of its ends are at least this many miles away from it.
FAR_MILES = 5.0

#: The rest of the city is cut in halves this many times, which makes 16 parts to compare the charged area with.
PARTS_LOG2 = 4

#: The mean of the base year needs at least this many trips of the same kind.
MIN_BASE_TRIPS = 5

SOURCES = ("apps", "yellow")


@dataclass(frozen=True)
class Folders:
    """Raw files, cleaned trips and intermediate tables (large, not in the repository)."""

    data: Path

    @property
    def raw(self) -> Path:
        return self.data / "raw"

    @property
    def silver(self) -> Path:
        return self.data / "silver"

    @property
    def gold(self) -> Path:
        return self.data / "gold"


def folders() -> Folders:
    """``CONGESTION_DATA`` or the folder ``data`` in the working directory."""
    return Folders(Path(os.environ.get("CONGESTION_DATA", "data")))


def months(first: str = FIRST_MONTH, last: str = LAST_MONTH) -> list[str]:
    """All months from first to last as "2023-01", "2023-02" ..."""
    year, month = map(int, first.split("-"))
    result = []
    while (text := f"{year}-{month:02d}") <= last:
        result.append(text)
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return result
