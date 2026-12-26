# Did New York's congestion charge make traffic faster?

[![CI](https://github.com/piotr-druzdzel/PySpark-NYC-Congestion-Pricing/actions/workflows/ci.yml/badge.svg)](https://github.com/piotr-druzdzel/PySpark-NYC-Congestion-Pricing/actions/workflows/ci.yml)
![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue)
![PySpark 4.3](https://img.shields.io/badge/pyspark-4.3-orange)

Since 5 January 2025 most cars pay $9 to enter Manhattan south of 60th Street during the day. This project asks the taxis whether the streets got faster. It takes **1.09 billion trips** with Uber, Lyft and yellow taxis from January 2023 to October 2026 and compares them with the same kinds of trips in 2024, the last year without the charge.

A PySpark pipeline turns 25 GB of public trip records into the results and pictures on this page, on a laptop in about six minutes.

![Line chart by month, 2023 to 2026. In 2023 the charged area stays close to 16 other parts of the city, never more than about 2 % away from zero. From January to April 2025 it is 4 to 5 % ahead, far above all of them. The lead shrinks until November 2025, comes back to about 2 % in the winter, and from May 2026 on the area is 2.5 to 4 % behind, below almost all other parts.](images/over-time.png)

## In short

<!-- BEGIN generated:in-short -->
- **At first, yes.** From January to June 2025 the charged area was 3.6 % ahead: since 2024, its trips had gained that much more speed than trips far away. None of 16 other parts of the city was ahead by more than 1.4 %.
- **It did not last.** In the second half of 2025 the lead was down to 0.9 %, too small to tell from chance. From July to October 2026 the area was 3.0 % behind, further than any other part of the city.
- **It is not that more vehicles come in.** From January to October 2026, 4 % fewer entered the area per day than in the same months of 2025.
- **A passenger hardly notices.** The average app trip within the area took 14.9 minutes in 2024, 14.6 in 2025 and 15.3 in 2026 (January to October).
<!-- END generated:in-short -->

All of this is about speed only. The charge has other aims, too, such as money for the subway and fewer cars, so this is no verdict on the charge as a whole.

## What is compared with what

Take an Uber from Penn Station to the East Village at 5 pm on a weekday in March 2025. Its time per mile is compared with the average of all Uber trips between these two zones, at this hour, on weekdays in March 2024. Company, route, hour, kind of day and month are the same, so it does not matter if people take other trips now than they did before. The main result uses Uber and Lyft; the yellow taxis serve as a check, because hardly any of them drive far from the centre.

Traffic also changes for reasons that have nothing to do with the charge, like the weather, holidays or the economy. So the same is done for trips that start and end at least five miles away from the charged area, airports left out. The difference between the two is the number on this page: **+3.6 % means that trips in the charged area gained 3.6 % more speed than trips far away.**

How far does such a number move just like that? To find out, the rest of the city is cut into 16 parts in which about the same number of trips start, and the trips within each part are measured in the same way. If the charge matters, the charged area has to move further than they do. The year 2023 is one more test: nobody paid, so nothing should show.

<!-- BEGIN generated:periods -->
| Period | Charged area | 16 other parts, average | lowest to highest | Margin | Beyond chance? |
|---|--:|--:|--:|--:|---|
| January to June 2023 | **+1.0 %** | −0.4 % | −2.1 % to +0.9 % | ± 1.6 | no |
| July to December 2023 | **−0.4 %** | −0.4 % | −1.5 % to +0.2 % | ± 1.0 | no |
| January to June 2025 | **+3.6 %** | +0.3 % | −0.5 % to +1.4 % | ± 1.3 | yes |
| July to December 2025 | **+0.9 %** | 0.0 % | −1.2 % to +0.9 % | ± 1.4 | no |
| January to June 2026 | **−0.3 %** | +0.2 % | −1.3 % to +2.3 % | ± 2.0 | no |
| July to October 2026 | **−3.0 %** | −0.1 % | −1.9 % to +1.2 % | ± 2.0 | yes |
<!-- END generated:periods -->

The margin says how far one more part of the city without a charge would stray from the average at most, in 95 of 100 cases.

## Where and when

![Two maps of Manhattan south of 60th Street. From January to June 2025 all zones are blue, which means faster, most of all in the north-west. From July to October 2026 nearly all are orange, which means slower, most of all between 14th and 34th Street; most zones along 60th Street are close to zero.](images/maps.png)

<!-- BEGIN generated:places -->
- **The gain was everywhere.** From January to June 2025, all 38 zones of the area were ahead, from Gramercy (+2.1 %) to Clinton West (+5.8 %).
- **The loss came in spring 2026.** Between March and May the difference fell from +2.2 % to −3.1 %. In June all 38 zones were behind.
- **Since July it is largest around Union Square:** Flatiron (−5.4 %), Union Sq (−5.4 %), Gramercy (−5.4 %), East Village (−5.1 %). Three zones at 60th Street are level again: Midtown North (+0.6 %), Clinton West (+0.4 %), Sutton Place/Turtle Bay North (+0.2 %).
<!-- END generated:places -->

By the hour in which a trip starts:

<!-- BEGIN generated:hours -->
|  | 6–9 h | 9–12 h | 12–15 h | 15–18 h | 18–21 h | 21–24 h |
|---|--:|--:|--:|--:|--:|--:|
| January to June 2025, Monday to Friday | +1.7 % | +3.1 % | +4.0 % | +4.5 % | +3.6 % | +2.8 % |
| January to June 2025, weekend | +1.7 % | +2.5 % | +3.7 % | +5.8 % | +6.6 % | +4.8 % |
| July to October 2026, Monday to Friday | −1.4 % | −2.9 % | −4.1 % | −4.6 % | −2.9 % | −4.3 % |
| July to October 2026, weekend | −2.2 % | −2.8 % | −2.1 % | −1.4 % | −2.0 % | −2.5 % |
<!-- END generated:hours -->

In 2025 the gain was largest when the streets are slowest: on weekday afternoons and weekend evenings, when an app trip in the area makes 7 to 8 miles per hour. On weekdays the late afternoon, which had gained most, also lost most in 2026.

## Fewer vehicles, slower trips

![Two line charts by month, January to October. Left: 431,000 to 500,000 vehicles entered the area per day in 2026, fewer than in 2025 in every month. Right: the speed of app trips inside the area against 2024. It was up to 5 % higher in 2025 and 0 to 7 % lower in 2026.](images/cars-and-speed.png)

In every month of 2026 the cameras at the entrances counted fewer vehicles than a year before, and still the trips got slower. The right-hand picture shows the plain change against 2024. In January and February 2026 the whole city was that slow; since May it is the charged area above all.

The trip records show where and when, but not why. Two projects of the city give road space in the middle of this area to buses. Madison Avenue got [double bus lanes between 23rd and 42nd Street](https://www.nyc.gov/mayors-office/news/2026/07/fast-buses--faster-commutes--mayor-mamdani-completes-madison-and.html), finished in July 2026, which leave one lane for general traffic. And in June the city restarted its work on a [busway along 34th Street](https://www.nyc.gov/mayors-office/news/2026/06/mayor-mamdani-advances-34th-street-busway-in-manhattan.html). But the trips were already slower in May, and in every zone by June. How much of the loss these projects explain is a question that this analysis cannot answer. It also does not show what they are made for: the riders of buses do not appear in these data.

## Does the result hold?

The main result, and ten other ways to measure it:

<!-- BEGIN generated:robustness -->
| Way of measuring | 2023 H1 | 2023 H2 | 2025 H1 | 2025 H2 | 2026 H1 | 2026 H2 |
|---|--:|--:|--:|--:|--:|--:|
| **Main result** | **+1.0 %** | **−0.4 %** | **+3.6 %** | **+0.9 %** | **−0.3 %** | **−3.0 %** |
| Only Uber | +1.2 % | −0.2 % | +3.4 % | +0.7 % | −0.3 % | −2.7 % |
| Only Lyft | +0.5 % | −1.0 % | +4.1 % | +1.5 % | −0.2 % | −3.4 % |
| Only yellow taxis, against uptown Manhattan | +4.6 % | +0.6 % | +4.3 % | +1.4 % | −0.3 % | −2.8 % |
| Against trips nearby | +1.1 % | −0.1 % | +3.0 % | +0.7 % | −0.6 % | −2.6 % |
| Against uptown Manhattan | +2.7 % | +0.3 % | +3.7 % | +1.3 % | −0.8 % | −2.7 % |
| Duration of the trip instead of speed | +1.3 % | −0.3 % | +2.9 % | −0.4 % | −2.4 % | −5.0 % |
| Weekdays | +1.2 % | −0.7 % | +3.2 % | +0.6 % | −0.5 % | −3.4 % |
| Weekends | +0.5 % | +0.2 % | +4.4 % | +1.8 % | 0.0 % | −2.3 % |
| Hours with the full charge | +1.0 % | −0.3 % | +3.9 % | +1.1 % | −0.1 % | −2.9 % |
| Night, with the reduced charge | +1.2 % | −0.7 % | +2.9 % | +0.5 % | −1.1 % | −3.3 % |
<!-- END generated:robustness -->

Plus always means better: more speed or less time. All rows show the loss of 2026, and all but one show the gain of early 2025 and its end. Two things deserve a closer look:

- **Uptown Manhattan is the weaker comparison.** The charged area was ahead of it even in early 2023, when nobody paid. For the yellow taxis that lead was as large as the one of early 2025, so their row says nothing about a gain. That is why the main result uses trips far away.
- **Measured by duration, the gain is smaller and the loss larger.** Trips far away have become shorter between the same two zones, by about 1 % in 2025 and by 2 to 3 % in 2026, which saves them time. In the charged area the distances are what they were.

<!-- BEGIN generated:agreement -->
The MTA, which runs the charge, measured the speed on the roads with GPS data until October 2025. Month by month the two measurements rise and fall together (correlation 0.85 on weekdays and 0.86 at weekends), but the trips gained less than the roads: +1.3 % against +4.4 % on weekdays, +3.4 % against +6.2 % at weekends, both compared with 2024 directly. One reason may be that the MTA's figures include the highways along the rivers.
<!-- END generated:agreement -->

Two other studies also find a gain at first. One with [data from Google Maps](https://www.nber.org/papers/w33584) puts it at 11 % on the roads of the area, much more than the trips show. The other, by [TransitLab](https://docs.transitlab.nyc/methods/congestion-pricing-cars/), works with the same trip records in another way: about 2 % faster in 2025, and nothing left of it in 2026.

## The pipeline

```mermaid
%%{init: {"flowchart": {"wrappingWidth": 260, "minNodeWidth": 50, "rankSpacing": 30, "nodeSpacing": 26, "diagramPadding": 8}}}%%
flowchart LR
    apps[/"Uber and Lyft<br/>46 files"/] --> clean
    yellow[/"yellow taxis<br/>46 files"/] --> clean
    clean["<b>clean</b><br/>one table,<br/>8 rules,<br/>5.9 GB"] --> compare["<b>compare</b><br/>every trip<br/>against 2024,<br/>12 joins"]
    compare --> analyse["<b>analyse</b><br/>sums of 0.1 GB<br/>to small tables"]
    entries[/"vehicles that<br/>enter the area"/] --> analyse
    analyse --> figures["<b>figures</b>"]
    analyse --> readme["<b>readme</b>"]
    figures ~~~ pad["............."]:::pad
    classDef pad fill:none,stroke:none,color:transparent
```

- **One month is one unit of work.** Every month of every source is cleaned on its own. A second run only cleans months that are new or whose file has changed, and a run that was cut off goes on where it stopped.
- **Two sources with changing files become one table.** Number types changed in 2023, the column for the charge came in 2025, and yellow taxis use other names than the apps. So each month is read with its own schema and cast into the common one.
- **Quality is counted on the way.** A trip that cannot be used is counted under the first rule it breaks. Spark collects these counts while it writes the good trips (`Observation`), so there is no second pass over the data.
- **Twelve small joins instead of a big one.** The comparison joins a billion trips with 9.7 million averages of 2024. But a trip in March only ever needs March. So the work falls apart into twelve joins, and the averages of a single month are few enough to be sent to every task (broadcast). The trips never leave the task that reads them:

<!-- BEGIN generated:joins -->
| The comparison as | Time | Shuffled | Spilled to disk |
|---|--:|--:|--:|
| One join over all months, as Spark plans it on its own (sort-merge) | 4 min 29 s | 29.2 GB | 18.4 GB |
| Twelve joins, one per calendar month (broadcast) | 2 min 49 s | 3.4 GB | nothing |
<!-- END generated:joins -->

- **Two summaries in one pass.** The sums by route and the sums by hour come from the same reading of the trips (`GROUPING SETS`).
- **The same result every time.** Two complete runs give the same tables, byte for byte. `congestion readme` writes the tables and the summary of this page from them, and CI fails if they do not match.

**Does it need Spark?** For this result on one computer, no. [`check_with_duckdb.py`](tools/check_with_duckdb.py) repeats the main result in SQL, written separately and straight from the raw files. On the same laptop it takes 15 seconds and finds the same number of trips and the same difference in all 34 months. Spark pays off when the data outgrow one machine: the transformations could stay as they are, only the paths are local here.

### What was left out

<!-- BEGIN generated:quality -->
|  | Uber and Lyft | Yellow taxis |
|---|--:|--:|
| All trips in the files | 927,436,114 | 166,148,041 |
| − starts or ends outside of the city, or nobody knows where | 40,263,023 | 1,649,608 |
| − refund or cancelled trip | 0 | 2,176,973 |
| − shorter than one minute | 77,468 | 2,496,282 |
| − longer than four hours | 7,125 | 80,582 |
| − shorter than 0.1 miles | 282,749 | 3,348,532 |
| − slower than 0.5 or faster than 80 mph | 7,225 | 44,196 |
| − dated in another month than its file | 0 | 1,550 |
| − a value is missing | 0 | 0 |
| **Trips used** | **886,798,524** (96%) | **156,350,318** (94%) |
<!-- END generated:quality -->

A trip can only be compared if there were at least five of its kind in 2024. That holds for 96 % of the app trips in the charged area and for 86 % of those far away.

## Run it

It needs [uv](https://docs.astral.sh/uv/) and Java 17 or 21; the full run also needs 35 GB of disk and 10 GB of free memory.

```bash
git clone https://github.com/piotr-druzdzel/PySpark-NYC-Congestion-Pricing.git
cd PySpark-NYC-Congestion-Pricing

uv run congestion figures   # the pictures, from the tables in results/
uv run congestion all       # everything, from the download to this page
uv run pytest               # the tests, about 20 seconds
```

| Step | From | To | Time |
|---|---|---|--:|
| `download` | the city and the MTA | 25 GB in 95 files | about 10 min |
| `clean` | 1.09 billion trips | 1.04 billion trips, 5.9 GB | 3 min 15 s |
| `compare` | the clean trips | sums by route and by hour, 0.1 GB | 2 min 54 s |
| `analyse` | the sums | eight tables, 0.5 MB | 8 s |

Measured on a laptop (Apple M5 Pro) with 10 cores and 8 GB for Spark. `CONGESTION_CORES`, `CONGESTION_MEMORY` and `CONGESTION_DATA`, the folder for the data, change that.

The tests build an invented city whose files look like the real ones. Trips in its charged area are 10 % faster in 2025 and need 5 % more time in 2026. The pipeline has to find these effects to within one point, and DuckDB has to agree with it. Other tests feed it broken lines of every kind and count them, and one reads Spark's plan and makes sure that the trips are never shuffled.

## Limits

- **Only taxis and app cars.** Private cars, trucks and buses may have gained more or less.
- **Nobody knows how fast the streets would be without the charge.** The comparison removes what happens in the whole city, but not what happens only in its centre, like street works or the football World Cup in June and July 2026.
- **The records name 263 zones, not streets.** They also do not say which zones are charged, but the trips tell: if a trip starts and ends in the same zone and pays, the zone is inside. That gives 38 zones. Six more are cut by the border and count for neither side.
- **A difference of one percent says little.** That is how far the area was ahead in early 2023, without any charge.

## Project structure

```
src/congestion/     one module per step: download, silver (clean), gold (compare), analysis, figures, report
  reference/        the taxi zones and what each means for the charge, the outline of Manhattan, the speeds of the MTA
tools/              the comparison of the joins and the check with DuckDB
tests/              the invented city and the tests
results/            the tables behind every number and picture on this page
images/             the pictures
```

## Data and license

- Trips and zones: [TLC Trip Record Data](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page) of the New York City Taxi and Limousine Commission.
- Vehicles entering the area: [MTA Congestion Relief Zone Vehicle Entries](https://data.ny.gov/d/t6yz-b64h).
- The MTA's speeds: [first evaluation report](https://www.mta.info/document/195631), January 2026, pages 32 and 33.
- Code: [MIT](LICENSE).
