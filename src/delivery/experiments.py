"""Run and report reproducible scheduling experiments."""
import argparse
import csv
import hashlib
import json
import math
import random
import statistics
from decimal import Decimal
from importlib.metadata import version
from itertools import product
from pathlib import Path
from time import perf_counter

from ortools.sat.python import cp_model

from .data import CANDIDATES_PATH, MASS_SCALE, ROOT, TIME_SCALE, load_candidates, load_json, scaled
from .heuristics import build_greedy_schedule, calculate_score, load_deliveries
from .joint_optimizer import add_starting_schedule, build_model, extract_schedule, save_checkpoint
from .neighborhood_search import options_for, schedule_fields, solve_lns_move
from .pipeline import build_windows
from .validate import ARRIVAL_HORIZON_DAYS, validate_schedule


METHODS = ("greedy", "local", "fixed", "joint_lns")
LABELS = dict(zip(METHODS, ("Greedy", "Kërkim lokal", "CP-SAT, dritare fikse", "Model i bashkuar + LNS")))
SEEDS = (7, 19, 42, 73, 101)
BUDGETS = (30, 120, 600)
STARTING_SCHEDULE = ROOT / "schedule_esa_score_fixed_windows.json"


def as_decimals(record):
    return json.loads(json.dumps(record, default=float, allow_nan=False), parse_float=Decimal)


def heuristic_schedule(selected, station_ids, windows):
    return as_decimals({
        "deliveries": selected,
        "station_windows": windows,
        "score": round(calculate_score(selected, station_ids), 9),
    })


class Trial:
    def __init__(self, data, path, method, seed, budget, workers, retain_trace=True):
        self.data = data
        self.path = path
        self.origin = perf_counter()
        self.trace = []
        self.retain_trace = retain_trace
        self.score = None
        self.schedule = None
        self.metadata = {
            "method": method, "seed": seed, "budget_seconds": budget,
            "workers": workers, "ortools_version": version("ortools"),
        }

    def elapsed(self):
        return perf_counter() - self.origin

    def accept(self, schedule, source):
        schedule = as_decimals(schedule)
        _, _, _, score, _, _ = validate_schedule(self.data, schedule)
        if self.score is not None and score <= self.score:
            return
        self.score = score
        self.schedule = schedule_fields(schedule)
        if self.retain_trace:
            self.trace.append({"seconds": self.elapsed(), "score": float(score), "source": source})
        self.write("RUNNING")

    def write(self, status, bound=None):
        save_checkpoint(
            self.path, self.data, self.schedule, scaled(self.score, MASS_SCALE),
            {
                **self.metadata,
                "complete": status != "RUNNING",
                "status": status,
                "runtime_seconds": self.elapsed(),
                "score_upper_bound": bound,
                "trace": self.trace,
            },
        )


class ExperimentTrace(cp_model.CpSolverSolutionCallback):
    def __init__(self, joint, trial, source):
        super().__init__()
        self.joint, self.trial, self.source = joint, trial, source

    def on_solution_callback(self):
        if self.value(self.joint.objective) > scaled(self.trial.score, MASS_SCALE):
            schedule, score = extract_schedule(self.joint, self.value)
            self.trial.accept({**schedule, "score": score / MASS_SCALE}, self.source)


def run_local(trial, deliveries, stations, initial, budget, seed):
    trial.accept(initial, "greedy")
    order = list(stations)
    ends = [index * 6 + 5 for index in range(len(order))]
    rng = random.Random(seed)
    stale = 0

    # The search stops after 160 unsuccessful moves or after its time cap.
    while trial.elapsed() < budget and stale < 160:
        next_order, next_ends = order.copy(), ends.copy()
        if rng.random() < 0.5:
            i, j = rng.sample(range(len(order)), 2)
            next_order[i], next_order[j] = next_order[j], next_order[i]
        else:
            i = rng.randrange(len(order))
            low = 0 if i == 0 else ends[i - 1] + 1
            high = ARRIVAL_HORIZON_DAYS if i + 1 == len(ends) else ends[i + 1] - 1
            next_ends[i] = min(high, max(low, ends[i] + rng.choice((-2, -1, -0.5, 0.5, 1, 2))))
        selected = build_greedy_schedule(deliveries, next_order, next_ends)
        score = calculate_score(selected, stations)
        if score > float(trial.score) + 1e-9:
            schedule = heuristic_schedule(selected, stations, build_windows(next_order, next_ends))
            trial.accept(schedule, "local_search")
            order, ends = next_order, next_ends
            stale = 0
        else:
            stale += 1
    return "TIME_LIMIT" if trial.elapsed() >= budget else "STALL_LIMIT"


def run_cp(trial, hint, fixed, end_time, workers, seed):
    joint = build_model(trial.data)
    add_starting_schedule(joint, trial.data, hint)
    if fixed:
        for window in hint["station_windows"]:
            station = window["station_id"]
            joint.model.add(joint.starts[station] == scaled(window["start"], TIME_SCALE))
            joint.model.add(joint.ends[station] == scaled(window["end"], TIME_SCALE))

    remaining = end_time - trial.elapsed()
    if remaining <= 0:
        return "TIME_LIMIT_BEFORE_SOLVE", None

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = remaining
    solver.parameters.num_search_workers = workers
    solver.parameters.random_seed = seed
    result = solver.solve(joint.model, ExperimentTrace(joint, trial, "cp_sat"))
    status = solver.status_name(result)
    if result in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        schedule, score = extract_schedule(joint, solver.value)
        trial.accept({**schedule, "score": score / MASS_SCALE}, "cp_sat_final")
        return status, solver.best_objective_bound / MASS_SCALE
    if result == cp_model.UNKNOWN:
        return status, None
    raise RuntimeError(solver.response_stats())


