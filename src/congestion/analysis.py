"""From the two summaries to the tables in ``results/``.

One number runs through all of them, the **gap**: how much faster a trip inside the charged area was than the same kind
of trip in 2024, compared with how much faster the trips far away from it were. The gap of a place without a charge
should be about zero, and how far it strays from zero shows how much the traffic changes for other reasons. So the same
gap is measured in 16 other parts of the city, and in 2023, when nobody paid.
"""

import csv
import json
import math
import statistics
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F

from congestion import gold, settings, zones

Row = dict[str, Any]

#: Two-sided 95 % point of Student's t distribution with 15 degrees of freedom (16 other parts of the city).
T_15 = 2.131

SUMS = ["trips", "matched", "slower", "longer", "miles", "seconds", "charge", "charged"]


def percent(logarithm: float) -> float:
    """A difference of mean logarithms as a change in percent."""
    return 100 * math.expm1(logarithm)


def half_year(month: str) -> str:
    """ "2025-03" belongs to "2025 H1"."""
    return f"{month[:4]} H{1 if int(month[5:7]) <= 6 else 2}"


def pairs(spark: SparkSession) -> DataFrame:
    """Every pair of zones with its place, and with the part of the city if both zones lie in the same one."""
    table = zones.load()
    rows = [
        (a.number, b.number, gold.place_of(a, b), f"part {a.part}" if a.part and a.part == b.part else None)
        for a in table
        for b in table
    ]
    return spark.createDataFrame(rows, "from_zone smallint, to_zone smallint, place string, part string")


def month_table(routes: DataFrame, zone_pairs: DataFrame) -> DataFrame:
    """Sums by month, by company and for both apps together, by place and by part of the city.

    A route counts in its place and, as a second row, in its part; an app trip in its company and in "apps".
    """
    apps = F.col("company") != "yellow"
    who = F.when(apps, F.array("company", F.lit("apps"))).otherwise(F.array("company"))
    where = F.array_compact(F.array("place", F.when(apps, F.col("part"))))
    return (
        routes.join(F.broadcast(zone_pairs), ["from_zone", "to_zone"])
        .withColumn("who", F.explode(who))
        .withColumn("where", F.explode(where))
        .where("who = 'apps' or where not like 'part %'")
        .groupBy("month", "who", "where")
        .agg(*[F.sum(name).alias(name) for name in SUMS])
    )


def zone_table(routes: DataFrame, zone_pairs: DataFrame) -> DataFrame:
    """Sums by month and zone of the app trips inside the charged area; a trip counts at both of its ends."""
    inside = routes.where("company <> 'yellow'").join(F.broadcast(zone_pairs), ["from_zone", "to_zone"])
    ends = F.explode(F.array_distinct(F.array("from_zone", "to_zone"))).alias("zone")
    return (
        inside.where("place = 'inside'")
        .select("month", ends, "matched", "slower")
        .groupBy("month", "zone")
        .agg(F.sum("matched").alias("matched"), F.sum("slower").alias("slower"))
    )


def clock_table(hours: DataFrame) -> DataFrame:
    """Sums by month, hour and weekday or weekend, of the app trips inside and far away."""
    return (
        hours.where("company <> 'yellow' and place in ('inside', 'far')")
        .withColumn("month", F.date_format("day", "yyyy-MM"))
        .withColumn("weekend", F.dayofweek("day").isin(1, 7))
        .groupBy("month", "weekend", "hour", "place")
        .agg(*[F.sum(name).alias(name) for name in ("matched", "slower", "miles", "seconds")])
    )


def gap(inside: Mapping[str, Any], far: Mapping[str, Any], measure: str = "slower") -> float:
    """The gap in percent; positive means faster (or, for ``longer``, less time)."""
    return percent(far[measure] / far["matched"] - inside[measure] / inside["matched"])


