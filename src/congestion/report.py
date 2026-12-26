"""The numbers of the README, written from ``results/`` between marks, so that text and data cannot drift apart."""

import re
import statistics
from collections.abc import Callable, Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

from congestion import analysis, settings, zones

BLOCK = re.compile(r"(<!-- BEGIN generated:([a-z-]+) -->\n)(.*?)(<!-- END generated:\2 -->)", re.DOTALL)

NAMES = {
    "2023 H1": "January to June 2023",
    "2023 H2": "July to December 2023",
    "2025 H1": "January to June 2025",
    "2025 H2": "July to December 2025",
    "2026 H1": "January to June 2026",
    "2026 H2": "July to October 2026",
}

Tables = Mapping[str, Sequence[Mapping[str, Any]]]

NBSP = "\N{NO-BREAK SPACE}"  # keeps a number and its unit on one line


def load(results: Path) -> dict[str, list[analysis.Row]]:
    """All tables of a folder, by the name of the file."""
    return {path.stem: analysis.read(path) for path in sorted(results.glob("*.csv"))}


def markdown(columns: Sequence[str], rows: Sequence[Sequence[object]]) -> str:
    """A table. A column whose name starts with > holds numbers."""
    head = " | ".join(name.removeprefix(">") for name in columns)
    line = "|".join("--:" if name.startswith(">") else "---" for name in columns)
    body = "\n".join(f"| {' | '.join(map(str, row))} |" for row in rows)
    return f"| {head} |\n|{line}|\n{body}\n"


def change(value: float, digits: int = 1) -> str:
    """+3.6 % or −3.0 %, with a real minus sign; 0.0 % without a sign."""
    text = f"{value:+.{digits}f}"
    return (text[1:] if float(text) == 0 else text.replace("-", "−")) + f"{NBSP}%"


def size(value: float, digits: int = 1) -> str:
    """The same without a sign, for sentences that say "faster" or "slower" themselves."""
    return f"{abs(value):.{digits}f}{NBSP}%"


def period(tables: Tables, name: str) -> Mapping[str, Any]:
    return next(row for row in tables["periods"] if row["period"] == name)


def average_trip(tables: Tables, year: int, last_month: int = 10) -> tuple[float, float]:
    """Miles and minutes of the average app trip inside the area, January to October."""
    rows = [
        r
        for r in tables["months"]
        if r["who"] == "apps" and r["where"] == "inside" and r["month"][:4] == str(year) and int(r["month"][5:]) <= last_month
    ]
    trips = sum(r["trips"] for r in rows)
    return sum(r["miles"] for r in rows) / trips, sum(r["seconds"] for r in rows) / trips / 60


def entries_change(tables: Tables) -> float:
    """Vehicles per day, January to October 2026 against 2025, in percent."""
    per_day = {r["month"]: r["per_day"] for r in tables["entries"]}
    mean = {y: statistics.fmean(per_day[f"{y}-{m:02d}"] for m in range(1, 11)) for y in (2025, 2026)}
    return 100 * (mean[2026] / mean[2025] - 1)


def in_short(tables: Tables) -> str:
    first, second, latest = (period(tables, name) for name in ("2025 H1", "2025 H2", "2026 H2"))
    minutes = {year: average_trip(tables, year)[1] for year in (2024, 2025, 2026)}
    return f"""\
- **At first, yes.** From January to June 2025 the charged area was {size(first["gap"])} ahead: since 2024, its trips had \
gained that much more speed than trips far away. None of 16 other parts of the city was ahead by more than \
{size(first["others_high"])}.
- **It did not last.** In the second half of 2025 the lead was down to {size(second["gap"])}, too small to tell from chance. \
From July to October 2026 the area was {size(latest["gap"])} behind, further than any other part of the city.
- **It is not that more vehicles come in.** From January to October 2026, {size(entries_change(tables), 0)} fewer entered the \
area per day than in the same months of 2025.
- **A passenger hardly notices.** The average app trip within the area took {minutes[2024]:.1f} minutes in 2024, \
{minutes[2025]:.1f} in 2025 and {minutes[2026]:.1f} in 2026 (January to October).
"""


