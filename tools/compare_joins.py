"""What the twelve broadcast joins are worth: the comparison step once as one join over everything, once as it is.

    uv run python tools/compare_joins.py one       the join as Spark plans it on its own (sort-merge)
    uv run python tools/compare_joins.py twelve    the way of congestion.gold

Both read the clean trips of all months and write the same two summaries into a temporary folder. The time, the size of
the shuffles and the data spilled to disk go to results/joins.csv, one line per way.
"""

import json
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from pyspark.sql import SparkSession
from pyspark.sql import functions as F

from congestion import analysis, gold, session, settings


def one_join(spark: SparkSession, silver: Path, target: Path) -> None:
    """All trips of all years against one table of the base year, with the calendar month as part of the key."""
    months = settings.months()
    trips = gold.read_months(spark, silver, months).withColumn("number", F.month("day"))
    base = trips.where(F.year("day") == settings.BASE_YEAR)
    kind = [*gold.KIND, "number"]
    usual = (
        base.groupBy(*kind)
        .agg(
            F.avg(gold.pace()).alias("usual_pace"),
            F.avg(F.log("seconds")).alias("usual_time"),
            F.count(F.lit(1)).alias("base_trips"),
        )
        .where(F.col("base_trips") >= settings.MIN_BASE_TRIPS)
    )
    compared = (
        trips.join(usual, kind, "left")
        .join(F.broadcast(gold.places(spark)), ["from_zone", "to_zone"])
        .withColumn("slower", gold.pace() - F.col("usual_pace"))
        .withColumn("longer", F.log("seconds") - F.col("usual_time"))
        .withColumn("month", F.date_format("day", "yyyy-MM"))
    )
    gold.summaries(compared).write.mode("overwrite").parquet(str(target / "both"))


def twelve_joins(spark: SparkSession, silver: Path, target: Path) -> None:
    for number in range(1, 13):
        gold.build_calendar_month(spark, silver, target, number)


def totals(spark: SparkSession) -> dict[str, float]:
    """Bytes shuffled and spilled by all stages so far, from Spark's own interface."""
    context = spark.sparkContext
    address = f"{context.uiWebUrl}/api/v1/applications/{context.applicationId}/stages?status=complete"
    with urllib.request.urlopen(address, timeout=30) as answer:
        stages = json.load(answer)
    return {
        "shuffle_gb": sum(s["shuffleWriteBytes"] for s in stages) / 1e9,
        "spill_gb": sum(s["diskBytesSpilled"] for s in stages) / 1e9,
    }


def main(way: str) -> None:
    ways = {"one": one_join, "twelve": twelve_joins}
    spark = session.start()
    with tempfile.TemporaryDirectory(dir=settings.folders().data) as target:
        started = time.monotonic()
        ways[way](spark, settings.folders().silver, Path(target))
        seconds = time.monotonic() - started
    path = Path("results/joins.csv")
    before = [r for r in analysis.read(path) if r["way"] != way] if path.exists() else []
    row = {"way": way, "cores": spark.sparkContext.defaultParallelism, "seconds": round(seconds), **totals(spark)}
    analysis.write(path, sorted([*before, row], key=lambda r: r["way"]))
    print(row)


if __name__ == "__main__":
    main(sys.argv[1])
