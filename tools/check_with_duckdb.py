"""A second opinion: the main result once more, straight from the raw files, in SQL for DuckDB.

    uv run python tools/check_with_duckdb.py

Only the table of the zones is shared with the Spark code; the cleaning, the comparison with 2024 and the averages are
written again. Prints the largest difference to results/months.csv and ends with an error if there is one that matters.
"""

import sys
import time
from pathlib import Path

import duckdb

from congestion import analysis, report, settings, silver, zones

#: One calendar month of all years at a time, because a trip in March is only ever compared with March.
QUERY = """
    with trips as (
        select strftime(pickup_datetime, '%Y-%m') as month, hvfhs_license_num as company, PULocationID as a,
               DOLocationID as b, hour(pickup_datetime) as clock, isodow(pickup_datetime) > 5 as weekend,
               ln(trip_time / trip_miles) as pace
        from read_parquet($files, union_by_name = true)
        where trip_time between 60 and 4 * 3600 and trip_miles >= 0.1
          and trip_miles / (trip_time / 3600) between 0.5 and 80
    ),
    usual as (
        select company, a, b, clock, weekend, avg(pace) as usual_pace
        from trips where month like $base group by all having count(*) >= $enough
    ),
    places as (
        select unnest($inside) as zone, 'inside' as place union all select unnest($far), 'far'
    )
    select month, s.place, count(*) as trips, sum(pace - usual_pace) / count(usual_pace) as slower
    from trips join places s on a = s.zone join places e on b = e.zone and e.place = s.place
               left join usual using (company, a, b, clock, weekend)
    group by all
"""


def main() -> int:
    started = time.monotonic()
    table = zones.load()
    groups = {
        "inside": [z.number for z in table if z.kind == zones.CHARGED],
        "far": [z.number for z in table if z.kind == zones.FREE and z.miles >= settings.FAR_MILES],
    }
    found = {}
    with duckdb.connect() as connection:
        for number in range(1, 13):
            months = [m for m in settings.months() if int(m[-2:]) == number]
            files = [str(silver.raw_file(settings.folders().raw, "apps", m)) for m in months]
            values = {"files": files, "base": f"{settings.BASE_YEAR}%", "enough": settings.MIN_BASE_TRIPS, **groups}
            for month, place, trips, slower in connection.execute(QUERY, values).fetchall():
                found[month, place] = (trips, slower)
    seconds = time.monotonic() - started

    published = {
        (r["month"], r["where"]): r for r in report.load(Path("results"))["months"] if r["who"] == "apps" and r["where"] in groups
    }
    assert found.keys() == published.keys()  # noqa: S101
    trips = max(abs(found[key][0] - published[key]["trips"]) for key in found)
    rows = analysis.month_gaps(published.values())
    gaps = {month: analysis.percent(found[month, "far"][1] - found[month, "inside"][1]) for month in rows}
    worst = max(abs(gaps[month] - rows[month]) for month in rows)
    print(f"{len(rows)} months in {seconds:.0f} s, largest difference: {worst:.6f} points and {trips} trips")
    return int(worst > 0.001 or trips > 0)


if __name__ == "__main__":
    sys.exit(main())
