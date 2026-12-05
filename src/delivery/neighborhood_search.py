"""Explore smaller neighborhoods around a verified delivery schedule."""
import argparse
import json
import math
import random
from decimal import Decimal
from importlib.metadata import version
from pathlib import Path
from time import perf_counter

from ortools.sat.python import cp_model

from .data import MASS_SCALE, ROOT, TIME_SCALE, load_candidates, load_json, scaled
from .fixed_optimizer import eligible_opportunities, solve_fixed
from .joint_optimizer import add_starting_schedule, build_model, extract_schedule, save_checkpoint
from .validate import ARRIVAL_HORIZON_DAYS, validate_schedule


def schedule_fields(record):
    return {key: record[key] for key in ("score", "station_windows", "deliveries")}


def decimal_json(record):
    return json.loads(json.dumps(record, default=float, allow_nan=False), parse_float=Decimal)


def ordered_windows(schedule):
    return sorted(schedule["station_windows"], key=lambda row: row["start"])


def delivery_keys(data, deliveries):
    keys = set()
    for item in deliveries:
        asteroid, station = item["asteroid_id"], item["station_id"]
        index = item.get("opportunity_index")
        if index is None:
            rows = data[str(asteroid)][str(station)]
            index = rows.index([item["arrival"], *item["materials"]])
        keys.add((asteroid, station, index))
    return keys


def solve_lns_move(data, incumbent, neighborhood, seconds, seed):
    joint = build_model(data)
    add_starting_schedule(joint, data, incumbent)

    for window in incumbent["station_windows"]:
        station = window["station_id"]
        if station not in neighborhood:
            joint.model.add(joint.starts[station] == scaled(window["start"], TIME_SCALE))
            joint.model.add(joint.ends[station] == scaled(window["end"], TIME_SCALE))

    # Asteroids allocated outside the neighborhood keep their exact delivery.
    # Unassigned asteroids can be used in the released stations.
    chosen = delivery_keys(data, incumbent["deliveries"])
    frozen_asteroids = {asteroid for asteroid, station, _ in chosen if station not in neighborhood}
    for flag, option in joint.choices:
        if option.station not in neighborhood or option.asteroid in frozen_asteroids:
            joint.model.add(flag == int(option.key in chosen))

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = seconds
    solver.parameters.num_search_workers = 1
    solver.parameters.random_seed = seed
    status = solver.solve(joint.model)
    name = solver.status_name(status)
    if status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        schedule, score = extract_schedule(joint, solver.value)
        return name, {**schedule, "score": score / MASS_SCALE}
    if status == cp_model.UNKNOWN:
        return name, None
    raise RuntimeError(solver.response_stats())


def boundary_moves(windows, weakest, rng):
    moves = []
    shifts = tuple(map(Decimal, ("-1", "-0.5", "-0.25", "0.25", "0.5", "1")))
    for index in range(len(windows) - 1):
        first, second = windows[index:index + 2]
        stations = (first["station_id"], second["station_id"])
        for delta in shifts:
            candidate = [dict(window) for window in windows]
            candidate[index]["end"] += delta
            candidate[index + 1]["start"] += delta
            if any(not 0 <= w["start"] <= w["end"] <= ARRIVAL_HORIZON_DAYS for w in candidate):
                continue
            label = f"shift {stations[0]}/{stations[1]} by {delta:+} days"
            moves.append((weakest not in stations, 1, rng.random(), label, candidate))

        candidate = [dict(window) for window in windows]
        candidate[index]["station_id"], candidate[index + 1]["station_id"] = stations[::-1]
        label = f"swap {stations[0]}/{stations[1]}"
        moves.append((weakest not in stations, 0, rng.random(), label, candidate))

    # Interleave shift and swap candidates so short runs exercise both.
    return sorted(moves, key=lambda row: (row[0], row[2]))


def solve_boundary_move(data, incumbent, windows, seconds, seed):
    groups = eligible_opportunities(data, windows)
    available = {option.key for options in groups.values() for option in options}
    old_keys = delivery_keys(data, incumbent["deliveries"])
    hints = [
        {"asteroid_id": a, "station_id": s, "opportunity_index": i}
        for a, s, i in sorted(old_keys & available)
    ]
    result = solve_fixed(data, windows, "score", seconds=seconds, previous_deliveries=hints, seed=seed)
    return result["solver_status"], schedule_fields(result)


