import json
from collections import Counter
from .data import MASS_SCALE, ROOT, TIME_SCALE, iter_opportunities, load_candidates, load_json, scaled
from .scoring import add_materials, empty_totals, minimum_mass

from ortools.sat.python import cp_model

ONE_DAY = TIME_SCALE
TARGET_DELIVERIES = 324
TIME_LIMIT_SECONDS = 60


def load_opportunities():
    data = load_candidates()
    station_ids = sorted({s for row in data.values() for s in row}, key=int)
    if len(data) != 340 or len(station_ids) != 12:
        raise ValueError("Priten 340 asteroidë dhe 12 stacione.")
    groups = {asteroid: [] for asteroid in sorted(data, key=int)}
    for asteroid, station, index, arrival, masses in iter_opportunities(data):
        groups[asteroid].append((
            station, index, scaled(arrival, TIME_SCALE),
            tuple(scaled(mass, MASS_SCALE) for mass in masses),
        ))
    return groups, station_ids


def solve_for_order(opportunities, station_order, output_path, time_limit, workers):
    horizon = max(
        arrival for options in opportunities.values() for _, _, arrival, _ in options
    )

    model = cp_model.CpModel()
    starts = {}
    ends = {}

    for station in station_order:
        starts[station] = model.new_int_var(0, horizon, f"start_{station}")
        ends[station] = model.new_int_var(0, horizon, f"end_{station}")
        model.add(starts[station] <= ends[station])

    # Me renditjen fikse, kufizimi mes fqinjëve i ndan të gjitha dritaret.
    for first, second in zip(station_order, station_order[1:]):
        model.add(ends[first] + ONE_DAY <= starts[second])

    station_choices = {station: [] for station in station_order}
    choices_by_asteroid = {}

    for asteroid, options in opportunities.items():
        choices = []

        for station, index, arrival, masses in options:
            chosen = model.new_bool_var(f"use_{asteroid}_{station}_{index}")
            model.add(starts[station] <= arrival).only_enforce_if(chosen)
            model.add(ends[station] >= arrival).only_enforce_if(chosen)
            choices.append((chosen, station, index, arrival, masses))
            station_choices[station].append(chosen)

        model.add_at_most_one([choice[0] for choice in choices])
        choices_by_asteroid[asteroid] = choices

    for choices in station_choices.values():
        model.add(sum(choices) >= 1)

    delivery_count = sum(
        choice[0] for choices in choices_by_asteroid.values() for choice in choices
    )
    model.add(delivery_count >= TARGET_DELIVERIES)

    solver = cp_model.CpSolver()
    solver.parameters.random_seed = 42
    solver.parameters.max_time_in_seconds = time_limit
    solver.parameters.num_search_workers = workers

    status = solver.solve(model)
    status_name = solver.status_name(status)
    print(f"Statusi: {status_name} | Koha: {solver.wall_time:.2f} sekonda")

    if status in (cp_model.INFEASIBLE, cp_model.UNKNOWN):
        return status

    if status not in (cp_model.FEASIBLE, cp_model.OPTIMAL):
        raise RuntimeError(solver.response_stats())

    windows = {
        station: (solver.value(starts[station]), solver.value(ends[station]))
        for station in station_order
    }

    deliveries = []
    assigned_ids = set()
    served_stations = set()
    totals = empty_totals(station_order)

    for asteroid, choices in choices_by_asteroid.items():
        for chosen, station, index, arrival, masses in choices:
            if not solver.boolean_value(chosen):
                continue

            if asteroid in assigned_ids:
                raise RuntimeError(f"Asteroidi {asteroid} është caktuar dy herë.")

            start, end = windows[station]
            if not start <= arrival <= end:
                raise RuntimeError(f"Asteroidi {asteroid} është jashtë dritares.")

            assigned_ids.add(asteroid)
            served_stations.add(station)
            deliveries.append(
                {
                    "asteroid_id": int(asteroid),
                    "station_id": int(station),
                    "opportunity_index": index,
                    "arrival": arrival / TIME_SCALE,
                    "materials": [mass / MASS_SCALE for mass in masses],
                }
            )

            add_materials(totals, station, masses)

    for first, second in zip(station_order, station_order[1:]):
        if windows[second][0] - windows[first][1] < ONE_DAY:
            raise RuntimeError("Dy dritare kanë më pak se një ditë hapësirë.")

    if len(deliveries) < TARGET_DELIVERIES or served_stations != set(station_order):
        raise RuntimeError("Orari nuk e plotëson kushtin e dërgesave ose stacioneve.")

    score = minimum_mass(totals) / MASS_SCALE
    unassigned_ids = [
        int(asteroid) for asteroid in opportunities if asteroid not in assigned_ids
    ]

    result = {
        "status": status_name,
        "target_deliveries": TARGET_DELIVERIES,
        "delivery_count": len(deliveries),
        "score": score,
        "station_order": [int(station) for station in station_order],
        "unassigned_asteroid_ids": unassigned_ids,
        "station_windows": [
            {
                "station_id": int(station),
                "start": start / TIME_SCALE,
                "end": end / TIME_SCALE,
            }
            for station, (start, end) in windows.items()
        ],
        "deliveries": deliveries,
    }
    output_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")

    print(f"Dërgesa: {len(deliveries)}/{len(opportunities)}")
    print(f"Asteroidë pa caktim: {len(unassigned_ids)}")
    print(f"Stacione me dërgesa: {len(served_stations)}/{len(station_order)}")
    print(f"Pikët e orarit: {score:.6f}")
    print(f"Skedari: {output_path.name}")
    return status


def main(time_limit=TIME_LIMIT_SECONDS, workers=2, output=None):
    root = ROOT
    previous_path = root / "schedule_max_long.json"
    output_path = output or root / f"schedule_at_least_{TARGET_DELIVERIES}.json"

    opportunities, station_ids = load_opportunities()

    if not previous_path.is_file():
        raise SystemExit(f"Nuk u gjet {previous_path.name} në dosjen e projektit.")

    previous = load_json(previous_path)
    original_order = [
        str(window["station_id"])
        for window in sorted(
            previous["station_windows"], key=lambda window: window["start"]
        )
    ]

    if len(original_order) != len(station_ids) or set(original_order) != set(
        station_ids
    ):
        raise ValueError(
            "Orari i mëparshëm duhet t'i ketë të 12 stacionet nga një herë."
        )

    pairs = [
        (first, second)
        for first in range(len(original_order))
        for second in range(first + 2, len(original_order))
    ]
    total_trials = len(pairs)
    results = Counter()

    for trial, (first, second) in enumerate(pairs, start=1):
        order = original_order.copy()
        order[first], order[second] = order[second], order[first]

        print(
            f"\nProva {trial}/{total_trials} | Renditja: {', '.join(order)}",
            flush=True,
        )
        status = solve_for_order(opportunities, order, output_path, time_limit, workers)

        if status in (cp_model.FEASIBLE, cp_model.OPTIMAL):
            return

        results[status] += 1

    print(f"\nNuk u gjet orar me së paku {TARGET_DELIVERIES} dërgesa.")
    print(f"Renditje të përjashtuara me provë: {results[cp_model.INFEASIBLE]}")
    print(f"Renditje pa përgjigje brenda limitit: {results[cp_model.UNKNOWN]}")


if __name__ == "__main__":
    main()
