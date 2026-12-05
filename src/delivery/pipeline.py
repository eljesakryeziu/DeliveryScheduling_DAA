"""Run Greedy, local search, CP-SAT, validation, and reporting."""
import argparse
import csv
import json
import math
from decimal import Decimal
from importlib.metadata import version
from time import perf_counter

from .data import CANDIDATES_PATH, ROOT, load_candidates
from .fixed_optimizer import solve_fixed
from .heuristics import (
    build_greedy_schedule,
    calculate_score,
    improve_assignments,
    improve_station_order,
    improve_station_windows,
    load_deliveries,
    search_station_orders,
)
from .validate import validate_schedule


def build_windows(order, ends=None):
    if ends is None:
        ends = [index * 6 + 5 for index in range(len(order))]
    return [
        {
            "station_id": station,
            "start": 0 if index == 0 else ends[index - 1] + 1,
            "end": ends[index],
        }
        for index, station in enumerate(order)
    ]


def heuristic_record(method, selected, stations, windows, runtime, seed):
    return {
        "method": method,
        "solver_status": "HEURISTIC",
        "score": round(calculate_score(selected, stations), 9),
        "score_upper_bound": None,
        "runtime_seconds": runtime,
        "solver_time_limit_seconds": None,
        "seed": seed,
        "delivery_count": len(selected),
        "minimum_gap_days": 1,
        "station_windows": windows,
        "deliveries": selected,
    }


def local_search(deliveries, stations, initial, trials, seed):
    top_orders = search_station_orders(deliveries, stations, trials=trials, seed=seed)
    order, station_schedule, station_score, _ = max(
        (improve_station_order(deliveries, ranked[1]) for ranked in top_orders),
        key=lambda result: result[2],
    )
    ends, window_schedule, window_score, _ = improve_station_windows(deliveries, order)
    windows = build_windows(order, ends)
    bounds = {w["station_id"]: (w["start"], w["end"]) for w in windows}
    revised, _ = improve_assignments(deliveries, window_schedule, bounds)
    options = (
        (initial, build_windows(stations), calculate_score(initial, stations)),
        (station_schedule, build_windows(order), station_score),
        (window_schedule, windows, window_score),
        (revised, windows, calculate_score(revised, stations)),
    )
    selected, windows, _ = max(options, key=lambda option: option[2])
    return selected, windows


def write_plot(records, target):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    names = ["Greedy", "Kërkim lokal", "CP-SAT"]
    colors = ["#2766a8", "#407a73", "#9b5527"]
    fig, (ax_count, ax_score) = plt.subplots(1, 2, figsize=(10, 4.4))
    for ax, key, label, formatting in (
        (ax_count, "delivery_count", "Dërgesa (numër)", "{}"),
        (ax_score, "score", "M_min", "{:.6f}"),
    ):
        values = [record[key] for record in records]
        bars = ax.bar(names, values, color=colors, width=0.55)
        ax.bar_label(bars, labels=[formatting.format(value) for value in values], padding=5)
        ax.set_ylabel(label)
        ax.set_ylim(0, max(1, max(values) * 1.22))
        ax.set_axisbelow(True)
        ax.grid(axis="y", alpha=0.2)
    fig.suptitle("Delivery Scheduling")
    fig.tight_layout()
    fig.savefig(target, dpi=180)
    plt.close(fig)


def run(seed, time_limit, trials):
    target = ROOT / "results"
    ortools_version = version("ortools")
    data = load_candidates()
    deliveries, stations, asteroid_count = load_deliveries(CANDIDATES_PATH, include_index=True)

    print("1/5  Greedy", flush=True)
    tick = perf_counter()
    initial = build_greedy_schedule(deliveries, stations)
    baseline = heuristic_record(
        "greedy", initial, stations, build_windows(stations), perf_counter() - tick, seed
    )

    print("2/5  Kërkim lokal", flush=True)
    tick = perf_counter()
    selected, windows = local_search(deliveries, stations, initial, trials, seed)
    local = heuristic_record(
        "local_search", selected, stations, windows, perf_counter() - tick, seed
    )

    print("3/5  CP-SAT me dritaret e kërkimit lokal", flush=True)
    optimized = solve_fixed(
        data, windows, "score", seconds=time_limit,
        previous_deliveries=selected, seed=seed,
    )
    optimized["method"] = "cp_sat"

    print("4/5  Verifikimi i tre orareve", flush=True)
    records = [baseline, local, optimized]
    payloads = []
    for record in records:
        record["ortools_version"] = ortools_version
        record["random_trials"] = trials
        record["asteroid_count"] = asteroid_count
        record["validated_locally"] = True
        payload = json.dumps(record, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
        validated = validate_schedule(data, json.loads(payload, parse_float=Decimal))
        if validated[0] != record["delivery_count"]:
            raise ValueError(f"Numri i dërgesave nuk përputhet për {record['method']}.")
        payloads.append(payload)
        print(f"{record['method']}: {validated[0]}/{asteroid_count} | M_min: {validated[3]:.6f}")

    print("5/5  Grafika dhe përmbledhja", flush=True)
    target.mkdir(parents=True, exist_ok=True)
    for record, payload in zip(records, payloads):
        (target / f"{record['method']}.json").write_text(payload, encoding="utf-8")

    columns = (
        "method", "solver_status", "asteroid_count", "delivery_count", "score",
        "score_upper_bound", "runtime_seconds", "solver_time_limit_seconds",
        "seed", "random_trials", "ortools_version", "validated_locally",
    )
    with (target / "summary.csv").open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(records)
    write_plot(records, target / "comparison.png")
    print("Rezultatet: results/summary.csv")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--time-limit", type=float, default=10, help="CP-SAT seconds")
    parser.add_argument("--trials", type=int, default=100, help="Random orders for local search")
    args = parser.parse_args()

    if not 0 <= args.seed <= 2_147_483_647:
        parser.error("--seed must be between 0 and 2147483647")
    if not math.isfinite(args.time_limit) or args.time_limit <= 0:
        parser.error("--time-limit must be positive and finite")
    if args.trials < 0:
        parser.error("--trials must be nonnegative")
    run(args.seed, args.time_limit, args.trials)

