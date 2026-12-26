"""README, pictures and command line."""

from pathlib import Path

import pytest

from congestion import analysis, cli, figures, report

ROOT = Path(__file__).parent.parent


@pytest.fixture(autouse=True)
def in_the_repository(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(ROOT)


def test_the_readme_shows_the_numbers_of_the_results() -> None:
    assert cli.main(["readme", "--check"]) == 0


def test_an_old_number_is_noticed(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    readme = tmp_path / "README.md"
    readme.write_text("<!-- BEGIN generated:joins -->\nold\n<!-- END generated:joins -->\n", encoding="utf-8")
    monkeypatch.setattr(cli, "README", readme)
    assert cli.main(["readme", "--check"]) == 1
    assert cli.main(["readme"]) == 0
    assert cli.main(["readme", "--check"]) == 0


def test_an_unknown_block_is_an_error() -> None:
    with pytest.raises(KeyError, match="no such block: weather"):
        report.filled("<!-- BEGIN generated:weather -->\n<!-- END generated:weather -->", {})


@pytest.mark.parametrize(("value", "text"), [(3.55, "+3.5"), (-3.03, "−3.0"), (0.04, "0.0"), (-0.04, "0.0")])
def test_changes_have_a_sign(value: float, text: str) -> None:
    assert report.change(value) == f"{text}{report.NBSP}%"


def test_the_words_of_the_summary_are_true() -> None:
    """The numbers of a sentence are generated, its words are not: "no other part of the city moved as far"."""
    tables = report.load(ROOT / "results")
    first, second, latest = (report.period(tables, name) for name in ("2025 H1", "2025 H2", "2026 H2"))
    assert first["rank"] == 1 and first["gap"] - first["others_mean"] > first["margin"]
    assert abs(second["gap"] - second["others_mean"]) < second["margin"]
    assert latest["rank"] == 17 and latest["others_mean"] - latest["gap"] > latest["margin"]
    assert report.entries_change(tables) < 0


def test_sentences_written_by_hand_are_true() -> None:
    """The claims of the page that stand outside of the generated blocks and can be calculated from the tables."""
    tables = report.load(ROOT / "results")
    text = (ROOT / "README.md").read_text(encoding="utf-8")

    def compared(where: str) -> float:
        rows = [r for r in tables["months"] if (r["who"], r["where"]) == ("apps", where) and not r["month"].startswith("2024")]
        return 100 * sum(r["matched"] for r in rows) / sum(r["trips"] for r in rows)

    inside, far = (report.size(compared(where), 0) for where in ("inside", "far"))
    assert f"holds for {inside} of the app trips in the charged area and for {far} of those far away" in text

    def by_block(period: str, *, weekend: bool) -> dict[int, float]:
        def of(start: int, end: int) -> dict[str, float]:
            wanted = lambda r: r["weekend"] == weekend and start <= r["hour"] < end  # noqa: E731
            return analysis.by_half_year(analysis.clock_gaps(tables["clock"], wanted))

        return {start: of(start, end)[period] for start, end in report.BLOCKS_OF_HOURS}

    weekdays, later, weekends = (
        by_block("2025 H1", weekend=False),
        by_block("2026 H2", weekend=False),
        by_block("2025 H1", weekend=True),
    )
    assert max(weekdays, key=weekdays.__getitem__) == min(later, key=later.__getitem__) == 15
    assert max(weekends, key=weekends.__getitem__) == 18
    for weekend, start in ((False, 12), (False, 15), (True, 15), (True, 18)):
        cells = [r for r in tables["clock"] if r["place"] == "inside" and r["month"].startswith("2024")]
        cells = [r for r in cells if r["weekend"] == weekend and start <= r["hour"] < start + 3]
        assert 7 < 3600 * sum(r["miles"] for r in cells) / sum(r["seconds"] for r in cells) < 8


def test_all_pictures_can_be_drawn(tmp_path: Path) -> None:
    figures.draw(ROOT / "results", tmp_path)
    assert {path.stem for path in tmp_path.glob("*.png")} == set(figures.FIGURES)
    assert all(path.stat().st_size > 20_000 for path in tmp_path.glob("*.png"))


@pytest.mark.parametrize("words", [[], ["fly"], ["clean", "--check"]])
def test_wrong_use_ends_with_2(words: list[str], capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as stop:
        cli.main(words)
    assert stop.value.code == 2
    assert "usage: congestion" in capsys.readouterr().err
