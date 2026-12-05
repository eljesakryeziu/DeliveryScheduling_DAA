"""Shared fixed-window model for reproducible count and score experiments."""
import json
from collections import defaultdict
from decimal import Decimal
from time import perf_counter

from ortools.sat.python import cp_model

from .data import MASS_SCALE, iter_opportunities, scaled
from .model import Opportunity, Schedule, Window
from .scoring import add_materials, empty_totals, minimum_mass
from .validate import validate_schedule

SEED = 42


def mass_units(amount):
    units = scaled(amount, MASS_SCALE)
    if units < 0:
        raise ValueError(f"Sasi materiali e pavlefshme: {amount}")
    return int(units)


def eligible_opportunities(data, windows):
    bounds = {str(w["station_id"]): (w["start"], w["end"]) for w in windows}
    groups = defaultdict(list)
    for asteroid, station, index, arrival, materials in iter_opportunities(data):
        if station in bounds and bounds[station][0] <= arrival <= bounds[station][1]:
            groups[int(asteroid)].append(Opportunity(
                int(asteroid), int(station), index, arrival, tuple(map(mass_units, materials))
            ))
    return groups


def material_totals(selected, stations):
    totals = empty_totals(stations)
    for option in selected:
        add_materials(totals, option.station, option.masses)
    return totals


def greedy(groups, stations):
    totals = material_totals([], stations)
    selected = []
    for asteroid in sorted(groups, key=lambda a: (len(groups[a]), a)):
        def priority(option):
            row = totals[option.station]
            return (
                min(row),
                -min(a + b for a, b in zip(row, option.masses)),
                -sum(option.masses),
                option.station,
                option.index,
            )

        option = min(groups[asteroid], key=priority)
        selected.append(option)
        add_materials(totals, option.station, option.masses)
    return selected


def solve_fixed(data, windows, method, seconds=10, previous_deliveries=(), *, seed=SEED):
    """Time includes filtering, model construction and solving, excluding disk I/O."""
    start = perf_counter()
    groups = eligible_opportunities(data, windows)
    stations = sorted({int(station) for row in data.values() for station in row})
    selected = greedy(groups, stations)
    status = "HEURISTIC"
    score_bound = None
    delivery_bound = len(groups)
    if method in {"count", "score"}:
        candidates = [option for options in groups.values() for option in options]
        by_key = {option.key: option for option in candidates}
        previous = [
            by_key[(d["asteroid_id"], d["station_id"], d["opportunity_index"])]
            for d in previous_deliveries
        ]
        if previous:
            if len({o.asteroid for o in previous}) != len(previous):
                raise ValueError("Orari fillestar ka asteroidë të përsëritur.")
            previous_score = minimum_mass(material_totals(previous, stations))
            greedy_score = minimum_mass(material_totals(selected, stations))
            if (method == "score" or len(previous) == delivery_bound) and previous_score > greedy_score:
                selected = previous

        model = cp_model.CpModel()
        variables = {option.key: model.new_bool_var(f"use_{option.key}") for option in candidates}
        for options in groups.values():
            chosen = [variables[o.key] for o in options]
            if method == "count":
                # With fixed windows and no station capacity limit, every eligible
                # asteroid can independently receive exactly one assignment.
                model.add_exactly_one(chosen)
            else:
                model.add_at_most_one(chosen)

        terms = defaultdict(list)
        for option in candidates:
            for index, mass in enumerate(option.masses):
                terms[option.station, index].append(mass * variables[option.key])

        upper = sum(max(max(o.masses) for o in group) for group in groups.values())
        initial_score = minimum_mass(material_totals(selected, stations))
        minimum = model.new_int_var(initial_score, upper, "minimum_mass")
        for station in stations:
            for index in range(3):
                model.add(minimum <= sum(terms[station, index]))

        keys = {option.key for option in selected}
        for key, var in variables.items():
            model.add_hint(var, int(key in keys))
        model.add_hint(minimum, initial_score)
        model.maximize(minimum)

        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = seconds
        solver.parameters.num_search_workers = 1
        solver.parameters.random_seed = seed
        outcome = solver.solve(model)
        status = solver.status_name(outcome)
        if outcome in (cp_model.FEASIBLE, cp_model.OPTIMAL):
            selected = [o for o in candidates if solver.boolean_value(variables[o.key])]
            score_bound = solver.best_objective_bound / MASS_SCALE
        elif outcome != cp_model.UNKNOWN:
            raise RuntimeError(solver.response_stats())
        # For UNKNOWN, retain the verified starting schedule and report solver status.
    elif method != "greedy":
        raise ValueError(f"Metodë e panjohur: {method}")

    score = minimum_mass(material_totals(selected, stations)) / MASS_SCALE
    result = {
        "method": method,
        "solver_status": status,
        "score": score,
        "score_upper_bound": score_bound,
        "delivery_count": len(selected),
        "delivery_upper_bound_fixed_windows": delivery_bound,
        "eligible_opportunities": sum(map(len, groups.values())),
        "runtime_seconds": perf_counter() - start,
        "solver_time_limit_seconds": None if method == "greedy" else seconds,
        "seed": seed,
        "minimum_gap_days": 1,
        **Schedule(
            tuple(Window(w["station_id"], w["start"], w["end"]) for w in windows),
            tuple(sorted(selected, key=lambda option: option.asteroid)),
        ).export(),
    }
    validate_schedule(data, json.loads(json.dumps(result), parse_float=Decimal))
    return result

