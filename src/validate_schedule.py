import argparse
import json
from decimal import Decimal
from itertools import pairwise
from pathlib import Path

SCORE_TOLERANCE = Decimal("0.000000001")


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"), parse_float=Decimal)


def validate_schedule(data, schedule, allow_overlap=False):
    station_ids = {int(station) for row in data.values() for station in row}
    windows = {}

    for window in schedule["station_windows"]:
        station = window["station_id"]
        start, end = window["start"], window["end"]

        if station not in station_ids or station in windows:
            raise ValueError(f"Stacion i panjohur ose i përsëritur: {station}.")
        if not 0 <= start <= end:
            raise ValueError(f"Dritare e pavlefshme për stacionin {station}.")

        windows[station] = (start, end)

    if not allow_overlap:
        ordered = sorted(windows, key=windows.get)
        for first, second in pairwise(ordered):
            gap = windows[second][0] - windows[first][1]
            if gap < 1:
                raise ValueError(
                    f"Mes stacioneve {first} dhe {second} ka më pak se një ditë."
                )

    totals = {station: [Decimal(0)] * 3 for station in station_ids}
    assigned = set()
    served = set()

    for delivery in schedule["deliveries"]:
        asteroid = delivery["asteroid_id"]
        station = delivery["station_id"]
        arrival = delivery["arrival"]
        materials = delivery["materials"]

        if asteroid in assigned:
            raise ValueError(f"Asteroidi {asteroid} është caktuar dy herë.")
        if station not in windows:
            raise ValueError(f"Stacioni {station} nuk ka dritare aktive.")

        candidates = data.get(str(asteroid), {}).get(str(station), [])
        selected = [arrival, *materials]

        if "opportunity_index" in delivery:
            index = delivery["opportunity_index"]
            if (
                type(index) is not int
                or not 0 <= index < len(candidates)
                or candidates[index] != selected
            ):
                raise ValueError(f"Indeks i pavlefshëm për asteroidin {asteroid}.")
        elif selected not in candidates:
            raise ValueError(f"Dërgesa për asteroidin {asteroid} mungon në dataset.")

        start, end = windows[station]
        if not start <= arrival <= end:
            raise ValueError(f"Asteroidi {asteroid} mbërrin jashtë dritares.")

        assigned.add(asteroid)
        served.add(station)
        for material, amount in enumerate(materials):
            totals[station][material] += amount

    if "delivery_count" in schedule and schedule["delivery_count"] != len(assigned):
        raise ValueError("Numri i dërgesave në JSON nuk përputhet me listën.")

    score, weakest_station, weakest_material = min(
        (amount, station, material)
        for station, amounts in totals.items()
        for material, amount in enumerate(amounts, start=1)
    )

    if abs(score - schedule["score"]) > SCORE_TOLERANCE:
        raise ValueError(
            f"Pikët e ruajtura janë {schedule['score']}, "
            f"ndërsa pikët e rillogaritura janë {score}."
        )

    return (
        len(assigned),
        len(served),
        len(station_ids),
        score,
        weakest_station,
        weakest_material,
    )


def main():
    parser = argparse.ArgumentParser(description="Verifikon një orar dërgesash.")
    parser.add_argument("schedule", type=Path, help="Skedari JSON i orarit")
    parser.add_argument(
        "--allow-overlap",
        action="store_true",
        help="Përdoret vetëm për eksperimentin me mbivendosje.",
    )
    args = parser.parse_args()

    root = Path(__file__).resolve().parent.parent
    dataset_path = root / "data" / "spoc" / "scheduling" / "candidates.txt"

    try:
        data = load_json(dataset_path)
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


if __name__ == "__main__":
    main()
