from decimal import Decimal

import pytest

from delivery.data import ROOT, load_candidates, load_json
from delivery.validate import gap_summary, station_gaps, validate_schedule
from delivery.windows import tighten_windows

D = Decimal


def one_delivery(arrival):
    data = {"1": {"1": [[arrival, 1, 2, 3]]}}
    schedule = {
        "score": 1,
        "station_windows": [{"station_id": 1, "start": 79, "end": 81}],
        "deliveries": [
            {"asteroid_id": 1, "station_id": 1, "arrival": arrival, "materials": [1, 2, 3]}
        ],
    }
    return data, schedule


def test_arrival_at_day_80_is_allowed():
    data, schedule = one_delivery(D("80"))
    assert validate_schedule(data, schedule)[0] == 1


@pytest.mark.parametrize("allow_overlap", [False, True])
def test_rejects_arrival_after_day_80_even_inside_its_window(allow_overlap):
    data, schedule = one_delivery(D("80.001"))
    with pytest.raises(ValueError, match="0–80"):
        validate_schedule(data, schedule, allow_overlap)


def test_tightens_to_extrema_and_removes_unused_window():
    windows = [
        {"station_id": 1, "start": 1, "end": 5},
        {"station_id": 2, "start": 6, "end": 8},
        {"station_id": 3, "start": 9, "end": 10},
    ]
    schedule = {
        "station_windows": windows,
        "unused_station_ids": [],
        "deliveries": [
            {"station_id": 1, "arrival": D("4.952")},
            {"station_id": 1, "arrival": D("3.500")},
            {"station_id": 2, "arrival": D("6.000")},
        ],
    }
    result = tighten_windows(schedule)
    assert result["station_windows"] == [
        {"station_id": 1, "start": D("3.500"), "end": D("4.952")},
        {"station_id": 2, "start": D("6.000"), "end": D("6.000")},
    ]
    assert result["unused_station_ids"] == [3]
    assert schedule["station_windows"][0]["start"] == 1
    assert list(station_gaps(result["station_windows"])) == [(1, 2, D("1.048"))]
    assert "Marzhi" in gap_summary(result)
    assert "0.048 ditë" in gap_summary(result)
    assert "eksperiment" in gap_summary(result, allow_overlap=True)


def test_main_schedule_tightening_preserves_score_and_deliveries():
    data = load_candidates()
    schedule = load_json(ROOT / "schedule_esa_score_fixed_windows.json")
    tight = tighten_windows(schedule)
    assert tight["deliveries"] == schedule["deliveries"]
    assert validate_schedule(data, tight) == validate_schedule(data, schedule)
    gaps = [gap for _, _, gap in station_gaps(tight["station_windows"])]
    assert min(gaps) == D("1.048")
    assert max(gaps) == D("1.825")

