"""Run a full-coverage or historical fixed-order scheduling experiment."""
import argparse
import json
import sys
from decimal import Decimal
from pathlib import Path

from delivery.data import ROOT, TIME_SCALE, load_candidates, scaled


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gap", type=Decimal, default=Decimal(1), help="Minimum gap in days")
    parser.add_argument("--optional", action="store_true", help="Allow unused stations")
    parser.add_argument("--time-limit", type=float, help="Time limit in seconds")
    parser.add_argument("--workers", type=int, help="Number of CP-SAT workers")
    parser.add_argument("--output", type=Path)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--near-baseline", action="store_true", help="Run the historical 324-delivery search")
    modes.add_argument("--overlap", action="store_true", help="Run the relaxed greedy experiment")
    if argv is None:
        argv = sys.argv[1:] or ["--near-baseline"]
    args = parser.parse_args(argv)
    if not args.gap.is_finite() or args.gap < 0:
        parser.error("--gap must be finite and nonnegative")
    try:
        scaled(args.gap, TIME_SCALE)
    except ValueError as error:
        parser.error(str(error))
    if args.time_limit is not None and not 0 < args.time_limit < float("inf"):
        parser.error("--time-limit must be positive and finite")
    if args.workers is not None and args.workers < 1:
        parser.error("--workers must be at least 1")

    if args.overlap:
        if args.optional or args.gap != 1 or args.time_limit is not None or args.workers is not None:
            parser.error("--overlap uses Greedy and does not take window or solver options")
        from delivery.overlap import main as overlap
        overlap(args.output)
        return
    if args.near_baseline:
        if args.optional or args.gap != 1:
            parser.error("--near-baseline requires the original one-day gap and all stations")
        from delivery.near_baseline import main as near_baseline
        near_baseline(args.time_limit or 60, args.workers or 2, args.output)
        return

    from delivery.feasibility import solve_full

    data = load_candidates()
    print(f"Po kërkoj {len(data)} dërgesa me {args.gap:g} ditë hapësirë...", flush=True)
    status, runtime, result = solve_full(
        data, args.gap, args.optional, args.time_limit or 180, args.workers or 1
    )
    print(f"Statusi: {status} | Koha: {runtime:.2f} sekonda")
    if result is None:
        return
    output = args.output or ROOT / "schedule_340_feasibility.json"
    output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(f"Dërgesa: {result['delivery_count']}/{len(data)}")
    print(f"Pikët: {result['score']:.6f}")
    print(f"Skedari: {output}")


if __name__ == "__main__":
    main()