def month_gaps(months: Iterable[Mapping[str, Any]], who: str = "apps", where: str = "inside", **options: str) -> Row:
    """The gap of every month outside the base year: {"2023-01": 1.0, ...}."""
    against = options.get("against", "far")
    cells = {(r["month"], r["where"]): r for r in months if r["who"] == who}
    names = sorted({month for month, _ in cells if int(month[:4]) != settings.BASE_YEAR})
    return {m: gap(cells[m, where], cells[m, against], options.get("measure", "slower")) for m in names}


def by_half_year(gaps: Mapping[str, float]) -> dict[str, float]:
    """The mean of the months: each counts the same, because a month is what happens once, not a trip."""
    groups = defaultdict(list)
    for month, value in gaps.items():
        groups[half_year(month)].append(value)
    return {period: statistics.fmean(values) for period, values in groups.items()}


def period_table(months: Sequence[Mapping[str, Any]]) -> list[Row]:
    """The gap of the charged area by half-year, next to the gaps of the 16 other parts of the city.

    The margin answers: how far does the gap of a part of the city stray from the average of all parts, just like that?
    It is the 95 % prediction interval for one more part without a charge.
    """
    charged = by_half_year(month_gaps(months))
    parts = sorted({r["where"] for r in months if r["where"].startswith("part ")}, key=lambda name: int(name[5:]))
    others = [by_half_year(month_gaps(months, where=part)) for part in parts]
    rows = []
    for period, value in charged.items():
        rest = [other[period] for other in others]
        margin = T_15 * statistics.stdev(rest) * math.sqrt(1 + 1 / len(rest))
        rows.append(
            {
                "period": period,
                "gap": value,
                "others_mean": statistics.fmean(rest),
                "others_low": min(rest),
                "others_high": max(rest),
                "margin": margin,
                "rank": 1 + sum(other > value for other in rest),
            }
        )
    return rows


def robustness_table(months: Sequence[Mapping[str, Any]], clock: Sequence[Mapping[str, Any]]) -> list[Row]:
    """The same gap measured in other ways, by half-year."""
    ways = {
        "main result": month_gaps(months),
        "only Uber": month_gaps(months, who="uber"),
        "only Lyft": month_gaps(months, who="lyft"),
        "only yellow taxis, against uptown Manhattan": month_gaps(months, who="yellow", against="uptown"),
        "against trips nearby": month_gaps(months, against="near"),
        "against uptown Manhattan": month_gaps(months, against="uptown"),
        "duration of the trip instead of speed": month_gaps(months, measure="longer"),
        "weekdays": clock_gaps(clock, lambda r: not r["weekend"]),
        "weekends": clock_gaps(clock, lambda r: r["weekend"]),
        "hours with the full charge": clock_gaps(clock, full_charge),
        "night, with the reduced charge": clock_gaps(clock, lambda r: not full_charge(r)),
    }
    return [{"way": name, **by_half_year(gaps)} for name, gaps in ways.items()]


def full_charge(row: Mapping[str, Any]) -> bool:
    """Cars pay the full amount from 5 am to 9 pm, at weekends from 9 am."""
    return bool((9 if row["weekend"] else 5) <= row["hour"] < 21)


def clock_gaps(clock: Iterable[Mapping[str, Any]], wanted: Any) -> dict[str, float]:
    """The monthly gaps of some hours only."""
    cells: dict[tuple[str, str], Row] = defaultdict(lambda: {"matched": 0, "slower": 0.0})
    for row in clock:
        if wanted(row) and int(row["month"][:4]) != settings.BASE_YEAR:
            cell = cells[row["month"], row["place"]]
            cell["matched"] += row["matched"]
            cell["slower"] += row["slower"]
    return {month: gap(cells[month, "inside"], cells[month, "far"]) for month in sorted({m for m, _ in cells})}


