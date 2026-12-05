import argparse
from pathlib import Path

from delivery.data import load_candidates, load_json
from delivery.validate import gap_summary, validate_schedule


def main():
    parser = argparse.ArgumentParser(description="Verifikon një orar dërgesash.")
    parser.add_argument("schedule", type=Path, help="Skedari JSON i orarit")
    parser.add_argument(
        "--allow-overlap",
        action="store_true",
        help="Përdoret vetëm për eksperimentin me mbivendosje.",
    )
    args = parser.parse_args()

    try:
        data = load_candidates()
        schedule = load_json(args.schedule)
        result = validate_schedule(data, schedule, args.allow_overlap)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(1, f"Verifikimi dështoi: {error}\n")

    count, served, total_stations, score, station, material = result
    mode = "eksperiment me mbivendosje" if args.allow_overlap else "një ditë hapësirë"

    print(f"Orari kaloi verifikimin lokal ({mode}).")
    print(f"Dërgesa: {count}/{len(data)}")
    print(f"Stacione me dërgesa: {served}/{total_stations}")
    print(f"M_min i rillogaritur: {score:.6f}")
    print(f"Minimumi: stacioni {station}, materiali {material}")
    print(gap_summary(schedule, args.allow_overlap))
    print("Të gjitha mbërritjet janë brenda horizontit 0–80 ditë.")


if __name__ == "__main__":
    main()
