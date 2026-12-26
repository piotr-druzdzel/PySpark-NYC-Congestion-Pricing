"""How ``reference/zones.csv`` and the outlines for the map were made. Not needed to repeat the analysis."""

import csv
import io
import json
import zipfile
from itertools import pairwise
from pathlib import Path

import numpy as np
import shapefile
from pyspark.sql import SparkSession
from pyspark.sql import functions as F

from congestion import settings, silver, zones

FEET_PER_MILE = 5280
Shapes = dict[int, list[np.ndarray]]


def outlines(archive: Path) -> Shapes:
    """The border lines of every zone in feet (New York State Plane); several pieces for zones with islands."""
    with zipfile.ZipFile(archive) as files:
        parts = {n.rsplit(".", 1)[-1]: io.BytesIO(files.read(n)) for n in files.namelist() if n[-4:-3] == "."}
    shapes: Shapes = {}
    for item in shapefile.Reader(shp=parts["shp"], shx=parts["shx"], dbf=parts["dbf"]).shapeRecords():
        points = np.asarray(item.shape.points)
        starts = [*item.shape.parts, len(points)]
        pieces = [points[a:b] for a, b in pairwise(starts)]
        shapes.setdefault(int(item.record["LocationID"]), []).extend(pieces)
    return shapes


def distances(shapes: Shapes, charged: set[int]) -> dict[int, float]:
    """Shortest distance in miles from each zone's border to the border of the charged area, 0 inside."""
    target = np.vstack([piece for zone in charged for piece in shapes[zone]])[::3]
    result = {}
    for zone, pieces in shapes.items():
        points = np.vstack(pieces)
        points = points[:: max(1, len(points) // 400)]
        squared = ((points[:, None, :] - target[None, :, :]) ** 2).sum(axis=-1)
        result[zone] = 0.0 if zone in charged else float(np.sqrt(squared.min())) / FEET_PER_MILE
    return result


def centre(pieces: list[np.ndarray]) -> tuple[float, float]:
    """The centre of gravity of a zone."""
    area = x = y = 0.0
    for p in pieces:
        cross = p[:-1, 0] * p[1:, 1] - p[1:, 0] * p[:-1, 1]
        area += cross.sum() * 3
        x += ((p[:-1, 0] + p[1:, 0]) * cross).sum()
        y += ((p[:-1, 1] + p[1:, 1]) * cross).sum()
    return x / area, y / area


def cut(members: list[int], centres: dict[int, tuple[float, float]], weight: dict[int, int], times: int) -> list[list[int]]:
    """Cut an area across its longer side into two halves with equal weight, and each half again, ``times`` times."""
    if times == 0:
        return [members]
    spans = [np.ptp([centres[z][axis] for z in members]) for axis in (0, 1)]
    axis = int(spans[1] >= spans[0])
    ordered = sorted(members, key=lambda z: centres[z][axis])
    half = int(np.cumsum([weight[z] for z in ordered]).searchsorted(sum(weight[z] for z in ordered) / 2)) + 1
    half = min(max(half, 1), len(ordered) - 1)
    return cut(ordered[:half], centres, weight, times - 1) + cut(ordered[half:], centres, weight, times - 1)


def thinner(points: np.ndarray, feet: float) -> np.ndarray:
    """The outline without the points that lie closer than ``feet`` to the line between their neighbours (Douglas-Peucker)."""
    if len(points) < 3:
        return points
    start, end = points[0], points[-1]
    along = end - start
    length = float(np.hypot(*along))
    offset = points - start
    away = np.hypot(*offset.T) if length == 0 else np.abs(along[0] * offset[:, 1] - along[1] * offset[:, 0]) / length
    far = int(away.argmax())
    if away[far] <= feet:
        return np.vstack([start, end])
    return np.vstack([thinner(points[: far + 1], feet)[:-1], thinner(points[far:], feet)])


def build(spark: SparkSession, raw: Path, target: Path) -> None:
    """Write ``zones.csv`` and ``manhattan.json`` into the folder ``target``."""
    shapes = outlines(raw / "taxi_zones.zip")
    with (raw / "taxi_zone_lookup.csv").open(encoding="utf-8") as file:
        names = {int(r["LocationID"]): (r["Borough"], r["Zone"]) for r in csv.DictReader(file)}
    names = {number: name for number, name in names.items() if number <= silver.LAST_ZONE}

    first_year = settings.CHARGE_STARTS.year
    files = [str(silver.raw_file(raw, "apps", m)) for m in settings.months() if m.startswith(str(first_year))]
    inner = spark.read.parquet(*files).where(F.col("PULocationID") == F.col("DOLocationID"))
    inner = inner.where(F.col("pickup_datetime") >= F.lit(settings.CHARGE_STARTS))
    paid = F.avg((F.col("cbd_congestion_fee") > 0).cast("int"))
    share = {r[0]: r[1] for r in inner.groupBy("PULocationID").agg(paid).collect()}
    kind = {number: zones.classify(number, share.get(number, 0.0)) for number in names}

    before = [str(silver.raw_file(raw, "apps", m)) for m in settings.months() if m.startswith(str(settings.BASE_YEAR))]
    starts = spark.read.parquet(*before).groupBy("PULocationID").count().collect()
    trips = {r[0]: r[1] for r in starts}

    away = distances(shapes, {z for z, k in kind.items() if k == zones.CHARGED})
    free = [z for z, k in kind.items() if k == zones.FREE and z in shapes and trips.get(z)]
    parts = cut(free, {z: centre(shapes[z]) for z in free}, trips, settings.PARTS_LOG2)
    part = {z: n for n, members in enumerate(parts, start=1) for z in members}

    with (target / "zones.csv").open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(["zone", "borough", "name", "kind", "miles", "part"])
        for z in sorted(names):
            writer.writerow([z, *names[z], kind[z], f"{away.get(z, 0):.2f}", part.get(z, 0)])

    drawn = {
        str(z): [np.round(thinner(p, 40) / FEET_PER_MILE, 3).tolist() for p in shapes[z] if len(p) > 20]
        for z in sorted(shapes)
        if names[z][0] == "Manhattan"
    }
    (target / "manhattan.json").write_text(json.dumps(drawn, separators=(",", ":")) + "\n", encoding="utf-8")
