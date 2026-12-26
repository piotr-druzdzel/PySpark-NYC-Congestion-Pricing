"""Raw files to clean trips: two sources with changing schemas become one table.

* The app companies (Uber, Lyft) and the yellow taxis report the same things under different names, and both files
  changed over time: number types in 2023, the new column for the charge in 2025, ``airport_fee`` / ``Airport_fee``.
  Each month is therefore read with its own schema, and every column is cast on the way into the common one.
* Every trip that cannot be used is counted under the first rule it breaks. The counts are collected by the same pass
  over the data that writes the good trips (``Observation``), not by a second one.
* One month of one source is one unit of work with its own folder. A second run only does what is new or changed.
"""

import json
from pathlib import Path

from pyspark.sql import Column, DataFrame, Observation, SparkSession
from pyspark.sql import functions as F

#: Licence numbers of the app companies.
APPS = {"HV0003": "uber", "HV0005": "lyft"}

LAST_ZONE = 263  # 264 and 265 stand for "unknown" and "outside of the city"


def common_columns(raw: DataFrame, source: str) -> DataFrame:
    """The columns both sources share, under one name and with one type."""
    fee = F.col("cbd_congestion_fee") if "cbd_congestion_fee" in raw.columns else F.lit(None)
    if source == "apps":
        names = F.create_map(*[F.lit(text) for pair in APPS.items() for text in pair])
        company, start = names[F.col("hvfhs_license_num")], F.col("pickup_datetime")
        miles, seconds, void = F.col("trip_miles"), F.col("trip_time"), F.lit(False)
    else:
        company, start = F.lit("yellow"), F.col("tpep_pickup_datetime")
        miles = F.col("trip_distance")
        seconds = F.timestamp_diff("SECOND", start, F.col("tpep_dropoff_datetime"))
        void = F.col("total_amount") <= 0  # a refund is booked as a second line with negative amounts
    return raw.select(
        company.alias("company"),
        start.cast("timestamp_ntz").alias("start"),
        F.col("PULocationID").cast("int").alias("from_zone"),
        F.col("DOLocationID").cast("int").alias("to_zone"),
        miles.cast("double").alias("miles"),
        seconds.cast("int").alias("seconds"),
        F.coalesce(fee.cast("double"), F.lit(0.0)).alias("charge"),
        void.alias("void"),
    )


def rules(month: str) -> list[tuple[str, Column]]:
    """What makes a trip unusable, in the order in which it is checked."""
    speed = F.col("miles") / (F.col("seconds") / 3600)
    required = ("company", "start", "from_zone", "to_zone", "miles", "seconds", "void")
    missing = F.greatest(*[F.col(name).isNull() for name in required])
    return [
        ("missing value", missing),
        ("refund or cancelled", F.col("void")),
        ("dated in another month", F.date_format("start", "yyyy-MM") != month),
        ("zone unknown or outside of the city", (F.col("from_zone") > LAST_ZONE) | (F.col("to_zone") > LAST_ZONE)),
        ("shorter than one minute", F.col("seconds") < 60),
        ("longer than four hours", F.col("seconds") > 4 * 3600),
        ("shorter than 0.1 miles", F.col("miles") < 0.1),
        ("speed below 0.5 or above 80 mph", ~speed.between(0.5, 80)),
    ]


def clean(raw: DataFrame, source: str, month: str) -> tuple[DataFrame, Observation]:
    """The usable trips of one month, and a counter that is filled as soon as they have been written somewhere."""
    checks = rules(month)
    broken = F.lit(None).cast("int")
    for number, (_, rule) in reversed(list(enumerate(checks))):
        broken = F.when(rule, number).otherwise(broken)
    marked = common_columns(raw, source).withColumn("broken", broken)

    counter = Observation(f"{source} {month}")
    counts = [F.count(F.when(F.col("broken") == i, 1)).alias(name) for i, (name, _) in enumerate(checks)]
    seen = marked.observe(counter, F.count(F.lit(1)).alias("all trips"), *counts)
    trips = seen.where("broken is null").select(
        "company",
        F.to_date("start").alias("day"),
        F.hour("start").cast("tinyint").alias("hour"),
        (F.dayofweek("start").isin(1, 7)).alias("weekend"),
        F.col("from_zone").cast("smallint"),
        F.col("to_zone").cast("smallint"),
        F.col("miles").cast("float"),
        "seconds",
        F.col("charge").cast("float"),
    )
    return trips, counter


def raw_file(folder: Path, source: str, month: str) -> Path:
    """The name of a monthly file as the city publishes it."""
    prefix = {"apps": "fhvhv", "yellow": "yellow"}[source]
    return folder / f"{prefix}_tripdata_{month}.parquet"


def build_month(spark: SparkSession, raw: Path, silver: Path, source: str, month: str) -> bool:
    """Write one month of clean trips. Returns False if it was there already and the raw file has not changed."""
    origin = raw_file(raw, source, month)
    target = silver / f"source={source}" / f"month={month}"
    report = silver / "quality" / f"{source}-{month}.json"
    size = origin.stat().st_size
    if report.exists() and json.loads(report.read_text())["raw bytes"] == size and (target / "_SUCCESS").exists():
        return False
    trips, counter = clean(spark.read.parquet(str(origin)), source, month)
    trips.write.mode("overwrite").parquet(str(target))
    report.parent.mkdir(parents=True, exist_ok=True)
    facts = {"source": source, "month": month, "raw bytes": size, **counter.get}
    report.write_text(json.dumps(facts, indent=1) + "\n")
    return True
