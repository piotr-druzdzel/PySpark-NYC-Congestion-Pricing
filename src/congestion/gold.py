"""Every trip against the same kind of trip in the base year.

"The same kind" means: same company, same pair of zones, same hour of the day, weekday or weekend, same calendar month.
For each kind the base year gives the usual time per mile (mean of its logarithm). What a trip needs more or less than
that is its ``slower`` value; ``longer`` is the same for the whole trip, whatever the way it took. The averages of these
two are all that the analysis needs.

The join is the expensive part: over a billion trips on one side, millions of kinds of trips on the other. Joined in one
go, both sides would have to be shuffled and sorted. But a trip in March is only ever compared with March, so the work
falls apart into twelve independent joins, and the kinds of trips of a single month are few enough to be sent to every
task (broadcast). The trips then never leave the task that reads them; only small sums are shuffled.
"""

from pathlib import Path

from pyspark.sql import Column, DataFrame, SparkSession
from pyspark.sql import functions as F

from congestion import settings, zones

KIND = ["company", "from_zone", "to_zone", "weekend", "hour"]

#: The two summaries: by route and month, and by place, day and hour.
ROUTE = ["month", "company", "from_zone", "to_zone"]
CLOCK = ["day", "hour", "company", "place"]


def place_of(start: zones.Zone, end: zones.Zone) -> str:
    """Where a trip takes place, seen from the charged area."""
    kinds = (start.kind, end.kind)
    if zones.AIRPORT in kinds:
        return "airport"
    if zones.EDGE in kinds:
        return "edge"  # these zones lie partly inside, so such a trip belongs to neither side
    if kinds == (zones.CHARGED, zones.CHARGED):
        return "inside"
    if zones.CHARGED in kinds:
        return "into" if end.kind == zones.CHARGED else "out of"
    if min(start.miles, end.miles) >= settings.FAR_MILES:
        return "far"
    return "uptown" if start.borough == end.borough == "Manhattan" else "near"


def places(spark: SparkSession) -> DataFrame:
    """One row per pair of zones, 263 x 263 of them."""
    table = zones.load()
    rows = [(a.number, b.number, place_of(a, b)) for a in table for b in table]
    return spark.createDataFrame(rows, "from_zone smallint, to_zone smallint, place string")


def pace() -> Column:
    """Logarithm of the seconds per mile. Differences of logarithms are relative changes, whatever the length."""
    return F.log(F.col("seconds") / F.col("miles"))


def usual(base_trips: DataFrame) -> DataFrame:
    """The mean pace and time of every kind of trip in the base year; rare kinds are left out."""
    return (
        base_trips.groupBy(*KIND)
        .agg(
            F.avg(pace()).alias("usual_pace"),
            F.avg(F.log("seconds")).alias("usual_time"),
            F.count(F.lit(1)).alias("base_trips"),
        )
        .where(F.col("base_trips") >= settings.MIN_BASE_TRIPS)
        .drop("base_trips")
    )


def compared(trips: DataFrame, usual_trips: DataFrame, place: DataFrame) -> DataFrame:
    """All trips with their place and, where the base year knows this kind of trip, what they took more or less."""
    return (
        trips.join(F.broadcast(usual_trips), KIND, "left")
        .join(F.broadcast(place), ["from_zone", "to_zone"])
        .withColumn("slower", pace() - F.col("usual_pace"))
        .withColumn("longer", F.log("seconds") - F.col("usual_time"))
        .withColumn("month", F.date_format("day", "yyyy-MM"))
    )


def summaries(trips: DataFrame) -> DataFrame:
    """Both summaries in one pass over the trips (GROUPING SETS): counts and sums, from which any average follows."""
    keys = list(dict.fromkeys(ROUTE + CLOCK))
    return trips.groupingSets([ROUTE, CLOCK], *keys).agg(
        F.grouping("hour").alias("by_route"),
        F.count(F.lit(1)).alias("trips"),
        F.count("slower").alias("matched"),
        F.sum("slower").alias("slower"),
        F.sum("longer").alias("longer"),
        F.sum(F.col("miles").cast("double")).alias("miles"),
        F.sum(F.col("seconds").cast("long")).alias("seconds"),
        F.sum(F.col("charge").cast("double")).alias("charge"),
        F.count(F.when(F.col("charge") > 0, 1)).alias("charged"),
    )


def read_months(spark: SparkSession, silver: Path, months: list[str]) -> DataFrame:
    """The clean trips of these months; other folders are not even listed."""
    paths = [str(silver / f"source={s}" / f"month={m}") for s in settings.SOURCES for m in months]
    return spark.read.parquet(*paths)


def build_calendar_month(spark: SparkSession, silver: Path, gold: Path, number: int) -> None:
    """All Januaries (1), all Februaries (2) ... against the same month of the base year."""
    months = [m for m in settings.months() if int(m[-2:]) == number]
    base = [m for m in months if int(m[:4]) == settings.BASE_YEAR]
    usual_trips = usual(read_months(spark, silver, base))
    both = summaries(compared(read_months(spark, silver, months), usual_trips, places(spark))).persist()
    folder = f"calendar_month={number:02d}"
    routes = both.where("by_route = 1").drop("by_route", *(k for k in CLOCK if k not in ROUTE))
    hours = both.where("by_route = 0").drop("by_route", *(k for k in ROUTE if k not in CLOCK))
    routes.coalesce(2).write.mode("overwrite").parquet(str(gold / "routes" / folder))
    hours.coalesce(1).write.mode("overwrite").parquet(str(gold / "hours" / folder))
    both.unpersist()