def agreement_table(clock: Sequence[Mapping[str, Any]]) -> list[Row]:
    """The speed inside the area against 2024 next to the MTA's own figures, in the hours with the full charge.

    The MTA measured all roads of the area and the highways around it with GPS data (first evaluation report, January
    2026, pages 32 and 33). It compares with 2024 directly, so this table does the same: no trips far away.
    """
    rows = []
    for row in csv.DictReader(zones.reference("mta_speeds.csv").splitlines()):
        for weekend, days in ((False, "weekdays"), (True, "weekends")):
            cells = [
                r for r in clock
                if (r["month"], r["place"], r["weekend"]) == (row["month"], "inside", weekend) and full_charge(r)
            ]  # fmt: skip
            slower = sum(r["slower"] for r in cells) / sum(r["matched"] for r in cells)
            rows.append({"month": row["month"], "days": days, "mta": float(row[days]), "trips": percent(-slower)})
    return rows


def quality_table(silver: Path) -> list[Row]:
    """How many trips were left out and why, added up from the reports of the cleaning step."""
    totals: dict[str, dict[str, int]] = {source: defaultdict(int) for source in settings.SOURCES}
    for source in settings.SOURCES:
        for month in settings.months():
            report = json.loads((silver / "quality" / f"{source}-{month}.json").read_text())
            for name, value in report.items():
                if name not in ("source", "month"):
                    totals[source][name] += value
    return [{"what": name, **{s: totals[s][name] for s in settings.SOURCES}} for name in totals["apps"]]


def entries_table(raw: Path) -> list[Row]:
    """The MTA's count of vehicles entering the area: per day, by month and kind of vehicle."""
    names = {"1": "cars", "2": "trucks", "3": "trucks", "4": "buses", "5": "motorcycles", "T": "taxis_and_apps"}
    kinds = list(dict.fromkeys(names.values()))
    totals: dict[str, dict[str, float]] = {}
    with (raw / "entries.csv").open(encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            cell = totals.setdefault(row["month"][:7], dict.fromkeys(kinds, 0.0))
            cell[names[row["vehicle_class"][0]]] += int(row["entries"]) / int(row["days"])
    return [
        {"month": month, "per_day": sum(cell.values()), **cell}
        for month, cell in sorted(totals.items())
        if month <= settings.LAST_MONTH
    ]


def write(path: Path, rows: Iterable[Mapping[str, Any]]) -> None:
    """A CSV file with numbers short enough to read and long enough to calculate with.

    Spark adds up in a different order each time, so sums that are zero by design (the base year against itself) come
    out as tiny numbers. Rounding them away makes two runs give the same file.
    """
    rows = list(rows)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: f"{round(v, 6) + 0.0:.7g}" if isinstance(v, float) else v for k, v in row.items()})


def read(path: Path) -> list[Row]:
    """The rows of a table written by :func:`write`, numbers as numbers."""

    def value(text: str) -> Any:
        for kind in (int, float):
            try:
                return kind(text)
            except ValueError:
                pass
        return {"True": True, "False": False}.get(text, text)

    with path.open(encoding="utf-8", newline="") as file:
        return [{key: value(text) for key, text in row.items()} for row in csv.DictReader(file)]


def collected(frame: DataFrame, *order: str) -> list[Row]:
    """A small Spark table as sorted rows."""
    return [row.asDict() for row in frame.orderBy(*order).collect()]


def run(spark: SparkSession, folders: settings.Folders, results: Path) -> None:
    """All tables."""
    zone_pairs = pairs(spark)
    routes = spark.read.parquet(str(folders.gold / "routes"))
    hours = spark.read.parquet(str(folders.gold / "hours"))
    months = collected(month_table(routes, zone_pairs), "month", "who", "where")
    clock = collected(clock_table(hours), "month", "weekend", "hour", "place")
    write(results / "months.csv", months)
    write(results / "clock.csv", clock)
    write(results / "zones.csv", collected(zone_table(routes, zone_pairs), "month", "zone"))
    write(results / "periods.csv", period_table(months))
    write(results / "robustness.csv", robustness_table(months, clock))
    write(results / "agreement.csv", agreement_table(clock))
    write(results / "quality.csv", quality_table(folders.silver))
    write(results / "entries.csv", entries_table(folders.raw))
