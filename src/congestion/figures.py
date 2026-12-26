"""The pictures of the README, drawn from the tables in ``results/``."""

import json
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.axes import Axes
from matplotlib.colors import LinearSegmentedColormap, TwoSlopeNorm
from matplotlib.figure import Figure
from matplotlib.patches import Polygon

from congestion import analysis, settings, zones

mpl.use("Agg")

BLUE, ORANGE, GREY, OTHERS = "#257de0", "#f47230", "#9c9c9c", "#cfcfcf"
INK, MUTED, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
#: Slower is orange, faster is blue, no change is a light gray.
CHANGE = LinearSegmentedColormap.from_list("change", ["#a83f0c", ORANGE, "#fbc4a5", "#f0f0f0", "#a9cdf6", BLUE, "#0e3d7e"])

STYLE: Any = {
    "font.family": "DejaVu Sans",
    "font.size": 9.5,
    "text.color": INK,
    "axes.edgecolor": AXIS,
    "axes.labelcolor": MUTED,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.axisbelow": True,
    "xtick.color": MUTED,
    "ytick.color": MUTED,
    "xtick.major.size": 0,
    "ytick.major.size": 0,
    "grid.color": GRID,
    "grid.linewidth": 0.8,
    "savefig.dpi": 150,
    "savefig.facecolor": "white",
}

#: Where the names of some streets stand on the map (miles in the grid of the zone map), to help find the way.
STREETS = (("60th St", 186.72, 41.93, "right"), ("42nd St", 188.17, 40.10, "left"), ("34th St", 188.02, 39.74, "left"),
           ("14th St", 187.98, 38.70, "left"), ("Houston St", 187.86, 38.14, "left"))  # fmt: skip

Rows = Sequence[Mapping[str, Any]]
MONTHS = "JFMAMJJASOND"


def titled(figure: Figure, title: str, subtitle: str, left: float = 0.02) -> None:
    """The finding in bold at the top left, and below it what is shown."""
    height = figure.get_figheight()
    figure.text(left, 1 - 0.30 / height, title, size=13, weight="bold", va="center")
    figure.text(left, 1 - 0.58 / height, subtitle, size=9.5, color=MUTED, va="center")


def position(month: str) -> int:
    """Months since the first one, for the horizontal axis."""
    return (int(month[:4]) - 2023) * 12 + int(month[5:7]) - 1


