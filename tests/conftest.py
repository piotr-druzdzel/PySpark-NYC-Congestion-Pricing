"""A small invented city for the tests: raw files like those of New York, with an effect that is known."""

import math
import random
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from pyspark.sql import SparkSession

from congestion import session, settings, silver, zones

#: Only one calendar month, which is enough for every step and keeps the tests fast.
MARCHES = ["2023-03", "2024-03", "2025-03", "2026-03"]


@pytest.fixture(scope="session")
def spark() -> Iterator[SparkSession]:
    running = session.start(cores="2", memory="2g")
    running.conf.set("spark.sql.shuffle.partitions", "4")
    yield running
    running.stop()


@dataclass
class Trip:
    """A trip as somebody would describe it; the methods write it down like the city does."""

    start: datetime = datetime(2025, 3, 4, 8, 30)
    seconds: float = 600
    miles: float = 2.0
    from_zone: int | None = 100
    to_zone: int | None = 186
    company: str = "HV0003"
    total: float = 20.0
    charge: float = 0.0


def write_apps(folder: Path, month: str, trips: list[Trip], *, zone_type: pa.DataType | None = None) -> Path:
    """A file of the app companies. The column with the charge exists from 2025 on, and once the type of zones changed."""
    columns = {
        "hvfhs_license_num": pa.array([t.company for t in trips], pa.string()),
        "pickup_datetime": pa.array([t.start for t in trips], pa.timestamp("us")),
        "PULocationID": pa.array([t.from_zone for t in trips], zone_type or pa.int32()),
        "DOLocationID": pa.array([t.to_zone for t in trips], zone_type or pa.int32()),
        "trip_miles": pa.array([t.miles for t in trips], pa.float64()),
        "trip_time": pa.array([int(t.seconds) for t in trips], pa.int64()),
    }
    if month >= "2025":
        columns["cbd_congestion_fee"] = pa.array([t.charge for t in trips], pa.float64())
    return save(columns, silver.raw_file(folder, "apps", month))


def write_yellow(folder: Path, month: str, trips: list[Trip]) -> Path:
    """A file of the yellow taxis, which has the end of a trip instead of its duration."""
    columns = {
        "tpep_pickup_datetime": pa.array([t.start for t in trips], pa.timestamp("us")),
        "tpep_dropoff_datetime": pa.array([t.start + timedelta(seconds=t.seconds) for t in trips], pa.timestamp("us")),
        "PULocationID": pa.array([t.from_zone for t in trips], pa.int32()),
        "DOLocationID": pa.array([t.to_zone for t in trips], pa.int32()),
        "trip_distance": pa.array([t.miles for t in trips], pa.float64()),
        "total_amount": pa.array([t.total for t in trips], pa.float64()),
    }
    if month >= "2025":
        columns["cbd_congestion_fee"] = pa.array([t.charge for t in trips], pa.float64())
    return save(columns, silver.raw_file(folder, "yellow", month))


def save(columns: dict[str, pa.Array], path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.table(columns), path)
    return path


#: Time per mile against 2024, by year: (in the charged area, everywhere else).
TRUTH = {"2023": (1.0, 1.0), "2024": (1.0, 1.0), "2025": (1.02 / 1.10, 1.02), "2026": (1.05, 1.0)}


def routes() -> list[tuple[int, int]]:
    """Three routes inside the charged area and one within each of the 16 other parts of the city."""
    first: dict[int, int] = {}
    for zone in zones.load():
        if zone.part:
            first.setdefault(zone.part, zone.number)
    return [(100, 186), (234, 100), (79, 79), *((z, z) for z in first.values())]


@pytest.fixture(scope="session")
def city(tmp_path_factory: pytest.TempPathFactory) -> settings.Folders:
    """Four months of trips. Every route has its own speed, the hour matters, and every trip differs a little."""
    folders = settings.Folders(tmp_path_factory.mktemp("city"))
    chance = random.Random(2025)
    kind = {zone.number: zone.kind for zone in zones.load()}
    for month in MARCHES:
        inside, elsewhere = TRUTH[month[:4]]
        trips = []
        for number, (a, b) in enumerate(routes()):
            for hour, rush in ((8, 1.3), (17, 1.5), (23, 0.8)):
                for company in ("HV0003", "HV0005"):
                    for _ in range(40):
                        miles = chance.uniform(0.8, 3)
                        change = inside if kind[a] == zones.CHARGED else elsewhere
                        pace = (240 + 15 * number) * rush * change * math.exp(chance.gauss(0, 0.05))
                        day = datetime.fromisoformat(f"{month}-01") + timedelta(days=chance.randrange(28))
                        start = day + timedelta(hours=hour, minutes=chance.randrange(60))
                        charge = 1.5 if month >= "2025" and kind[a] == zones.CHARGED else 0.0
                        trips.append(Trip(start, miles * pace, miles, a, b, company, charge=charge))
        write_apps(folders.raw, month, trips, zone_type=pa.int64() if month == "2023-03" else pa.int32())
        write_yellow(folders.raw, month, trips[::7])
    return folders


@pytest.fixture
def only_march(monkeypatch: pytest.MonkeyPatch) -> None:
    """The steps walk over all months of the settings; here these are four."""
    monkeypatch.setattr(settings, "months", lambda: MARCHES)
