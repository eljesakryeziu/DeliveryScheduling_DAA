"""Optimize station windows and asteroid assignments together with CP-SAT."""
import argparse
import json
import math
import os
import tempfile
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal
from importlib.metadata import version
from pathlib import Path

from ortools.sat.python import cp_model

from .data import MASS_SCALE, ROOT, TIME_SCALE, iter_opportunities, load_candidates, load_json, scaled
from .model import Opportunity, Schedule, Window
from .scoring import add_materials, empty_totals, minimum_mass
from .validate import ARRIVAL_HORIZON_DAYS, validate_schedule


HORIZON = ARRIVAL_HORIZON_DAYS * TIME_SCALE
GAP = TIME_SCALE
DEFAULT_HINT = ROOT / "schedule_esa_score_fixed_windows.json"
DEFAULT_OUTPUT = ROOT / "runs" / "joint_best.json"


@dataclass
class JointModel:
    model: cp_model.CpModel
    starts: dict
    ends: dict
    durations: dict
    choices: list
    objective: cp_model.IntVar


def build_model(data):
    model = cp_model.CpModel()
    stations = sorted({int(s) for row in data.values() for s in row})
    if not stations:
        raise ValueError("Dataseti duhet të ketë të paktën një stacion.")
    starts, ends, durations = {}, {}, {}
    intervals = []
    for station in stations:
        starts[station] = model.new_int_var(0, HORIZON, f"start_{station}")
        ends[station] = model.new_int_var(0, HORIZON, f"end_{station}")
        durations[station] = model.new_int_var(GAP, HORIZON + GAP, f"duration_{station}")
        # [start, end + GAP) enforces a full day before the next window starts.
        intervals.append(model.new_interval_var(
            starts[station], durations[station], ends[station] + GAP, f"station_{station}"
        ))
    model.add_no_overlap(intervals)

    choices = []
    per_asteroid = defaultdict(list)
    mass_terms = defaultdict(list)
    asteroid_maximum = defaultdict(lambda: [0, 0, 0])
    for asteroid, station, index, arrival, materials in iter_opportunities(data):
        time = scaled(arrival, TIME_SCALE)
        masses = tuple(scaled(amount, MASS_SCALE) for amount in materials)
        if len(masses) != 3 or any(mass < 0 for mass in masses):
            raise ValueError(f"Materiale të pavlefshme për asteroidin {asteroid}.")
        option = Opportunity(int(asteroid), int(station), index, arrival, masses)
        chosen = model.new_bool_var(f"take_{option.key}")
        model.add(starts[option.station] <= time).only_enforce_if(chosen)
        model.add(ends[option.station] >= time).only_enforce_if(chosen)
        choices.append((chosen, option))
        per_asteroid[option.asteroid].append(chosen)
        for material, mass in enumerate(masses):
            mass_terms[option.station, material].append(mass * chosen)
            row = asteroid_maximum[option.asteroid]
            row[material] = max(row[material], mass)

    for values in per_asteroid.values():
        model.add_at_most_one(values)

    # S * M cannot exceed the best total mass available for any one material.
    upper = min(sum(row[m] for row in asteroid_maximum.values()) for m in range(3))
    objective = model.new_int_var(0, upper // len(stations), "minimum_mass")
    for station in stations:
        for material in range(3):
            model.add(objective <= sum(mass_terms[station, material]))
    model.maximize(objective)
    return JointModel(model, starts, ends, durations, choices, objective)


def add_starting_schedule(joint, data, hint):
    _, _, _, score, _, _ = validate_schedule(data, hint)
    windows = {w["station_id"]: (w["start"], w["end"]) for w in hint["station_windows"]}
    if set(windows) != set(joint.starts):
        raise ValueError("Pikënisja duhet të përmbajë dritaret e të gjitha stacioneve.")

    for station, (start, end) in windows.items():
        left, right = scaled(start, TIME_SCALE), scaled(end, TIME_SCALE)
        if not 0 <= left <= right <= HORIZON:
            raise ValueError(f"Dritarja e stacionit {station} është jashtë horizontit.")
        joint.model.add_hint(joint.starts[station], left)
        joint.model.add_hint(joint.ends[station], right)
        joint.model.add_hint(joint.durations[station], right - left + GAP)

    keys = set()
    for delivery in hint["deliveries"]:
        asteroid, station = delivery["asteroid_id"], delivery["station_id"]
        index = delivery.get("opportunity_index")
        if index is None:
            rows = data[str(asteroid)][str(station)]
            index = rows.index([delivery["arrival"], *delivery["materials"]])
        keys.add((asteroid, station, index))

    for variable, option in joint.choices:
        joint.model.add_hint(variable, int(option.key in keys))
    units = scaled(score, MASS_SCALE)
    joint.model.add_hint(joint.objective, units)
    joint.model.add(joint.objective >= units)
    return units


def extract_schedule(joint, value):
    windows = tuple(
        Window(station, Decimal(value(start)) / TIME_SCALE,
               Decimal(value(joint.ends[station])) / TIME_SCALE)
        for station, start in joint.starts.items()
    )
    selected = tuple(option for flag, option in joint.choices if value(flag))
    totals = empty_totals(joint.starts)
    for option in selected:
        add_materials(totals, option.station, option.masses)
    score = minimum_mass(totals)
    if score < value(joint.objective):
        raise RuntimeError("Pikët e orarit janë nën vlerën e objektivit të solverit.")
    return Schedule(windows, selected).export(), score


def save_checkpoint(path, data, schedule, units, metadata):
    result = {
        **schedule,
        **metadata,
        "score": units / MASS_SCALE,
        "delivery_count": len(schedule["deliveries"]),
        "minimum_gap_days": 1,
    }
    payload = json.dumps(result, indent=2, ensure_ascii=False, default=float, allow_nan=False) + "\n"
    decoded = json.loads(payload, parse_float=Decimal)
    validate_schedule(data, decoded)
    if any(w["end"] > ARRIVAL_HORIZON_DAYS for w in decoded["station_windows"]):
        raise RuntimeError("Dritarja nuk mund të mbarojë pas ditës 80.")

    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent, delete=False, suffix=".tmp"
    ) as file:
        temporary = Path(file.name)
        try:
            file.write(payload)
            file.flush()
            os.fsync(file.fileno())
        except BaseException:
            file.close()
            temporary.unlink(missing_ok=True)
            raise
    try:
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


