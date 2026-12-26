"""From the summaries to the tables, and whether the tables in the repository fit together."""

import math
import statistics
from pathlib import Path

import pytest

from congestion import analysis, report

RESULTS = Path(__file__).parent.parent / "results"


def cell(month: str, where: str, speed: float, who: str = "apps") -> analysis.Row:
    """A row of the month table in which the trips are ``speed`` percent faster than in 2024."""
    slower = -math.log1p(speed / 100)
    return {"month": month, "who": who, "where": where, "matched": 10, "slower": 10 * slower, "longer": 5 * slower}


def test_the_gap_compares_with_the_trips_far_away() -> None:
    assert analysis.gap(cell("2025-01", "inside", 10), cell("2025-01", "far", 0)) == pytest.approx(10)
    assert analysis.gap(cell("2025-01", "inside", 0), cell("2025-01", "far", -5)) == pytest.approx(100 / 95 * 100 - 100)


def test_every_month_counts_the_same() -> None:
    gaps = {"2025-01": 3.0, "2025-06": 5.0, "2025-07": -1.0}
    assert analysis.by_half_year(gaps) == {"2025 H1": 4.0, "2025 H2": -1.0}


def test_margin_and_rank_come_from_the_other_parts() -> None:
    others = [0.5, -0.5] * 8
    rows = [cell("2025-01", "far", 0), cell("2025-01", "inside", 4)]
    rows += [cell("2025-01", f"part {n}", value) for n, value in enumerate(others, start=1)]
    (found,) = analysis.period_table(rows)
    assert found["period"] == "2025 H1"
    assert found["rank"] == 1
    assert (found["others_low"], found["others_high"]) == pytest.approx((-0.5, 0.5))
    # Student's t for 15 degrees of freedom, standard deviation of the parts, one more part to predict
    assert found["margin"] == pytest.approx(2.131 * statistics.stdev(others) * math.sqrt(17 / 16))


@pytest.mark.parametrize(
    ("weekend", "hour", "full"),
    [(False, 4, False), (False, 5, True), (False, 20, True), (False, 21, False), (True, 8, False), (True, 9, True)],
)
def test_hours_with_the_full_charge(weekend: bool, hour: int, full: bool) -> None:
    assert analysis.full_charge({"weekend": weekend, "hour": hour}) is full


def test_tables_survive_writing_and_reading(tmp_path: Path) -> None:
    rows = [
        {"month": "2025-01", "n": 12345678901, "x": -0.125, "weekend": True},
        {"month": "2025-02", "n": 0, "x": 3.0, "weekend": False},
    ]
    analysis.write(tmp_path / "table.csv", rows)
    assert analysis.read(tmp_path / "table.csv") == rows


def test_entries_are_averages_per_day(tmp_path: Path) -> None:
    head = '"month","vehicle_class","entries","days"\n'
    lines = [
        f'"{month}-01T00:00:00.000","{kind}","{entries}","{days}"'
        for month, kind, entries, days in (
            ("2025-01", "1 - Cars, Pickups and Vans", 2700, 27),
            ("2025-01", "2 - Single-Unit Trucks", 270, 27),
            ("2025-01", "3 - Multi-Unit Trucks", 27, 27),
            ("2025-01", "TLC Taxi/FHV", 540, 27),
            ("2026-12", "4 - Buses", 19, 19),
        )
    ]
    (tmp_path / "entries.csv").write_text(head + "\n".join(lines))
    (row,) = analysis.entries_table(tmp_path)  # December 2026 is later than the trips and not used
    assert row == {
        "month": "2025-01",
        "per_day": 131,
        "cars": 100,
        "trucks": 11,
        "buses": 0,
        "motorcycles": 0,
        "taxis_and_apps": 20,
    }


def test_the_published_tables_follow_from_the_month_table() -> None:
    tables = report.load(RESULTS)
    for name, rows in (
        ("periods", analysis.period_table(tables["months"])),
        ("robustness", analysis.robustness_table(tables["months"], tables["clock"])),
        ("agreement", analysis.agreement_table(tables["clock"])),
    ):
        for published, again in zip(tables[name], rows, strict=True):
            assert published.keys() == again.keys()
            for key, value in again.items():
                assert published[key] == (value if isinstance(value, str) else pytest.approx(value, rel=1e-5, abs=1e-5))


def test_the_published_tables_count_the_same_trips() -> None:
    tables = report.load(RESULTS)
    found = {r["what"]: r for r in tables["quality"]}
    for source, who in (("apps", "apps"), ("yellow", "yellow")):
        used = found["all trips"][source] - sum(found[rule][source] for rule in report.RULES)
        places = [r["trips"] for r in tables["months"] if r["who"] == who and not r["where"].startswith("part ")]
        assert sum(places) == used