def options_for(method, incumbent, weakest, rng):
    windows = ordered_windows(incumbent)
    if method == "boundary":
        ordered_moves = boundary_moves(windows, weakest, rng)
        # Start with at least one of each type when both exist.
        swap = next((row for row in ordered_moves if row[1] == 0), None)
        shift = next((row for row in ordered_moves if row[1] == 1), None)
        picks = [row for row in (shift, swap) if row is not None]
        return [(row[3], row[4]) for row in picks + [r for r in ordered_moves if r not in picks]]

    station_order = [window["station_id"] for window in windows]
    blocks = [
        tuple(station_order[position:position + size])
        for size in (2, 3)
        for position in range(len(station_order) - size + 1)
    ]
    rng.shuffle(blocks)
    blocks.sort(key=lambda block: (weakest not in block, -len(block)))
    return [(f"release {','.join(map(str, block))}", set(block)) for block in blocks]


def search(data, initial, method, output, trials, seconds, seed):
    _, _, _, baseline, weakest, _ = validate_schedule(data, initial)
    incumbent = schedule_fields(initial)
    best = baseline
    accepted = 0
    logs = []
    rng = random.Random(seed)
    started = perf_counter()
    metadata = {
        "method": method,
        "seed": seed,
        "workers": 1,
        "seconds_per_try": seconds,
        "ortools_version": version("ortools"),
        "baseline_score": float(baseline),
    }
    save_checkpoint(output, data, incumbent, scaled(best, MASS_SCALE), {
        **metadata, "status": "STARTING_SCHEDULE", "accepted_moves": accepted,
        "runtime_seconds": 0,
    })

    attempt = 0
    while attempt < trials:
        improved = False
        for label, move in options_for(method, incumbent, weakest, rng):
            if attempt == trials:
                break
            attempt += 1
            tick = perf_counter()
            if method == "lns":
                status, candidate = solve_lns_move(data, incumbent, move, seconds, seed)
            else:
                status, candidate = solve_boundary_move(data, incumbent, move, seconds, seed)

            score = None
            candidate_weakest = None
            if candidate is not None:
                candidate = decimal_json(candidate)
                _, _, _, score, candidate_weakest, _ = validate_schedule(data, candidate)

            success = score is not None and score > best
            logs.append({
                "attempt": attempt, "move": label, "solver_status": status,
                "score": float(score) if score is not None else None,
                "accepted": success, "runtime_seconds": perf_counter() - tick,
            })
            display_score = f"{score:.6f}" if score is not None else "-"
            print(f"{attempt}/{trials} | {label} | {status} | M_min={display_score}"
                  + (" | u pranua" if success else ""), flush=True)
            if success:
                incumbent, best, weakest = candidate, score, candidate_weakest
                accepted += 1
                save_checkpoint(output, data, incumbent, scaled(best, MASS_SCALE), {
                    **metadata, "status": "IMPROVED", "accepted_moves": accepted,
                    "runtime_seconds": perf_counter() - started,
                })
                improved = True
                break

        if not improved:
            break

    elapsed = perf_counter() - started
    save_checkpoint(output, data, incumbent, scaled(best, MASS_SCALE), {
        **metadata, "status": "IMPROVED" if accepted else "NO_IMPROVEMENT",
        "accepted_moves": accepted, "runtime_seconds": elapsed, "attempts": logs,
    })
    print(f"M_min: {baseline:.6f} -> {best:.6f} | Përmirësime: {accepted} | Koha: {elapsed:.2f}s")
    print(f"Skedari: {output}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--method", choices=("lns", "boundary"), required=True)
    parser.add_argument("--input", type=Path, default=ROOT / "runs" / "joint_best.json")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--trials", type=int, default=8)
    parser.add_argument("--seconds", type=float, default=5, help="CP-SAT seconds per move")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    if args.trials < 1:
        parser.error("--trials must be positive")
    if not math.isfinite(args.seconds) or args.seconds <= 0:
        parser.error("--seconds must be positive and finite")
    if not 0 <= args.seed <= 2_147_483_647:
        parser.error("--seed must be between 0 and 2147483647")
    output = args.output or ROOT / "runs" / f"{args.method}_best.json"
    if output.resolve() == args.input.resolve() or output.exists():
        parser.error("Choose a new --output path to preserve saved schedules.")

    try:
        data = load_candidates()
        initial = load_json(args.input)
        if initial.get("overlap_allowed"):
            raise ValueError("Kërkimi pranon vetëm orare pa mbivendosje.")
        if any(w["end"] > ARRIVAL_HORIZON_DAYS for w in initial["station_windows"]):
            raise ValueError("Pikënisja ka dritare pas ditës 80.")
        search(data, initial, args.method, output, args.trials, args.seconds, args.seed)
    except (OSError, ValueError, RuntimeError, KeyError) as error:
        parser.exit(1, f"Kërkimi dështoi: {error}\n")

