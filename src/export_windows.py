"""Export a copy of a schedule with windows bounded by the actual arrivals."""
import argparse
import json
from decimal import Decimal
from pathlib import Path

from delivery.data import ROOT, load_candidates, load_json
from delivery.validate import gap_summary, validate_schedule
from delivery.windows import tighten_windows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("schedule", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--allow-overlap", action="store_true",
                        help="Only for the relaxed overlap experiment.")
    args = parser.parse_args()
    output = args.output or ROOT / "runs" / "tight_windows" / args.schedule.name

    try:
        data = load_candidates()
        schedule = load_json(args.schedule)
        before = validate_schedule(data, schedule, args.allow_overlap)
        result = tighten_windows(schedule)
        payload = json.dumps(result, indent=2, ensure_ascii=False, default=float) + "\n"
        decoded = json.loads(payload, parse_float=Decimal)
        if decoded != result:
            raise ValueError("Eksporti ndryshoi një vlerë numerike.")
        after = validate_schedule(data, decoded, args.allow_overlap)
        if before != after:
            raise ValueError("Ngushtimi ndryshoi dërgesat ose pikët.")

        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("x", encoding="utf-8") as file:
            file.write(payload)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(1, f"Eksporti dështoi: {error}\n")

    print(f"U eksportua: {output}")
    print(f"Dërgesa: {after[0]} | M_min: {after[3]:.6f}")
    print(gap_summary(result, args.allow_overlap))


if __name__ == "__main__":
    main()

