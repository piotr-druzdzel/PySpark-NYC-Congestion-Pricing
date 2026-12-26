"""``congestion STEP``: the steps of the analysis, in the order in which they are needed."""

import argparse
import sys
import time
from collections.abc import Callable, Sequence
from pathlib import Path

from congestion import settings

RESULTS, IMAGES, README = Path("results"), Path("images"), Path("README.md")

STEPS = {
    "download": "the raw files of the city and the MTA (25 GB, about 10 minutes); continues after a stop",
    "clean": "raw files to one table of usable trips; months that are done are skipped",
    "compare": "every trip against the same kind of trip in 2024, summed up by route and by hour",
    "analyse": "the tables in results/",
    "figures": "the pictures in images/, from results/ only",
    "readme": "the numbers of the README, from results/ only; with --check it only compares",
    "zones": "makes the table of the zones again (not needed for a normal run)",
}


def say(text: str) -> None:
    print(f"{time.strftime('%H:%M:%S')}  {text}", file=sys.stderr, flush=True)


def with_spark(step: str) -> None:
    """The steps that need Spark. The imports are here because the others should start fast and without Java."""
    from congestion import analysis, gold, session, silver, zone_table  # noqa: PLC0415

    folders = settings.folders()
    spark = session.start()
    if step == "clean":
        for source in settings.SOURCES:
            for month in settings.months():
                if silver.build_month(spark, folders.raw, folders.silver, source, month):
                    say(f"{source} {month}")
    elif step == "compare":
        for number in range(1, 13):
            gold.build_calendar_month(spark, folders.silver, folders.gold, number)
            say(f"calendar month {number} of 12")
    elif step == "analyse":
        analysis.run(spark, folders, RESULTS)
    else:
        zone_table.build(spark, folders.raw, Path(__file__).parent / "reference")
    spark.stop()


def download() -> None:
    from congestion import download as step  # noqa: PLC0415

    step.run(settings.folders().raw, say)


def figures() -> None:
    from congestion import figures as step  # noqa: PLC0415

    step.draw(RESULTS, IMAGES)


def readme(*, check: bool) -> int:
    from congestion import report  # noqa: PLC0415

    old = README.read_text(encoding="utf-8")
    new = report.filled(old, report.load(RESULTS))
    if check:
        say("the numbers of the README match the results" if new == old else "README.md is out of date: congestion readme")
        return int(new != old)
    README.write_text(new, encoding="utf-8")
    return 0


def main(arguments: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="congestion", description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("step", choices=[*STEPS, "all"], metavar="STEP", help="\n".join(
        [f"{name:9} {text}" for name, text in STEPS.items()] + ["all       everything but zones"]))  # fmt: skip
    parser.add_argument("--check", action="store_true", help="for readme: change nothing, end with 1 if it is out of date")
    given = parser.parse_args(arguments)
    if given.check and given.step != "readme":
        parser.error("--check belongs to the step readme")

    simple: dict[str, Callable[[], object]] = {"download": download, "figures": figures}
    result = 0
    for step in [s for s in STEPS if s != "zones"] if given.step == "all" else [given.step]:
        started = time.monotonic()
        if step == "readme":
            result = readme(check=given.check)
        elif step in simple:
            simple[step]()
        else:
            with_spark(step)
        if step != "readme":
            say(f"{step}: done in {time.monotonic() - started:.0f} s")
    return result


if __name__ == "__main__":
    sys.exit(main())