def run_lns(trial, budget, seed):
    rng = random.Random(seed)
    while budget - trial.elapsed() >= 5:
        _, _, _, _, weakest, _ = validate_schedule(trial.data, trial.schedule)
        improved = False
        for _, block in options_for("lns", trial.schedule, weakest, rng):
            remaining = budget - trial.elapsed()
            if remaining < 5:
                return
            _, candidate = solve_lns_move(trial.data, trial.schedule, block, min(10, remaining), seed)
            before = trial.score
            if candidate is not None:
                trial.accept(candidate, "lns")
            if trial.score > before:
                improved = True
                break
        if not improved:
            return


def run_trial(data, deliveries, stations, hint, method, seed, budget, workers, path):
    trial = Trial(data, path, method, seed, budget, workers if method in ("fixed", "joint_lns") else 0)
    bound = None
    if method in ("greedy", "local"):
        initial = heuristic_schedule(
            build_greedy_schedule(deliveries, stations), stations, build_windows(stations)
        )
        if method == "greedy":
            trial.accept(initial, "greedy")
            status = "HEURISTIC"
        else:
            status = run_local(trial, deliveries, stations, initial, budget, seed)
    else:
        trial.accept(hint, "saved_warm_start")
        status, bound = run_cp(
            trial, hint, method == "fixed", budget if method == "fixed" else budget * 0.75,
            workers, seed,
        )
        if method == "joint_lns" and status != "OPTIMAL":
            run_lns(trial, budget, seed)
    trial.write(status, bound)


def write_csv(path, rows):
    if not rows:
        return
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def completed_records(output):
    records = []
    for path in sorted((output / "trials").glob("*.json")):
        record = load_json(path, parse_float=float)
        if record.get("complete"):
            records.append((path.name, record))
    return records


def write_tables(output, records, configuration):
    fields = ("method", "seed", "budget_seconds", "score", "delivery_count", "runtime_seconds",
              "status", "score_upper_bound", "ortools_version")
    write_csv(output / "results.csv", [
        {**{key: record[key] for key in fields}, "file": name}
        for name, record in records
    ])

    def mean_sd(records, key):
        values = [row[key] for row in records]
        if not values:
            return None, None
        return statistics.mean(values), statistics.stdev(values) if len(values) > 1 else None

    rows = []
    for method, budget in product(METHODS, configuration["budgets"]):
        group = [r for _, r in records if r["method"] == method and r["budget_seconds"] == budget]
        score_mean, score_sd = mean_sd(group, "score")
        time_mean, time_sd = mean_sd(group, "runtime_seconds")
        count_mean, count_sd = mean_sd(group, "delivery_count")
        rows.append({
            "method": method, "budget_seconds": budget,
            "completed_seeds": len(group), "expected_seeds": len(configuration["seeds"]),
            "mean_score": score_mean, "sd_score": score_sd,
            "mean_runtime_seconds": time_mean, "sd_runtime_seconds": time_sd,
            "mean_deliveries": count_mean, "sd_deliveries": count_sd,
        })
    write_csv(output / "statistics.csv", rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pilot", action="store_true", help="2 seeds, separate 1/3/6-second pilot")
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--report-only", action="store_true", help="Plot and summarize saved results")
    args = parser.parse_args()
    if args.workers < 1:
        parser.error("--workers must be positive")

    label = "pilot" if args.pilot else "full"
    output = ROOT / "runs" / "experiments" / label
    config = {
        "kind": label, "seeds": list(SEEDS[:2] if args.pilot else SEEDS),
        "budgets": list((1, 3, 6) if args.pilot else BUDGETS),
        "workers": args.workers, "ortools_version": version("ortools"),
        "dataset_sha256": hashlib.sha256(CANDIDATES_PATH.read_bytes()).hexdigest(),
        "hint_sha256": hashlib.sha256(STARTING_SCHEDULE.read_bytes()).hexdigest(),
    }
    manifest = output / "config.json"
    if manifest.is_file():
        saved = load_json(manifest)
        if not args.report_only and saved != config:
            parser.error("Configuration differs from the saved run.")
        config = saved
    elif args.report_only:
        parser.error("There is no saved experiment for this mode.")
    else:
        output.mkdir(parents=True, exist_ok=True)
        manifest.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")

    if not args.report_only:
        data = load_candidates()
        hint = load_json(STARTING_SCHEDULE)
        deliveries, stations, _ = load_deliveries(CANDIDATES_PATH, include_index=True)
        total = len(METHODS) * len(config["seeds"]) * len(config["budgets"])
        # Complete inexpensive baselines and short trials before the longest runs.
        for index, (budget, seed, method) in enumerate(product(config["budgets"], config["seeds"], METHODS), 1):
            path = output / "trials" / f"{method}_{budget}s_seed{seed}.json"
            if path.exists() and load_json(path).get("complete"):
                continue
            print(f"[{index}/{total}] {method} | seed={seed} | cap={budget}s", flush=True)
            run_trial(data, deliveries, stations, hint, method, seed, budget, args.workers, path)
            records = completed_records(output)
            write_tables(output, records, config)
            print(f"Completed: {len(records)}/{total}", flush=True)
            if index % (len(METHODS) * len(config["seeds"])) == 0 and index < total:
                from .experiment_plots import plot_experiments
                plot_experiments(records, output, config)


    records = completed_records(output)
    write_tables(output, records, config)
    if records:
        from .experiment_plots import plot_experiments
        plot_experiments(records, output, config)

