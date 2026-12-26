"""The comparison step: a known effect has to come out, in the way that was planned."""

import contextlib
import io
import sys
from pathlib import Path

import duckdb
import pytest
from pyspark.sql import DataFrame, SparkSession

from conftest import MARCHES, TRUTH
from congestion import analysis, gold, settings, silver, zones

sys.path.append(str(Path(__file__).parent.parent / "tools"))
from compare_joins import one_join


@pytest.fixture(scope="module")
def built(spark: SparkSession, city: settings.Folders) -> settings.Folders:
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(settings, "months", lambda: MARCHES)
        for source in settings.SOURCES:
            for month in MARCHES:
                silver.build_month(spark, city.raw, city.silver, source, month)
        gold.build_calendar_month(spark, city.silver, city.gold, 3)
    return city


def zone(number: int) -> zones.Zone:
    return next(z for z in zones.load() if z.number == number)


@pytest.mark.parametrize(
    ("start", "end", "place"),
    [
        (100, 186, "inside"),  # Garment District to Penn Station
        (100, 74, "out of"),  # to East Harlem
        (74, 100, "into"),
        (74, 75, "uptown"),  # East Harlem North to South
        (43, 100, "edge"),  # Central Park reaches to 59th Street
        (138, 100, "airport"),  # LaGuardia
        (22, 55, "far"),  # Bensonhurst to Coney Island
        (255, 256, "near"),  # within Williamsburg, on the other side of the river
        (55, 255, "near"),  # only one end is far away
    ],
)
def test_places(start: int, end: int, place: str) -> None:
    assert gold.place_of(zone(start), zone(end)) == place


def month_rows(spark: SparkSession, folders: settings.Folders) -> list[analysis.Row]:
    routes = spark.read.parquet(str(folders.gold / "routes"))
    return analysis.collected(analysis.month_table(routes, analysis.pairs(spark)), "month", "who", "where")


def test_the_known_effect_comes_out(spark: SparkSession, built: settings.Folders) -> None:
    rows = month_rows(spark, built)
    for who in ("apps", "uber", "lyft"):
        for month, gap in analysis.month_gaps(rows, who=who).items():
            inside, elsewhere = TRUTH[month[:4]]
            assert gap == pytest.approx(100 * (elsewhere / inside - 1), abs=1.0)
    for part in range(1, 17):
        gaps = analysis.month_gaps(rows, where=f"part {part}")
        assert max(map(abs, gaps.values())) < 3


def test_both_summaries_hold_every_trip(spark: SparkSession, built: settings.Folders) -> None:
    trips = gold.read_months(spark, built.silver, MARCHES)
    n, dollars = trips.count(), trips.agg({"charge": "sum"}).collect()[0][0]
    for summary in ("routes", "hours"):
        totals = spark.read.parquet(str(built.gold / summary)).agg({"trips": "sum", "charge": "sum"}).collect()[0]
        assert totals["sum(trips)"] == n
        assert totals["sum(charge)"] == pytest.approx(dollars)


def test_a_second_run_replaces_the_first(spark: SparkSession, built: settings.Folders, only_march: None) -> None:
    before = month_rows(spark, built)
    gold.build_calendar_month(spark, built.silver, built.gold, 3)
    after = month_rows(spark, built)
    assert [r["trips"] for r in before] == [r["trips"] for r in after]


def test_rare_kinds_of_trips_are_not_compared(spark: SparkSession) -> None:
    columns = "company string, from_zone int, to_zone int, weekend boolean, hour int, miles float, seconds int"
    often = [("uber", 1, 1, False, 8, 1.0, 300)] * settings.MIN_BASE_TRIPS
    seldom = [("uber", 2, 2, False, 8, 1.0, 300)] * (settings.MIN_BASE_TRIPS - 1)
    usual = gold.usual(spark.createDataFrame(often + seldom, columns)).collect()
    assert [row["from_zone"] for row in usual] == [1]


def plan(frame: DataFrame) -> str:
    """The plan that Spark has made, as text."""
    text = io.StringIO()
    with contextlib.redirect_stdout(text):
        frame.explain("formatted")
    return text.getvalue()


