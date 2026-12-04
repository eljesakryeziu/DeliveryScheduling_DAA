import json
from decimal import Decimal
from pathlib import Path

from ortools.sat.python import cp_model

TIME_SCALE = 1000
MASS_SCALE = 1_000_000
ONE_DAY = TIME_SCALE
TIME_LIMIT_SECONDS = 60
RANDOM_SEED = 42


def load_json(path):
    with path.open(encoding="utf-8") as file:
        return json.load(file, parse_float=Decimal)


def scaled(value, scale):
    units = value * scale
    if units != int(units):
        raise ValueError(f"Vlera {value} nuk përshtatet me shkallën {scale}.")
    return int(units)


def main():
    root = Path(__file__).resolve().parent.parent
    data = load_json(root / "data" / "spoc" / "scheduling" / "candidates.txt")
    previous = load_json(root / "schedule_max_long.json")

    stations = sorted(
        {station for row in data.values() for station in row},
        key=int,
    )

    windows = {}
    for window in previous["station_windows"]:
        station = str(window["station_id"])
        start = scaled(window["start"], TIME_SCALE)
        end = scaled(window["end"], TIME_SCALE)

        if station in windows or not 0 <= start <= end:
            raise ValueError(f"Dritare e pavlefshme për stacionin {station}.")

        windows[station] = (start, end)

    if set(windows) != set(stations):
        raise ValueError(
            "Orari i mëparshëm duhet të ketë nga një dritare për secilin stacion."
        )

    ordered_stations = sorted(windows, key=windows.get)
    for first, second in zip(ordered_stations, ordered_stations[1:]):
        if windows[second][0] - windows[first][1] < ONE_DAY:
            raise ValueError("Dritaret duhet të kenë së paku një ditë hapësirë.")

    model = cp_model.CpModel()
    mass_terms = {(station, m): [] for station in stations for m in range(3)}
    choices = []
    upper_bound = 0

    for asteroid, row in data.items():
        asteroid_choices = []
        largest_mass = 0

        for station, candidates in row.items():
            start, end = windows[station]

            for index, (arrival, *materials) in enumerate(candidates):
                arrival_units = scaled(arrival, TIME_SCALE)
                if not start <= arrival_units <= end:
                    continue

                masses = tuple(scaled(amount, MASS_SCALE) for amount in materials)
                chosen = model.new_bool_var(f"use_{asteroid}_{station}_{index}")
                asteroid_choices.append(chosen)
                choices.append(
                    (chosen, asteroid, station, index, arrival_units, masses)
                )

                for material, mass in enumerate(masses):
                    mass_terms[station, material].append(mass * chosen)

                largest_mass = max(largest_mass, max(masses))

        if asteroid_choices:
            model.add_at_most_one(asteroid_choices)

        upper_bound += largest_mass

    minimum_mass = model.new_int_var(0, upper_bound, "minimum_mass")
    for terms in mass_terms.values():
        model.add(minimum_mass <= sum(terms))

    model.maximize(minimum_mass)

    # Orari ekzistues i jep solverit një pikënisje të vlefshme.
    previous_keys = {
        (
            str(delivery["asteroid_id"]),
            str(delivery["station_id"]),
            delivery["opportunity_index"],
        )
        for delivery in previous["deliveries"]
    }
    hinted_totals = {station: [0, 0, 0] for station in stations}
    matched_keys = set()
    hinted_asteroids = set()

    for chosen, asteroid, station, index, _, masses in choices:
        key = (asteroid, station, index)
        selected = key in previous_keys
        model.add_hint(chosen, int(selected))

        if selected:
            if asteroid in hinted_asteroids:
                raise ValueError(
                    f"Asteroidi {asteroid} përsëritet në orarin e mëparshëm."
                )

            hinted_asteroids.add(asteroid)
            matched_keys.add(key)
            for material, mass in enumerate(masses):
                hinted_totals[station][material] += mass

    if matched_keys != previous_keys:
        raise ValueError(
            "Disa dërgesa të orarit të mëparshëm mungojnë brenda dritareve."
        )

    starting_score = min(min(row) for row in hinted_totals.values())
    model.add_hint(minimum_mass, starting_score)
    model.add(minimum_mass >= starting_score)

    solver = cp_model.CpSolver()
    solver.parameters.num_search_workers = 1
    solver.parameters.random_seed = RANDOM_SEED
    solver.parameters.max_time_in_seconds = TIME_LIMIT_SECONDS

    print(f"Pikët fillestare: {starting_score / MASS_SCALE:.6f}")
    print(f"Mundësi brenda dritareve fikse: {len(choices)}")
    print("Po maksimizoj M_min me dritare fikse...", flush=True)

    status = solver.solve(model)
    status_name = solver.status_name(status)
    print(f"Statusi: {status_name}")
    print(f"Koha: {solver.wall_time:.2f} sekonda")

    if status == cp_model.UNKNOWN:
        print("Solveri nuk ktheu orar brenda limitit.")
        return

    if status not in (cp_model.FEASIBLE, cp_model.OPTIMAL):
        raise RuntimeError(solver.response_stats())

    assigned = set()
    served = set()
    deliveries = []
    totals = {station: [0, 0, 0] for station in stations}

    for chosen, asteroid, station, index, arrival, masses in choices:
        if not solver.boolean_value(chosen):
            continue

        start, end = windows[station]
        if asteroid in assigned or not start <= arrival <= end:
            raise RuntimeError(f"Dërgesë e pavlefshme për asteroidin {asteroid}.")

        assigned.add(asteroid)
        served.add(station)

        for material, mass in enumerate(masses):
            totals[station][material] += mass

        deliveries.append(
            {
                "asteroid_id": int(asteroid),
                "station_id": int(station),
                "opportunity_index": index,
                "arrival": arrival / TIME_SCALE,
                "materials": [mass / MASS_SCALE for mass in masses],
            }
        )

    score_units = min(min(row) for row in totals.values())
    if score_units != solver.value(minimum_mass):
        raise RuntimeError("Pikët e rillogaritura nuk përputhen me objektivin.")

    score = score_units / MASS_SCALE
    score_bound = solver.best_objective_bound / MASS_SCALE

    result = {
        "status": status_name,
        "window_source": "schedule_max_long.json",
        "minimum_gap_days": ONE_DAY / TIME_SCALE,
        "delivery_count": len(deliveries),
        "score": score,
        "score_upper_bound": score_bound,
        "runtime_seconds": solver.wall_time,
        "seed": RANDOM_SEED,
        "station_windows": [
            {
                "station_id": int(station),
                "start": windows[station][0] / TIME_SCALE,
                "end": windows[station][1] / TIME_SCALE,
            }
            for station in ordered_stations
        ],
        "deliveries": deliveries,
    }

    output = root / "schedule_esa_score_fixed_windows.json"
    output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")

    print(f"Dërgesa: {len(deliveries)}/{len(data)}")
    print(f"Stacione me dërgesa: {len(served)}/{len(stations)}")
    print(f"Pikët M_min: {score:.6f}")
    print(f"Përmirësimi: {(score_units - starting_score) / MASS_SCALE:.6f}")
    print(f"Kufiri i sipërm për këto dritare: {score_bound:.6f}")
    print(f"Skedari: {output.name}")


if __name__ == "__main__":
    main()
