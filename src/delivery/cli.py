"""Command line entry point for the project."""
import argparse
import json
import random
from decimal import Decimal
from pathlib import Path

from .fixed_optimizer import SEED, solve_fixed
from .data import ROOT, load_candidates, load_json
from .validate import gap_summary, validate_schedule

BASELINE = ROOT / "schedule_max_long.json"
RUNS = ROOT / "runs"


def save_json(path, record):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Skedari: {path.relative_to(ROOT)}")


def describe(data, result, allow_overlap=False):
    count, served, stations, score, weakest, material = validate_schedule(
        data, json.loads(json.dumps(result, default=float), parse_float=Decimal), allow_overlap
    )
    print(f"Dërgesa: {count}/{len(data)} | Stacione: {served}/{stations}")
    print(f"M_min: {score:.6f} | Minimumi: stacioni {weakest}, materiali {material}")


def benchmark(data, windows, seconds):
    pool = sorted(data, key=int)
    random.Random(SEED).shuffle(pool)
    rows = []
    for size in (100, 200, len(pool)):
        ids = pool[:size]
        sample = {key: data[key] for key in ids}
        for method in ("greedy", "score"):
            result = solve_fixed(sample, windows, method, seconds)
            row = {key: result[key] for key in (
                "method", "solver_status", "score", "score_upper_bound",
                "delivery_count", "eligible_opportunities", "runtime_seconds",
                "solver_time_limit_seconds", "seed",
            )}
            row["asteroids"] = size
            rows.append(row)
            print(
                f"{size} | {method} | {row['delivery_count']} dërgesa | "
                f"{row['score']:.6f} | {row['runtime_seconds']:.3f}s | "
                f"{row['solver_status']}",
                flush=True,
            )
    save_json(RUNS / "benchmark.json", rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    solve = commands.add_parser("solve")
    solve.add_argument("--method", choices=("greedy", "count", "score"), required=True)
    solve.add_argument("--seconds", type=float, default=10)
    bench = commands.add_parser("benchmark")
    bench.add_argument("--seconds", type=float, default=10)
    check = commands.add_parser("verify")
    check.add_argument("path", type=Path)
    check.add_argument("--allow-overlap", action="store_true")
    commands.add_parser("plots")
    args = parser.parse_args()

    if hasattr(args, "seconds") and not 0 < args.seconds < float("inf"):
        parser.error("--seconds duhet të jetë numër pozitiv dhe i fundëm")

    if args.command == "plots":
        from plot_results import main as comparison
        from plot_timeline import main as timeline

        comparison()
        timeline()
        return

    data = load_candidates()
    if args.command == "verify":
        schedule = load_json(args.path)
        describe(data, schedule, args.allow_overlap)
        print(gap_summary(schedule, args.allow_overlap))
        print("Të gjitha mbërritjet janë brenda horizontit 0–80 ditë.")
        print("Verifikimi lokal kaloi.")
        return

    baseline = load_json(BASELINE)
    validate_schedule(data, baseline)
    windows = baseline["station_windows"]

    if args.command == "benchmark":
        benchmark(data, windows, args.seconds)
        return

    result = solve_fixed(data, windows, args.method, args.seconds, baseline["deliveries"])
    describe(data, result)
    print(f"Statusi: {result['solver_status']} | Koha: {result['runtime_seconds']:.3f}s")
    print(f"Kufiri i dërgesave për këto dritare: {result['delivery_upper_bound_fixed_windows']}")
    save_json(RUNS / f"fixed_{args.method}.json", result)


if __name__ == "__main__":
    main()