def test_the_trips_are_neither_shuffled_nor_sorted(spark: SparkSession, built: settings.Folders) -> None:
    """The reason for the twelve joins: the big side stays where it is. Only the usual values travel."""
    spark.conf.set("spark.sql.autoBroadcastJoinThreshold", "-1")  # Spark would broadcast the small tables of a test anyway
    trips = gold.read_months(spark, built.silver, MARCHES)
    joined = gold.compared(trips, gold.usual(trips), gold.places(spark))
    text = plan(joined)
    spark.conf.unset("spark.sql.autoBroadcastJoinThreshold")
    assert "SortMergeJoin" not in text
    assert text.count("BroadcastHashJoin") >= 2
    shuffled = [line for line in text.splitlines() if "Exchange" in line and "Broadcast" not in line and "+-" in line]
    assert len(shuffled) == 1  # the one below the average of the base year


def test_a_trip_counts_once_at_each_of_its_ends(spark: SparkSession) -> None:
    columns = "month string, company string, from_zone smallint, to_zone smallint, matched long, slower double"
    routes = [
        ("2025-03", "uber", 100, 186, 10, 1.0),  # Garment District to Penn Station
        ("2025-03", "lyft", 100, 100, 5, 0.5),  # stays in the Garment District
        ("2025-03", "yellow", 100, 186, 1000, 9.0),  # the map shows the apps only
        ("2025-03", "uber", 100, 74, 1000, 9.0),  # leaves the charged area
    ]
    table = analysis.zone_table(spark.createDataFrame(routes, columns), analysis.pairs(spark))
    assert {row["zone"]: (row["matched"], row["slower"]) for row in table.collect()} == {100: (15, 1.5), 186: (10, 1.0)}


def test_twelve_joins_give_the_same_as_one(
    spark: SparkSession, built: settings.Folders, only_march: None, tmp_path: Path
) -> None:
    one_join(spark, built.silver, tmp_path)
    both = spark.read.parquet(str(tmp_path / "both")).where("by_route = 1")
    keys = [*gold.ROUTE, "trips", "matched"]
    routes = spark.read.parquet(str(built.gold / "routes"))
    assert both.select(keys).exceptAll(routes.select(keys)).isEmpty()
    joined = both.join(routes.withColumnRenamed("slower", "other").select(*gold.ROUTE, "other"), gold.ROUTE)
    worst = joined.selectExpr("max(abs(slower - other))").collect()[0][0]
    assert worst < 1e-9


def test_duckdb_finds_the_same_in_the_raw_files(spark: SparkSession, built: settings.Folders) -> None:
    """A second implementation, written from the description and not from the code."""
    table = zones.load()
    groups = {
        "inside": [z.number for z in table if z.kind == zones.CHARGED],
        "far": [z.number for z in table if z.kind == zones.FREE and z.miles >= settings.FAR_MILES],
    }
    query = f"""
        with trips as (
            select strftime(pickup_datetime, '%Y-%m') as month, hvfhs_license_num as company, PULocationID as a,
                   DOLocationID as b, hour(pickup_datetime) as h, isodow(pickup_datetime) > 5 as weekend,
                   ln(trip_time) - ln(trip_miles) as pace
            from read_parquet('{built.raw}/fhvhv_*.parquet', union_by_name = true)
        ), usual as (
            select company, a, b, h, weekend, avg(pace) as pace
            from trips where month = '2024-03' group by all having count(*) >= {settings.MIN_BASE_TRIPS}
        )
        select month, avg(trips.pace - usual.pace) from trips join usual using (company, a, b, h, weekend)
        where a in (select unnest(?)) and b in (select unnest(?)) group by month order by month
    """  # noqa: S608 - a path of the test itself
    with duckdb.connect() as connection:
        found = {name: dict(connection.execute(query, [ids, ids]).fetchall()) for name, ids in groups.items()}
    for row in month_rows(spark, built):
        if row["who"] == "apps" and row["where"] in found:
            assert row["slower"] / row["matched"] == pytest.approx(found[row["where"]][row["month"]], abs=1e-6)
