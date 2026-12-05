"""Unit, regression and small exact-instance checks."""
from decimal import Decimal
from itertools import product
from pathlib import Path

import pytest

from delivery.data import load_candidates, load_json
from delivery.fixed_optimizer import solve_fixed
from delivery.scoring import add_materials, empty_totals, minimum_mass, weakest_material
from delivery.validate import validate_schedule


ROOT = Path(__file__).resolve().parents[1]
TOLERANCE = Decimal("0.000000001")
BASELINE_SCORES = {
    "schedule.json": Decimal("3.767548"),
    "schedule_max.json": Decimal("5.152881"),
    "schedule_max_long.json": Decimal("6.048056"),
    "schedule_esa_score.json": Decimal("6.048056"),
    "schedule_esa_score_fixed_windows.json": Decimal("6.085146"),
    "schedule_340_overlap.json": Decimal("9.368590"),
}
SAVED_NAMES = sorted(set(BASELINE_SCORES) | {p.name for p in ROOT.glob("schedule*.json")})


def test_scoring_counts_materials_separately():
    totals = empty_totals([1, 2], Decimal(0))
    add_materials(totals, 1, (Decimal("1.25"), Decimal("2"), Decimal("0.75")))
    add_materials(totals, 1, (Decimal("0.75"), Decimal("0.5"), Decimal("0.25")))
    add_materials(totals, 2, (Decimal("2"), Decimal("1.5"), Decimal("2")))
    assert totals == {1: [Decimal("2"), Decimal("2.5"), Decimal("1")],
                      2: [Decimal("2"), Decimal("1.5"), Decimal("2")]}
    assert weakest_material(totals) == (Decimal("1"), 1, 3)
    assert minimum_mass(totals) == Decimal("1")


def test_empty_station_contributes_zero():
    totals = empty_totals([1, 2])
    add_materials(totals, 1, (3, 4, 5))
    assert minimum_mass(totals) == 0
    assert weakest_material(totals) == (0, 2, 1)


@pytest.fixture
def small_schedule():
    data = {"1": {"1": [[2, 1, 2, 3]]}, "2": {"2": [[5, 4, 5, 6]]}}
    schedule = {
        "score": 1,
        "delivery_count": 2,
        "station_windows": [
            {"station_id": 1, "start": 1, "end": 3},
            {"station_id": 2, "start": 4, "end": 6},
        ],
        "deliveries": [
            {"asteroid_id": 1, "station_id": 1, "opportunity_index": 0,
             "arrival": 2, "materials": [1, 2, 3]},
            {"asteroid_id": 2, "station_id": 2, "opportunity_index": 0,
             "arrival": 5, "materials": [4, 5, 6]},
        ],
    }
    return data, schedule


def test_accepts_exact_one_day_gap(small_schedule):
    data, schedule = small_schedule
    assert validate_schedule(data, schedule) == (2, 2, 2, Decimal("1"), 1, 1)


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ("overlap", "më pak se një ditë"),
        ("duplicate", "dy herë"),
        ("outside_window", "jashtë dritares"),
        ("wrong_index", "Indeks i pavlefshëm"),
        ("short_gap", "më pak se një ditë"),
    ],
)
def test_rejects_invalid_schedules(small_schedule, change, message):
    data, schedule = small_schedule
    windows = schedule["station_windows"]
    deliveries = schedule["deliveries"]
    if change == "overlap":
        windows[1]["start"] = Decimal("2.75")
    elif change == "duplicate":
        deliveries.append(dict(deliveries[0]))
    elif change == "outside_window":
        windows[0]["start"] = Decimal("2.5")
    elif change == "wrong_index":
        deliveries[0]["opportunity_index"] = 1
    elif change == "short_gap":
        windows[1]["start"] = Decimal("3.999")

    with pytest.raises(ValueError, match=message):
        validate_schedule(data, schedule)

    if change == "overlap":
        assert validate_schedule(data, schedule, allow_overlap=True)[3] == 1


@pytest.fixture(scope="module")
def candidates():
    return load_candidates()


@pytest.mark.parametrize("name", SAVED_NAMES)
def test_saved_schedule_score(candidates, name):
    schedule = load_json(ROOT / name)
    overlap = name == "schedule_340_overlap.json"
    _, _, _, score, _, _ = validate_schedule(candidates, schedule, allow_overlap=overlap)
    assert abs(score - schedule["score"]) <= TOLERANCE
    if name in BASELINE_SCORES:
        assert abs(score - BASELINE_SCORES[name]) <= TOLERANCE


def brute_force_score(data, windows):
    """Enumerate skip/assign choices and independently score each assignment."""
    options = []
    for by_station in data.values():
        choices = [None]
        for station, rows in by_station.items():
            start, end = windows[int(station)]
            for arrival, *masses in rows:
                if start <= arrival <= end:
                    choices.append((int(station), masses))
        options.append(choices)

    best = 0
    for assignment in product(*options):
        sums = [[0, 0, 0] for _ in windows]
        for choice in assignment:
            if choice is not None:
                station, masses = choice
                for material, amount in enumerate(masses):
                    sums[station - 1][material] += amount
        best = max(best, min(amount for row in sums for amount in row))
    return best


def test_cp_sat_matches_brute_force_with_six_asteroids():
    windows = {1: (1, 2), 2: (3, 4), 3: (5, 6)}
    station_windows = [
        {"station_id": station, "start": start, "end": end}
        for station, (start, end) in windows.items()
    ]
    data = {
        "1": {"1": [[1, 4, 1, 2]], "2": [[3, 1, 4, 2]]},
        "2": {"1": [[2, 1, 4, 2]], "3": [[5, 2, 4, 1]]},
        "3": {"2": [[4, 2, 1, 4]], "3": [[6, 4, 1, 2]]},
        "4": {"1": [[1, 2, 2, 4]], "2": [[3, 3, 3, 1]]},
        "5": {"2": [[4, 4, 2, 1]], "3": [[5, 1, 2, 4]]},
        "6": {"1": [[2, 1, 2, 4]], "3": [[6, 3, 2, 2]]},
    }

    expected = brute_force_score(data, windows)
    result = solve_fixed(data, station_windows, "score", seconds=5)

    assert expected > 0
    assert result["solver_status"] == "OPTIMAL"
    assert Decimal(str(result["score"])) == expected
    assert Decimal(str(result["score_upper_bound"])) == expected