def month_axis(axes: Axes, last: int) -> None:
    """Letters for the months and the years below them."""
    axes.set_xlim(-0.8, last + 0.8)
    axes.set_xticks(range(last + 1), [MONTHS[i % 12] for i in range(last + 1)], size=7.5)
    for year in range(2023, 2023 + last // 12 + 1):
        middle = ((year - 2023) * 12 + min((year - 2023) * 12 + 11, last)) / 2
        axes.annotate(str(year), (middle, 0), xycoords=("data", "axes fraction"), xytext=(0, -26),
                      textcoords="offset points", ha="center", size=9.5, color=INK)  # fmt: skip


def signed(value: float, _: float = 0) -> str:
    """+4 %, 0 %, −4 % with a real minus sign."""
    return "0 %" if round(value, 6) == 0 else f"{value:+g} %".replace("-", "−")


def over_time(months: Rows) -> Figure:
    """The gap of the charged area month by month, and of the 16 other parts of the city."""
    figure, axes = plt.subplots(figsize=(9.6, 4.9))
    figure.subplots_adjust(left=0.075, right=0.86, top=0.80, bottom=0.13)
    last = position(settings.LAST_MONTH)
    base = position(f"{settings.BASE_YEAR}-01")
    axes.axvspan(base - 0.5, base + 11.5, color="#f6f6f6", lw=0)
    axes.text(base + 5.5, 0.35, "2024: the year\nall others are\ncompared with", ha="center", va="bottom", size=8.5, color=MUTED)
    axes.axhline(0, color=AXIS, lw=1)
    axes.grid(axis="y")

    def draw(where: str, **line: Any) -> dict[str, float]:
        gaps = analysis.month_gaps(months, where=where)
        for years in (("2023",), ("2025", "2026")):
            part = {position(m): v for m, v in gaps.items() if m[:4] in years}
            axes.plot(list(part), list(part.values()), **line)
        return gaps

    for part in sorted({r["where"] for r in months if r["where"].startswith("part ")}):
        draw(part, color=OTHERS, lw=0.9)
    gaps = draw("inside", color=BLUE, lw=2.2, marker="o", ms=5, mec="white", mew=1)

    start = base + 11.5
    axes.axvline(start, color=INK, lw=1)
    axes.text(start - 0.4, 6.35, "The charge starts\n5 January 2025", ha="right", va="top", size=9, weight="bold")
    end = gaps[settings.LAST_MONTH]
    axes.text(last + 0.7, end, "Charged area", va="center", size=9.5, weight="bold", color=BLUE)
    axes.text(last + 0.7, 0.4, "16 other parts\nof the city", va="center", size=9, color=MUTED)
    axes.set_ylim(-5, 6.6)
    axes.yaxis.set_major_formatter(signed)
    month_axis(axes, last)
    titled(
        figure,
        "Faster at first, slower now",
        "Speed of Uber and Lyft trips within each area, against the same trips in 2024 "
        "and against trips far from the charged area",
    )
    return figure


def maps(zone_rows: Rows, months: Rows) -> Figure:
    """The gap of every zone of the charged area, in the first and in the latest half-year."""
    shapes = {int(k): [np.asarray(p) for p in v] for k, v in json.loads(zones.reference("manhattan.json")).items()}
    kind = {zone.number: zone.kind for zone in zones.load()}
    far = {r["month"]: r for r in months if r["who"] == "apps" and r["where"] == "far"}
    gaps: dict[tuple[str, int], list[float]] = {}
    for row in zone_rows:
        if int(row["month"][:4]) != settings.BASE_YEAR:
            key = (analysis.half_year(row["month"]), row["zone"])
            gaps.setdefault(key, []).append(analysis.gap(row, far[row["month"]]))

    figure, both = plt.subplots(1, 2, figsize=(9.6, 6.6))
    figure.subplots_adjust(left=0.02, right=0.87, top=0.84, bottom=0.02, wspace=0.03)
    norm = TwoSlopeNorm(0, -6, 6)
    inside = np.vstack([p for z, pieces in shapes.items() if kind[z] == zones.CHARGED for p in pieces if len(p) > 4])
    (left, low), (right, high) = inside.min(axis=0), inside.max(axis=0)
    for axes, period, title in zip(both, ("2025 H1", "2026 H2"), ("January to June 2025", "July to October 2026"), strict=True):
        for number, pieces in shapes.items():
            charged = kind[number] == zones.CHARGED
            color = CHANGE(norm(float(np.mean(gaps[period, number])))) if charged else "#f7f7f7"
            for piece in pieces:
                axes.add_patch(Polygon(piece, facecolor=color, edgecolor="white" if charged else "#dedede", lw=0.8))
        axes.set_xlim(left - 0.12, right + 0.12)
        axes.set_ylim(low - 0.05, high + 0.35)
        axes.set_aspect("equal")
        axes.axis("off")
        axes.set_title(title, size=10.5, weight="bold", color=INK, pad=4)
        for name, x, y, align in STREETS:
            axes.text(x, y, name, size=8, color=MUTED, ha=align, va="center")
    scale = figure.add_axes((0.90, 0.30, 0.016, 0.36))
    bar = figure.colorbar(mpl.cm.ScalarMappable(norm, CHANGE), cax=scale, ticks=[-6, -4, -2, 0, 2, 4, 6], format=signed)
    bar.outline.set_visible(False)
    scale.text(0, 1.06, "faster", transform=scale.transAxes, size=9, color=MUTED)
    scale.text(0, -0.10, "slower", transform=scale.transAxes, size=9, color=MUTED)
    titled(
        figure,
        "Every zone gained at first, and the middle lost most",
        "Speed of the app trips within the charged area that start or end in a zone, compared as in the chart above",
    )
    return figure


def cars_and_speed(entries: Rows, months: Rows) -> Figure:
    """Vehicles entering the area and the speed inside it, 2025 and 2026 side by side."""
    figure, (left, right) = plt.subplots(1, 2, figsize=(9.6, 3.9))
    figure.subplots_adjust(left=0.065, right=0.975, top=0.70, bottom=0.10, wspace=0.18)
    colors = {2025: GREY, 2026: BLUE}
    per_day: dict[int, dict[int, float]] = {2025: {}, 2026: {}}
    for row in entries:
        per_day[int(row["month"][:4])][int(row["month"][5:7])] = row["per_day"] / 1000
    speed: dict[int, dict[int, float]] = {2025: {}, 2026: {}}
    for row in months:
        year, month = int(row["month"][:4]), int(row["month"][5:7])
        if year in speed and row["who"] == "apps" and row["where"] == "inside":
            speed[year][month] = analysis.percent(-row["slower"] / row["matched"])
    for axes, data, title in ((left, per_day, "Vehicles entering the area, thousands per day"),
                              (right, speed, "Speed of app trips inside the area, against 2024")):  # fmt: skip
        for year, color in colors.items():
            shown = {m: v for m, v in data[year].items() if m <= 10}
            axes.plot(list(shown), list(shown.values()), color=color, lw=2.2, marker="o", ms=5, mec="white", mew=1)
        axes.set_xticks(range(1, 11), list(MONTHS[:10]))
        axes.set_xlim(0.6, 11.3)
        axes.grid(axis="y")
        axes.set_title(title, loc="left", size=9.5, color=INK, pad=8)
        for year, color in colors.items():
            axes.text(
                10.35, data[year][10], str(year), va="center", size=9.5, weight="bold", color=MUTED if color == GREY else color
            )
    left.set_ylim(400, 540)
    right.axhline(0, color=AXIS, lw=1)
    right.yaxis.set_major_formatter(signed)
    titled(figure, "Fewer vehicles come in, and the trips are slower all the same",
           "January to October; the count of vehicles exists since the charge started")  # fmt: skip
    return figure


FIGURES = ("over-time", "maps", "cars-and-speed")


def draw(results: Path, images: Path, names: Iterable[str] = FIGURES) -> None:
    """Write the pictures as PNG files."""
    tables = {name: analysis.read(results / f"{name}.csv") for name in ("months", "zones", "entries")}
    images.mkdir(parents=True, exist_ok=True)
    with mpl.rc_context(STYLE):
        for name in names:
            if name == "over-time":
                figure = over_time(tables["months"])
            elif name == "maps":
                figure = maps(tables["zones"], tables["months"])
            else:
                figure = cars_and_speed(tables["entries"], tables["months"])
            figure.savefig(images / f"{name}.png")
            plt.close(figure)
