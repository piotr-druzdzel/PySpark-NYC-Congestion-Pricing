"""The table of the zones, and the code that made it."""

from collections import Counter
from itertools import pairwise

import numpy as np
import pytest

from congestion import settings, silver, zone_table, zones


def test_the_table_is_complete() -> None:
    table = zones.load()
    assert [z.number for z in table] == list(range(1, silver.LAST_ZONE + 1))
    assert Counter(z.kind for z in table) == {zones.CHARGED: 38, zones.EDGE: 6, zones.AIRPORT: 3, zones.FREE: 216}
    assert {z.borough for z in table if z.kind in (zones.CHARGED, zones.EDGE)} == {"Manhattan"}
    assert all((z.miles == 0) == (z.kind == zones.CHARGED) for z in table if z.kind in (zones.CHARGED, zones.AIRPORT))


def test_the_parts_cover_the_rest_of_the_city() -> None:
    table = zones.load()
    assert {z.part for z in table} == set(range(2**settings.PARTS_LOG2 + 1))
    assert all(z.kind == zones.FREE for z in table if z.part)


@pytest.mark.parametrize(
    ("number", "share", "kind"),
    [
        (4, 0.99, zones.CHARGED),
        (12, 0.78, zones.CHARGED),
        (43, 0.4, zones.EDGE),
        (74, 0.03, zones.FREE),
        (132, 0.0, zones.AIRPORT),
    ],
)
def test_kinds(number: int, share: float, kind: str) -> None:
    assert zones.classify(number, share) == kind


def square(x: float, y: float, side: float = 5280) -> np.ndarray:
    return np.array([[x, y], [x + side, y], [x + side, y + side], [x, y + side], [x, y]], dtype=float)


def test_distance_is_measured_from_border_to_border() -> None:
    dense = {n: [np.vstack([np.linspace(a, b, 50) for a, b in pairwise(square(x, 0))])]
             for n, x in ((1, 0), (2, 5280), (3, 3 * 5280))}  # fmt: skip
    away = zone_table.distances(dense, {1})
    assert away[1] == 0
    assert away[2] == pytest.approx(0, abs=0.03)
    assert away[3] == pytest.approx(2, abs=0.03)


def test_centre_of_two_pieces() -> None:
    assert zone_table.centre([square(0, 0, 2)]) == pytest.approx((1, 1))
    assert zone_table.centre([square(0, 0, 2), square(10, 0, 2)]) == pytest.approx((6, 1))


def test_a_city_is_cut_into_parts_of_equal_weight() -> None:
    centres = {n: (float(n % 8), float(n // 8) * 2) for n in range(32)}
    parts = zone_table.cut(list(centres), centres, dict.fromkeys(centres, 10), times=3)
    assert [len(part) for part in parts] == [4] * 8
    assert sorted(zone for part in parts for zone in part) == list(centres)


def test_a_heavy_zone_does_not_leave_an_empty_half() -> None:
    centres = {1: (0.0, 0.0), 2: (1.0, 0.0), 3: (2.0, 0.0)}
    assert zone_table.cut([1, 2, 3], centres, {1: 1, 2: 1, 3: 100}, times=1) == [[1, 2], [3]]


def test_thinner_outlines_keep_their_corners() -> None:
    dense = np.vstack([np.linspace(a, b, 20) for a, b in pairwise(square(0, 0))])
    assert zone_table.thinner(dense, feet=10).tolist() == square(0, 0).tolist()
