import argparse
import json
import runpy
from decimal import Decimal
from pathlib import Path

import numpy as np

from delivery.data import ROOT, load_candidates, load_json
from delivery.validate import validate_schedule

EVALUATOR = ROOT / "spoc-delivery-scheduling-delivery-scheduling-1679475416464.py"
CANDIDATES = ROOT / "data" / "spoc" / "scheduling" / "candidates.txt"


def build_vector(data, schedule):
    windows = {}
    deliveries = {}

    for delivery in schedule["deliveries"]:
        asteroid = delivery["asteroid_id"]
        station = delivery["station_id"]
        arrival = delivery["arrival"]
        candidate = [arrival, *delivery["materials"]]

        opportunities = data[str(asteroid)][str(station)]
        index = delivery.get("opportunity_index")
        if index is None:
            index = opportunities.index(candidate)

        deliveries[asteroid] = (station, index + 1, delivery["materials"])
        start, end = windows.get(station, (arrival, arrival))
        windows[station] = (min(start, arrival), max(end, arrival))

    if set(windows) != set(range(1, 13)):
        raise ValueError("Ky eksportues kërkon dërgesa në të 12 stacionet.")

    vector = []
    for station in range(1, 13):
        start, end = windows[station]
        vector.extend([float(start), float(end)])

    # Pikëzimi i pavarur me të njëjtën saktësi dhe rend mbledhjeje si ESA.
    totals = np.zeros((12, 3), dtype=np.float32)
    for asteroid in sorted(map(int, data)):
        if asteroid not in deliveries:
            vector.extend([asteroid, 0, 0])
            continue

        station, opportunity_id, materials = deliveries[asteroid]
        vector.extend([asteroid, station, opportunity_id])
        totals[station - 1] += np.asarray(materials, dtype=np.float32)

    return vector, float(totals.min())


def main():
    parser = argparse.ArgumentParser(description="Eksporton një orar në formatin ESA.")
    parser.add_argument("schedule", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    try:
        if args.output.resolve() == args.schedule.resolve():
            raise ValueError("Zgjidh një skedar tjetër për daljen.")

        data = load_candidates()
        schedule = load_json(args.schedule)
        _, _, _, local_score, _, _ = validate_schedule(data, schedule)
        vector, local_float32 = build_vector(data, schedule)

        if len(vector) != 1044 or any(type(value) is not int for value in vector[24:]):
            raise ValueError(
                "Vektori duhet të ketë 1 044 vlera dhe treshe me numra të plotë."
            )

        if args.check:
            evaluator = runpy.run_path(
                str(EVALUATOR),
                init_globals={},
            )
            udp = evaluator["trappist_schedule"](path=str(CANDIDATES))
            lower, upper = udp.get_bounds()
            if len(lower) != len(vector) or len(upper) != len(vector):
                raise ValueError("Dimensioni nuk përputhet me evaluatorin e ESA-s.")

            for index, (value, lo, hi) in enumerate(zip(vector, lower, upper)):
                if not lo <= value <= hi:
                    raise ValueError(
                        f"Vlera në indeksin {index} është jashtë kufijve [{lo}, {hi}]."
                    )

            fitness, eq_ids, eq_opportunities, gap, arrivals = udp.fitness(vector)
            if not (eq_ids == eq_opportunities == 0 and gap <= 0 and arrivals <= 0):
                raise ValueError(
                    f"Kufizimet e ESA-s dështuan: {eq_ids}, {eq_opportunities}, "
                    f"{gap}, {arrivals}."
                )

            official_score = -float(fitness)
            if abs(official_score - local_float32) > 1e-9:
                raise ValueError(
                    "Pikët zyrtare dhe pikëzimi lokal float32 nuk përputhen."
                )

            difference = abs(Decimal.from_float(official_score) - local_score)
            print(f"M_min lokal (Decimal): {local_score}")
            print(f"M_min zyrtar: {official_score:.12f}")
            print(f"Dallimi Decimal–ESA: {difference:.3E}")
            print(f"Kufizimet ESA: {eq_ids}, {eq_opportunities}, {gap}, {arrivals}")
            print("Dimensioni, kufijtë dhe kufizimet zyrtare kaluan.")

        with args.output.open("x", encoding="utf-8") as file:
            json.dump(vector, file, allow_nan=False)
            file.write("\n")

        print(f"Vlera në vektor: {len(vector)}")
        print(f"Skedari: {args.output}")

    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(1, f"Eksporti dështoi: {error}\n")


if __name__ == "__main__":
    main()
