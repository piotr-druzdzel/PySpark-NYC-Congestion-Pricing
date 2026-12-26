"""The cleaning step."""

import json
from datetime import datetime
from pathlib import Path

import pyarrow as pa
import pytest
from pyspark.sql import SparkSession

from conftest import Trip, write_apps, write_yellow
from congestion import silver

GOOD = Trip()
BROKEN_APPS = {
    "missing value": Trip(from_zone=None),
    "dated in another month": Trip(start=datetime(2025, 4, 1, 0, 0)),
    "zone unknown or outside of the city": Trip(to_zone=265),
    "shorter than one minute": Trip(seconds=59),
    "longer than four hours": Trip(seconds=4 * 3600 + 1, miles=30),
    "shorter than 0.1 miles": Trip(miles=0.09),
    "speed below 0.5 or above 80 mph": Trip(miles=14, seconds=600),
}


def test_every_broken_trip_is_counted_under_its_rule(spark: SparkSession, tmp_path: Path) -> None:
    file = write_apps(tmp_path, "2025-03", [GOOD, *BROKEN_APPS.values(), GOOD])
    trips, counter = silver.clean(spark.read.parquet(str(file)), "apps", "2025-03")
    assert trips.count() == 2
    assert counter.get == {"all trips": 9, "refund or cancelled": 0, **dict.fromkeys(BROKEN_APPS, 1)}


def test_a_trip_that_breaks_several_rules_counts_once(spark: SparkSession, tmp_path: Path) -> None:
    file = write_yellow(tmp_path, "2025-03", [Trip(total=-12.5, seconds=0, miles=0, to_zone=264)])
    trips, counter = silver.clean(spark.read.parquet(str(file)), "yellow", "2025-03")
    assert trips.count() == 0
    assert {name: n for name, n in counter.get.items() if n} == {"all trips": 1, "refund or cancelled": 1}


def test_limits_belong_to_the_good_trips(spark: SparkSession, tmp_path: Path) -> None:
    limits = [
        Trip(seconds=60, miles=0.5),
        Trip(seconds=4 * 3600, miles=2),  # 0.5 mph
        Trip(seconds=3600, miles=80),
        Trip(miles=0.1),
        Trip(to_zone=263),
    ]
    file = write_apps(tmp_path, "2025-03", limits)
    trips, _ = silver.clean(spark.read.parquet(str(file)), "apps", "2025-03")
    assert trips.count() == len(limits)


def test_old_and_new_files_and_both_sources_give_the_same_table(spark: SparkSession, tmp_path: Path) -> None:
    files = {
        "2023-03": write_apps(tmp_path, "2023-03", [Trip(start=datetime(2023, 3, 4, 8))], zone_type=pa.int64()),
        "2025-03": write_apps(tmp_path, "2025-03", [Trip(charge=1.5)]),
    }
    old, new = (silver.clean(spark.read.parquet(str(f)), "apps", m)[0] for m, f in files.items())
    yellow = silver.clean(spark.read.parquet(str(write_yellow(tmp_path, "2025-03", [GOOD]))), "yellow", "2025-03")[0]
    assert old.dtypes == new.dtypes == yellow.dtypes
    found = [(row["company"], row["charge"]) for frame in (old, new, yellow) for row in frame.collect()]
    assert found == [("uber", 0), ("uber", 1.5), ("yellow", 0)]


def test_the_clock_is_never_shifted(spark: SparkSession, tmp_path: Path) -> None:
    """Half past two on 9 March 2025 does not exist in New York, and midnight must stay on its day."""
    starts = [datetime(2025, 3, 9, 2, 30), datetime(2025, 3, 8, 0, 0), datetime(2025, 3, 7, 23, 59)]
    file = write_apps(tmp_path, "2025-03", [Trip(start=start) for start in starts])
    trips, _ = silver.clean(spark.read.parquet(str(file)), "apps", "2025-03")
    found = [(r["day"], r["hour"], r["weekend"]) for r in trips.collect()]
    assert found == [(s.date(), s.hour, s.weekday() >= 5) for s in starts]


def test_only_new_or_changed_months_are_done(spark: SparkSession, tmp_path: Path) -> None:
    raw, target = tmp_path / "raw", tmp_path / "silver"
    write_apps(raw, "2025-03", [GOOD, BROKEN_APPS["shorter than 0.1 miles"]])
    assert silver.build_month(spark, raw, target, "apps", "2025-03")
    assert not silver.build_month(spark, raw, target, "apps", "2025-03")

    write_apps(raw, "2025-03", [Trip(miles=1 + i / 100) for i in range(500)])  # the city has corrected the file
    assert silver.build_month(spark, raw, target, "apps", "2025-03")
    assert spark.read.parquet(str(target / "source=apps/month=2025-03")).count() == 500
    assert json.loads((target / "quality/apps-2025-03.json").read_text())["all trips"] == 500


def test_a_month_that_was_cut_off_is_done_again(spark: SparkSession, tmp_path: Path) -> None:
    raw, target = tmp_path / "raw", tmp_path / "silver"
    write_apps(raw, "2025-03", [GOOD])
    silver.build_month(spark, raw, target, "apps", "2025-03")
    (target / "source=apps/month=2025-03/_SUCCESS").unlink()
    assert silver.build_month(spark, raw, target, "apps", "2025-03")


def test_an_unknown_source_is_an_error() -> None:
    with pytest.raises(KeyError):
        silver.raw_file(Path(), "green", "2025-03")