def periods(tables: Tables) -> str:
    rows = [
        [
            NAMES[r["period"]],
            f"**{change(r['gap'])}**",
            change(r["others_mean"]),
            f"{change(r['others_low'])}{NBSP}to{NBSP}{change(r['others_high'])}",
            f"± {r['margin']:.1f}",
            "yes" if abs(r["gap"] - r["others_mean"]) > r["margin"] else "no",
        ]
        for r in tables["periods"]
    ]
    columns = ["Period", ">Charged area", ">16 other parts, average", ">lowest to highest", ">Margin", "Beyond chance?"]
    return markdown(columns, rows)


def zone_gaps(tables: Tables) -> dict[str, dict[str, float]]:
    """The gap of every zone of the charged area by month: {"Flatiron": {"2025-01": 3.1, ...}, ...}."""
    names = {zone.number: zone.name for zone in zones.load()}
    far = {r["month"]: r for r in tables["months"] if r["who"] == "apps" and r["where"] == "far"}
    found: dict[str, dict[str, float]] = {}
    for row in tables["zones"]:
        if int(row["month"][:4]) != settings.BASE_YEAR:
            found.setdefault(names[row["zone"]], {})[row["month"]] = analysis.gap(row, far[row["month"]])
    return found


def places(tables: Tables) -> str:
    by_month = zone_gaps(tables)
    halves = {name: analysis.by_half_year(gaps) for name, gaps in by_month.items()}
    whole = analysis.month_gaps(tables["months"])

    def ranked(when: str) -> list[str]:
        """The zones with their gap in a half-year, the slowest first."""
        gaps = sorted((gaps[when], name) for name, gaps in halves.items())
        return [f"{name} ({change(gap)})" for gap, name in gaps]

    def zones_where(found: Iterable[bool]) -> str:
        count, total = sum(found), len(by_month)
        return f"all {total} zones" if count == total else f"{count} of the {total} zones"

    first, latest = ranked("2025 H1"), ranked("2026 H2")
    return f"""\
- **The gain was everywhere.** From January to June 2025, {zones_where(gaps["2025 H1"] > 0 for gaps in halves.values())} \
of the area were ahead, from {first[0]} to {first[-1]}.
- **The loss came in spring 2026.** Between March and May the difference fell from {change(whole["2026-03"])} to \
{change(whole["2026-05"])}. In June {zones_where(gaps["2026-06"] < 0 for gaps in by_month.values())} were behind.
- **Since July it is largest around Union Square:** {", ".join(latest[:4])}. Three zones at 60th Street are level again: \
{", ".join(latest[:-4:-1])}.
"""


BLOCKS_OF_HOURS = ((6, 9), (9, 12), (12, 15), (15, 18), (18, 21), (21, 24))


def hours(tables: Tables) -> str:
    rows = []
    for name in ("2025 H1", "2026 H2"):
        for weekend, days in ((False, "Monday to Friday"), (True, "weekend")):
            cells = [f"{NAMES[name]}, {days}"]
            for start, end in BLOCKS_OF_HOURS:
                gaps = analysis.clock_gaps(
                    tables["clock"], lambda r, s=start, e=end, w=weekend: r["weekend"] == w and s <= r["hour"] < e
                )
                cells.append(change(analysis.by_half_year(gaps)[name]))
            rows.append(cells)
    return markdown(["", *(f">{a}–{b}{NBSP}h" for a, b in BLOCKS_OF_HOURS)], rows)


def robustness(tables: Tables) -> str:
    names = [name for name in NAMES if name in tables["robustness"][0]]
    rows = [[r["way"][0].upper() + r["way"][1:], *(change(r[name]) for name in names)] for r in tables["robustness"]]
    rows[0] = [f"**{cell}**" for cell in rows[0]]
    return markdown(["Way of measuring", *(f">{name.replace(' ', NBSP)}" for name in names)], rows)


