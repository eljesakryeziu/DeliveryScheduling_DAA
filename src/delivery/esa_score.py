import json
import argparse
from .data import (
    MASS_SCALE,
    ROOT,
    TIME_SCALE,
    iter_opportunities,
    load_candidates,
    load_json,
    scaled,
)
from .scoring import add_materials, empty_totals, minimum_mass

from ortools.sat.python import cp_model

ONE_DAY = TIME_SCALE
TIME_LIMIT_SECONDS = 60
RANDOM_SEED = 42


def main(argv=None):
    argparse.ArgumentParser(
        description="Optimize M_min with the saved fixed windows."
    ).parse_args(argv)
    root = ROOT
    data = load_candidates()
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

    choices_by_asteroid = {asteroid: [] for asteroid in data}
    max_mass_by_asteroid = dict.fromkeys(data, 0)
    for asteroid, station, index, arrival, materials in iter_opportunities(data):
        start, end = windows[station]
        arrival_units = scaled(arrival, TIME_SCALE)
        if not start <= arrival_units <= end:
            continue

        masses = tuple(scaled(amount, MASS_SCALE) for amount in materials)
        chosen = model.new_bool_var(f"use_{asteroid}_{station}_{index}")
        choices_by_asteroid[asteroid].append(chosen)
        choices.append((chosen, asteroid, station, index, arrival_units, masses))
        for material, mass in enumerate(masses):
            mass_terms[station, material].append(mass * chosen)
        max_mass_by_asteroid[asteroid] = max(
            max_mass_by_asteroid[asteroid], max(masses)
        )

    for asteroid_choices in choices_by_asteroid.values():
        if asteroid_choices:
            model.add_at_most_one(asteroid_choices)
    upper_bound = sum(max_mass_by_asteroid.values())

    minimum_mass_var = model.new_int_var(0, upper_bound, "minimum_mass")
    for terms in mass_terms.values():
        model.add(minimum_mass_var <= sum(terms))

    model.maximize(minimum_mass_var)

    # Orari ekzistues i jep solverit një pikënisje të vlefshme.
    previous_keys = {
        (
            str(delivery["asteroid_id"]),
            str(delivery["station_id"]),
            delivery["opportunity_index"],
        )
        for delivery in previous["deliveries"]
    }
    hinted_totals = empty_totals(stations)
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
            add_materials(hinted_totals, station, masses)

    if matched_keys != previous_keys:
        raise ValueError(
            "Disa dërgesa të orarit të mëparshëm mungojnë brenda dritareve."
        )

    starting_score = minimum_mass(hinted_totals)
    model.add_hint(minimum_mass_var, starting_score)
    model.add(minimum_mass_var >= starting_score)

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
    totals = empty_totals(stations)

    for chosen, asteroid, station, index, arrival, masses in choices:
        if not solver.boolean_value(chosen):
            continue

        start, end = windows[station]
        if asteroid in assigned or not start <= arrival <= end:
            raise RuntimeError(f"Dërgesë e pavlefshme për asteroidin {asteroid}.")

        assigned.add(asteroid)
        served.add(station)

        add_materials(totals, station, masses)

        deliveries.append(
            {
                "asteroid_id": int(asteroid),
                "station_id": int(station),
                "opportunity_index": index,
                "arrival": arrival / TIME_SCALE,
                "materials": [mass / MASS_SCALE for mass in masses],
            }
        )

    score_units = minimum_mass(totals)
    if score_units != solver.value(minimum_mass_var):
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
