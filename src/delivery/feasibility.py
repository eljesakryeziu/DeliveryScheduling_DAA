"""CP-SAT feasibility model for full coverage with configurable windows."""
import json
from collections import defaultdict
from decimal import Decimal

from ortools.sat.python import cp_model

from .data import MASS_SCALE, TIME_SCALE, iter_opportunities, scaled
from .model import Opportunity, Schedule, Window
from .scoring import add_materials, empty_totals, minimum_mass
from .validate import validate_schedule


def solve_full(data, gap, optional, time_limit, workers):
    gap_ticks = scaled(gap, TIME_SCALE)
    stations = sorted({int(s) for row in data.values() for s in row})
    candidates = [
        (Opportunity(int(a), int(s), i, t, tuple(scaled(m, MASS_SCALE) for m in masses)),
         scaled(t, TIME_SCALE))
        for a, s, i, t, masses in iter_opportunities(data)
    ]
    horizon = max((t for _, t in candidates), default=0)
    model = cp_model.CpModel()
    starts, ends, active = {}, {}, {}
    intervals = []
    by_asteroid = defaultdict(list)
    by_station = defaultdict(list)
    variables = []

    for station in stations:
        starts[station] = model.new_int_var(0, horizon, f"start_{station}")
        ends[station] = model.new_int_var(0, horizon, f"end_{station}")
        active[station] = model.new_bool_var(f"active_{station}")
        duration = model.new_int_var(gap_ticks, horizon + gap_ticks, f"duration_{station}")
        intervals.append(model.new_optional_interval_var(
            starts[station], duration, ends[station] + gap_ticks,
            active[station], f"interval_{station}",
        ))
        if not optional:
            model.add(active[station] == 1)

    model.add_no_overlap(intervals)
    for option, arrival in candidates:
        station = option.station
        chosen = model.new_bool_var(f"use_{option.key}")
        model.add_implication(chosen, active[station])
        model.add(starts[station] <= arrival).only_enforce_if(chosen)
        model.add(ends[station] >= arrival).only_enforce_if(chosen)
        by_asteroid[option.asteroid].append(chosen)
        by_station[station].append(chosen)
        variables.append((chosen, option))

    for asteroid in data:
        model.add_exactly_one(by_asteroid[int(asteroid)])
    for station in stations:
        model.add(sum(by_station[station]) >= 1).only_enforce_if(active[station])

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = time_limit
    solver.parameters.num_search_workers = workers
    solver.parameters.random_seed = 42
    outcome = solver.solve(model)
    status = solver.status_name(outcome)
    if outcome in (cp_model.INFEASIBLE, cp_model.UNKNOWN):
        return status, solver.wall_time, None
    if outcome not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        raise RuntimeError(solver.response_stats())

    windows = sorted(
        (
            Window(station, Decimal(solver.value(starts[station])) / TIME_SCALE,
                   Decimal(solver.value(ends[station])) / TIME_SCALE)
            for station in stations if solver.boolean_value(active[station])
        ),
        key=lambda w: (w.start, w.end, w.station_id),
    )
    selected = tuple(option for var, option in variables if solver.boolean_value(var))
    totals = empty_totals(stations)
    for option in selected:
        add_materials(totals, option.station, option.masses)
    result = {
        **Schedule(tuple(windows), selected).export(),
        "status": status,
        "score": minimum_mass(totals) / MASS_SCALE,
        "delivery_count": len(selected),
        "minimum_gap_days": float(gap),
        "unused_station_ids": sorted(set(stations) - {w.station_id for w in windows}),
    }
    decoded = json.loads(json.dumps(result), parse_float=Decimal)
    validate_schedule(data, decoded, minimum_gap=gap)
    if {o.asteroid for o in selected} != {int(a) for a in data}:
        raise RuntimeError("Orari nuk i përfshin të gjithë asteroidët.")
    return status, solver.wall_time, result

