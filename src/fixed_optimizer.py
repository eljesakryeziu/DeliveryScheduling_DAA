"""Shared fixed-window model for reproducible count and score experiments."""
import json
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal
from time import perf_counter

from ortools.sat.python import cp_model

from validate_schedule import validate_schedule

MASS_SCALE = 1_000_000
SEED = 42


@dataclass(frozen=True)
class Opportunity:
    asteroid: int
    station: int
    index: int
    arrival: object
    masses: tuple

    @property
    def key(self):
        return self.asteroid, self.station, self.index

    def export(self):
        return dict(zip(
            ("asteroid_id", "station_id", "opportunity_index", "arrival", "materials"),
            (*self.key, float(self.arrival), [mass / MASS_SCALE for mass in self.masses]),
        ))


def mass_units(amount):
    units = amount * MASS_SCALE
    if units != int(units) or units < 0:
        raise ValueError(f"Sasi materiali e pavlefshme: {amount}")
    return int(units)


def eligible_opportunities(data, windows):
    bounds = {str(w["station_id"]): (w["start"], w["end"]) for w in windows}
    groups = {}
    for asteroid, stations in data.items():
        eligible = []
        for station, rows in stations.items():
            if station not in bounds:
                continue
            start, end = bounds[station]
            for index, (arrival, *materials) in enumerate(rows):
                if start <= arrival <= end:
                    eligible.append(Opportunity(
                        int(asteroid), int(station), index, arrival,
                        tuple(map(mass_units, materials)),
                    ))
        if eligible:
            groups[int(asteroid)] = eligible
    return groups


def material_totals(selected, stations):
    totals = {station: [0, 0, 0] for station in stations}
    for option in selected:
        for index, mass in enumerate(option.masses):
            totals[option.station][index] += mass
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
        for index, mass in enumerate(option.masses):
            totals[option.station][index] += mass
    return selected


def solve_fixed(data, windows, method, seconds=10, previous_deliveries=()):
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
            previous_score = min(map(min, material_totals(previous, stations).values()))
            greedy_score = min(map(min, material_totals(selected, stations).values()))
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
        initial_score = min(map(min, material_totals(selected, stations).values()))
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
        solver.parameters.random_seed = SEED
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

    score = min(map(min, material_totals(selected, stations).values())) / MASS_SCALE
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
        "seed": SEED,
        "minimum_gap_days": 1,
        "station_windows": [
            {"station_id": w["station_id"], "start": float(w["start"]), "end": float(w["end"])}
            for w in windows
        ],
        "deliveries": [o.export() for o in sorted(selected, key=lambda o: o.asteroid)],
    }
    validate_schedule(data, json.loads(json.dumps(result), parse_float=Decimal))
    return result