def correlation(pairs: Sequence[tuple[float, float]]) -> float:
    first, second = zip(*pairs, strict=True)
    return statistics.correlation(first, second)


def agreement(tables: Tables) -> str:
    rows = tables["agreement"]
    text = []
    for days in ("weekdays", "weekends"):
        pairs = [(r["mta"], r["trips"]) for r in rows if r["days"] == days]
        means = [statistics.fmean(column) for column in zip(*pairs, strict=True)]
        text.append((correlation(pairs), *means))
    (week, mta_week, trips_week), (end, mta_end, trips_end) = text
    return f"""\
The MTA, which runs the charge, measured the speed on the roads with GPS data until October 2025. Month by month the two \
measurements rise and fall together (correlation {week:.2f} on weekdays and {end:.2f} at weekends), but the trips gained \
less than the roads: {change(trips_week)} against {change(mta_week)} on weekdays, {change(trips_end)} against \
{change(mta_end)} at weekends, both compared with 2024 directly. One reason may be that the MTA's figures include the \
highways along the rivers.
"""


RULES = {
    "zone unknown or outside of the city": "starts or ends outside of the city, or nobody knows where",
    "refund or cancelled": "refund or cancelled trip",
    "shorter than one minute": "shorter than one minute",
    "longer than four hours": "longer than four hours",
    "shorter than 0.1 miles": "shorter than 0.1 miles",
    "speed below 0.5 or above 80 mph": "slower than 0.5 or faster than 80 mph",
    "dated in another month": "dated in another month than its file",
    "missing value": "a value is missing",
}


def quality(tables: Tables) -> str:
    found = {r["what"]: r for r in tables["quality"]}
    rows: list[list[object]] = [["All trips in the files", *(f"{found['all trips'][s]:,}" for s in settings.SOURCES)]]
    for rule, text in RULES.items():
        rows.append([f"− {text}", *(f"{found[rule][s]:,}" for s in settings.SOURCES)])
    used = [found["all trips"][s] - sum(found[rule][s] for rule in RULES) for s in settings.SOURCES]
    shares = [used[i] / found["all trips"][s] for i, s in enumerate(settings.SOURCES)]
    rows.append(["**Trips used**", *(f"**{n:,}** ({share:.0%})" for n, share in zip(used, shares, strict=True))])
    return markdown(["", ">Uber and Lyft", ">Yellow taxis"], rows)


def joins(tables: Tables) -> str:
    ways = {r["way"]: r for r in tables["joins"]}
    names = {
        "one": "One join over all months, as Spark plans it on its own (sort-merge)",
        "twelve": "Twelve joins, one per calendar month (broadcast)",
    }
    rows = [
        [name, clock(ways[way]["seconds"]), gigabytes(ways[way]["shuffle_gb"]), gigabytes(ways[way]["spill_gb"])]
        for way, name in names.items()
    ]
    return markdown(["The comparison as", ">Time", ">Shuffled", ">Spilled to disk"], rows)


def gigabytes(value: float) -> str:
    return f"{value:.1f} GB" if value else "nothing"


def clock(seconds: float) -> str:
    minutes, rest = divmod(round(seconds), 60)
    return f"{minutes} min {rest:02d} s" if minutes else f"{rest} s"


GENERATED: dict[str, Callable[[Tables], str]] = {
    "in-short": in_short,
    "periods": periods,
    "places": places,
    "hours": hours,
    "robustness": robustness,
    "agreement": agreement,
    "quality": quality,
    "joins": joins,
}


def filled(text: str, tables: Tables) -> str:
    """The README with every generated block written again."""
    known = {match[1] for match in BLOCK.findall(text)}
    if unknown := known - set(GENERATED):
        message = f"no such block: {', '.join(sorted(unknown))}"
        raise KeyError(message)
    return BLOCK.sub(lambda m: m[1] + GENERATED[m[2]](tables) + m[4], text)
