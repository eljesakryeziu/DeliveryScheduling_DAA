import json
from decimal import Decimal
from pathlib import Path

from ortools.sat.python import cp_model

TIME_SCALE = 1000
GAP = 0
TIME_LIMIT_SECONDS = 180


def main():
    root = Path(__file__).resolve().parent.parent
    dataset_path = root / "data" / "spoc" / "scheduling" / "candidates.txt"

    with dataset_path.open(encoding="utf-8") as file:
        data = json.load(file, parse_float=Decimal)

    stations = sorted(
        {station for row in data.values() for station in row},
        key=int,
    )
    if len(data) != 340 or len(stations) != 12:
        raise ValueError("Priten 340 asteroidë dhe 12 stacione.")

    opportunities = {}
    for asteroid, row in data.items():
        options = []
        for station, candidates in row.items():
            for index, (arrival, *materials) in enumerate(candidates):
                ticks = arrival * TIME_SCALE
                if ticks != int(ticks):
                    raise ValueError(
                        f"Koha {arrival} ka më shumë se tri shifra pas presjes."
                    )
                options.append((station, index, int(ticks), materials))

        if not options:
            print(f"Asteroidi {asteroid} s'ka asnjë mundësi dërgese.")
            return

        opportunities[asteroid] = options

    horizon = max(
        arrival for options in opportunities.values() for _, _, arrival, _ in options
    )

    model = cp_model.CpModel()
    starts, ends, active = {}, {}, {}
    intervals = []

    for station in stations:
        starts[station] = model.new_int_var(0, horizon, f"start_{station}")
        ends[station] = model.new_int_var(0, horizon, f"end_{station}")
        active[station] = model.new_bool_var(f"active_{station}")
        duration = model.new_int_var(GAP, horizon + GAP, f"duration_{station}")

        # GAP është hapësira e shtuar pas secilës dritare aktive.
        intervals.append(
            model.new_optional_interval_var(
                starts[station],
                duration,
                ends[station] + GAP,
                active[station],
                f"interval_{station}",
            )
        )

    model.add_no_overlap(intervals)

    station_choices = {station: [] for station in stations}
    choices = []

    for asteroid, options in opportunities.items():
        asteroid_choices = []

        for station, index, arrival, materials in options:
            chosen = model.new_bool_var(f"use_{asteroid}_{station}_{index}")
            model.add(starts[station] <= arrival).only_enforce_if(chosen)
            model.add(ends[station] >= arrival).only_enforce_if(chosen)
            model.add_implication(chosen, active[station])

            asteroid_choices.append(chosen)
            station_choices[station].append(chosen)
            choices.append((chosen, asteroid, station, index, arrival, materials))

        model.add_exactly_one(asteroid_choices)

    for station, selected in station_choices.items():
        model.add(sum(selected) >= 1).only_enforce_if(active[station])

    solver = cp_model.CpSolver()
    solver.parameters.num_search_workers = 1
    solver.parameters.random_seed = 42
    solver.parameters.max_time_in_seconds = TIME_LIMIT_SECONDS

    gap_days = GAP / TIME_SCALE
    print(f"Po kërkoj 340 dërgesa me {gap_days:g} ditë hapësirë...", flush=True)

    status = solver.solve(model)
    print("Statusi:", solver.status_name(status))
    print(f"Koha: {solver.wall_time:.2f} sekonda")

    if status == cp_model.INFEASIBLE:
        print(f"340 dërgesa janë të pamundshme me {gap_days:g} ditë hapësirë.")
        return

    if status == cp_model.UNKNOWN:
        print("Brenda limitit nuk u gjet orar dhe nuk u provua pamundësia.")
        return

    if status not in (cp_model.FEASIBLE, cp_model.OPTIMAL):
        raise RuntimeError(solver.response_stats())

    windows = {
        station: (solver.value(starts[station]), solver.value(ends[station]))
        for station in stations
        if solver.boolean_value(active[station])
    }
    ordered = sorted(windows, key=windows.get)

    for first, second in zip(ordered, ordered[1:]):
        if windows[second][0] - windows[first][1] < GAP:
            raise RuntimeError("Dy dritare nuk e respektojnë hapësirën e kërkuar.")

    assigned = set()
    deliveries = []
    totals = {station: [Decimal(0)] * 3 for station in stations}

    for chosen, asteroid, station, index, arrival, materials in choices:
        if not solver.boolean_value(chosen):
            continue

        start, end = windows[station]
        if asteroid in assigned or not start <= arrival <= end:
            raise RuntimeError(f"Dërgesë e pavlefshme për asteroidin {asteroid}.")

        assigned.add(asteroid)
        for material_index, amount in enumerate(materials):
            totals[station][material_index] += amount

        deliveries.append(
            {
                "asteroid_id": int(asteroid),
                "station_id": int(station),
                "opportunity_index": index,
                "arrival": arrival / TIME_SCALE,
                "materials": [float(amount) for amount in materials],
            }
        )

    if assigned != set(data):
        raise RuntimeError("Orari nuk i përfshin të gjithë asteroidët.")

    score = min(min(row) for row in totals.values())
    result = {
        "status": solver.status_name(status),
        "minimum_gap_days": gap_days,
        "delivery_count": len(deliveries),
        "score": float(score),
        "unused_station_ids": [int(s) for s in stations if s not in windows],
        "station_windows": [
            {
                "station_id": int(station),
                "start": windows[station][0] / TIME_SCALE,
                "end": windows[station][1] / TIME_SCALE,
            }
            for station in ordered
        ],
        "deliveries": deliveries,
    }

    output = root / "schedule_340_zero_gap.json"
    output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")

    print(f"Dërgesa: {len(deliveries)}/{len(data)}")
    print(f"Stacione me dërgesa: {len(windows)}/{len(stations)}")
    print(f"Pikët e orarit: {score:.6f}")
    print(f"Skedari: {output.name}")


if __name__ == "__main__":
    main()