class CheckpointCallback(cp_model.CpSolverSolutionCallback):
    def __init__(self, joint, data, output, baseline, run_metadata):
        super().__init__()
        self.joint = joint
        self.data = data
        self.output = output
        self.best = baseline
        self.metadata = run_metadata

    def on_solution_callback(self):
        schedule, score = extract_schedule(self.joint, self.value)
        if score <= self.best:
            return
        save_checkpoint(self.output, self.data, schedule, score, {
            **self.metadata,
            "status": "FEASIBLE",
            "search_status": "RUNNING",
            "runtime_seconds": self.wall_time,
            "score_upper_bound": self.best_objective_bound / MASS_SCALE,
        })
        self.best = score
        print(f"U ruajt orari më i mirë: M_min = {score / MASS_SCALE:.6f}", flush=True)


def run(data, hint, output, *, seconds, workers, seed, log):
    joint = build_model(data)
    baseline = add_starting_schedule(joint, data, hint)
    metadata = {
        "model": "joint_cp_sat",
        "seed": seed,
        "workers": workers,
        "time_limit_seconds": seconds,
        "ortools_version": version("ortools"),
        "horizon_days": ARRIVAL_HORIZON_DAYS,
    }
    initial = {key: hint[key] for key in ("station_windows", "deliveries")}
    save_checkpoint(output, data, initial, baseline, {
        **metadata, "status": "STARTING_SCHEDULE", "search_status": "RUNNING",
        "runtime_seconds": 0, "score_upper_bound": None,
    })
    print(f"Pikënisja u ruajt: M_min = {baseline / MASS_SCALE:.6f} | {output}", flush=True)

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = seconds
    solver.parameters.num_search_workers = workers
    solver.parameters.random_seed = seed
    solver.parameters.log_search_progress = log
    callback = CheckpointCallback(joint, data, output, baseline, metadata)
    outcome = solver.solve(joint.model, callback)
    status = solver.status_name(outcome)
    if outcome in (cp_model.FEASIBLE, cp_model.OPTIMAL):
        schedule, units = extract_schedule(joint, solver.value)
        score_bound = solver.best_objective_bound / MASS_SCALE
        final_status = status
        if units < callback.best:
            saved = load_json(output)
            schedule = {key: saved[key] for key in ("station_windows", "deliveries")}
            units = scaled(saved["score"], MASS_SCALE)
            if status == "OPTIMAL":
                raise RuntimeError("Optimumi i solverit nuk përputhet me orarin e ruajtur.")
    elif outcome == cp_model.UNKNOWN:
        saved = load_json(output)
        schedule = {key: saved[key] for key in ("station_windows", "deliveries")}
        units = scaled(saved["score"], MASS_SCALE)
        score_bound = saved["score_upper_bound"]
        final_status = saved["status"]
    else:
        raise RuntimeError(solver.response_stats())

    save_checkpoint(output, data, schedule, units, {
        **metadata,
        "status": final_status,
        "search_status": status,
        "runtime_seconds": solver.wall_time,
        "score_upper_bound": score_bound,
    })
    print(f"Statusi i kërkimit: {status} | Koha: {solver.wall_time:.2f} s")
    print(f"M_min i ruajtur: {units / MASS_SCALE:.6f} | Kufiri i sipërm: {score_bound}")
    print(f"Skedari: {output}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hint", type=Path, default=DEFAULT_HINT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--time-limit", type=float, default=600, help="Solver seconds (default 600)")
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--quiet", action="store_true", help="Disable the CP-SAT progress log")
    parser.add_argument("--resume", action="store_true", help="Start a new search from the saved best schedule")
    args = parser.parse_args()
    if not math.isfinite(args.time_limit) or args.time_limit <= 0:
        parser.error("--time-limit must be positive and finite")
    if args.workers < 1:
        parser.error("--workers must be positive")
    if not 0 <= args.seed <= 2_147_483_647:
        parser.error("--seed must be between 0 and 2147483647")
    if args.hint.resolve() == args.output.resolve():
        parser.error("--output must differ from --hint")
    if args.resume and not args.output.is_file():
        parser.error("--resume requires an existing checkpoint at --output")
    if args.output.exists() and not args.resume:
        parser.error("Output exists. Use --resume or choose a new --output path.")

    try:
        data = load_candidates()
        hint = load_json(args.output if args.resume else args.hint)
        run(data, hint, args.output, seconds=args.time_limit, workers=args.workers,
            seed=args.seed, log=not args.quiet)
    except (OSError, ValueError, RuntimeError, KeyError) as error:
        parser.exit(1, f"Optimizimi dështoi: {error}\n")

