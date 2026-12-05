import json
import random
import argparse

from .data import CANDIDATES_PATH, ROOT, load_candidates
from .scoring import add_materials, empty_totals, minimum_mass


def load_deliveries(dataset_path, *, include_index=False):
    dataset = load_candidates(dataset_path, parse_float=float)

    deliveries = []
    station_ids = set()

    for asteroid_id, stations in dataset.items():
        for station_id, opportunities in stations.items():
            station_id = int(station_id)
            station_ids.add(station_id)

            for index, opportunity in enumerate(opportunities):
                if len(opportunity) != 4:
                    raise ValueError("Secila mundësi duhet t'i ketë 4 vlera.")

                arrival, material_1, material_2, material_3 = opportunity
                deliveries.append(
                    {
                        "asteroid_id": int(asteroid_id),
                        "station_id": station_id,
                        "arrival": arrival,
                        "materials": (material_1, material_2, material_3),
                        **({"opportunity_index": index} if include_index else {}),
                    }
                )

    return deliveries, sorted(station_ids), len(dataset)


def calculate_material_totals(selected_deliveries, station_ids):
    totals = empty_totals(station_ids, 0.0)

    for delivery in selected_deliveries:
        add_materials(totals, delivery["station_id"], delivery["materials"])

    return totals


def calculate_score(selected_deliveries, station_ids):
    totals = calculate_material_totals(selected_deliveries, station_ids)
    return minimum_mass(totals)


def is_valid_schedule(selected_deliveries):
    used_asteroids = set()
    station_windows = {}

    for delivery in selected_deliveries:
        asteroid_id = delivery["asteroid_id"]
        station_id = delivery["station_id"]
        arrival = delivery["arrival"]

        if asteroid_id in used_asteroids:
            return False
        used_asteroids.add(asteroid_id)

        start, end = station_windows.get(station_id, (arrival, arrival))
        station_windows[station_id] = (min(start, arrival), max(end, arrival))

    windows = sorted(station_windows.values())

    for (_, previous_end), (next_start, _) in zip(windows, windows[1:]):
        if next_start < previous_end + 1:
            return False

    return True


def build_greedy_schedule(deliveries, station_order, window_ends=None):
    selected = []
    used_asteroids = set()

    for index, station_id in enumerate(station_order):
        if window_ends is None:
            start = index * 6
            end = start + 5
        else:
            start = 0 if index == 0 else window_ends[index - 1] + 1
            end = window_ends[index]

        candidates = [
            delivery
            for delivery in deliveries
            if delivery["station_id"] == station_id
            and start <= delivery["arrival"] <= end
        ]
        candidates.sort(
            key=lambda delivery: min(delivery["materials"]),
            reverse=True,
        )

        for delivery in candidates:
            asteroid_id = delivery["asteroid_id"]
            if asteroid_id in used_asteroids:
                continue

            selected.append(delivery)
            used_asteroids.add(asteroid_id)

    return selected


def search_station_orders(deliveries, station_ids, trials=100, seed=42, top_k=5):
    rng = random.Random(seed)
    trial_order = list(station_ids)

    initial_order = tuple(trial_order)
    initial_schedule = build_greedy_schedule(deliveries, initial_order)
    initial_score = calculate_score(initial_schedule, station_ids)

    ranked_orders = [(initial_score, initial_order, initial_schedule)]
    seen_orders = {initial_order}

    for _ in range(trials):
        rng.shuffle(trial_order)
        order = tuple(trial_order)

        if order in seen_orders:
            continue
        seen_orders.add(order)

        schedule = build_greedy_schedule(deliveries, order)
        score = calculate_score(schedule, station_ids)
        ranked_orders.append((score, order, schedule))

    ranked_orders.sort(key=lambda result: result[0], reverse=True)
    return ranked_orders[:top_k]


def improve_station_order(deliveries, initial_order):
    current_order = list(initial_order)
    current_schedule = build_greedy_schedule(deliveries, current_order)
    current_score = calculate_score(current_schedule, initial_order)
    accepted_swaps = 0

    while True:
        best_order = current_order
        best_schedule = current_schedule
        best_score = current_score

        for i in range(len(current_order)):
            for j in range(i + 1, len(current_order)):
                candidate_order = current_order.copy()
                candidate_order[i], candidate_order[j] = (
                    candidate_order[j],
                    candidate_order[i],
                )

                candidate_schedule = build_greedy_schedule(deliveries, candidate_order)
                candidate_score = calculate_score(candidate_schedule, initial_order)

                if candidate_score > best_score + 1e-9:
                    best_order = candidate_order
                    best_schedule = candidate_schedule
                    best_score = candidate_score

        if best_order == current_order:
            return current_order, current_schedule, current_score, accepted_swaps

        current_order = best_order
        current_schedule = best_schedule
        current_score = best_score
        accepted_swaps += 1


def improve_station_windows(deliveries, station_order, step=0.5):
    # Each boundary sets one window's end and the next window's start.
    ends = [index * 6 + 5 for index in range(len(station_order))]
    schedule = build_greedy_schedule(deliveries, station_order, ends)
    score = calculate_score(schedule, station_order)
    horizon = max(delivery["arrival"] for delivery in deliveries)

    extended_ends = ends.copy()
    extended_ends[-1] = max(ends[-1], horizon)
    extended = build_greedy_schedule(deliveries, station_order, extended_ends)
    extended_score = calculate_score(extended, station_order)
    if extended_score > score:
        ends, schedule, score = extended_ends, extended, extended_score

    accepted_moves = 0
    while True:
        best_ends, best_schedule, best_score = ends, schedule, score

        for index in range(len(ends) - 1):
            lower = 0 if index == 0 else ends[index - 1] + 1
            upper = ends[index + 1] - 1
            candidate_end = lower

            while candidate_end <= upper:
                trial_ends = ends.copy()
                trial_ends[index] = candidate_end
                trial_schedule = build_greedy_schedule(
                    deliveries, station_order, trial_ends
                )
                trial_score = calculate_score(trial_schedule, station_order)

                if trial_score > best_score + 1e-9:
                    best_ends = trial_ends
                    best_schedule = trial_schedule
                    best_score = trial_score

                candidate_end += step

        if best_ends == ends:
            return ends, schedule, score, accepted_moves

        ends, schedule, score = best_ends, best_schedule, best_score
        accepted_moves += 1


def improve_assignments(deliveries, initial_schedule, windows):
    options = {}
    for delivery in deliveries:
        start, end = windows[delivery["station_id"]]
        if start <= delivery["arrival"] <= end:
            options.setdefault(delivery["asteroid_id"], []).append(delivery)

    selected = {d["asteroid_id"]: d for d in initial_schedule}
    accepted_moves = 0

    def ranking(totals):
        # Break score ties by improving the next-smallest material totals.
        return tuple(sorted(round(amount, 9) for row in totals.values() for amount in row))

    while True:
        totals = calculate_material_totals(selected.values(), windows)
        best_rank = ranking(totals)
        best_move = None

        for asteroid_id, candidates in options.items():
            previous = selected.get(asteroid_id)
            if previous is not None:
                for index, amount in enumerate(previous["materials"]):
                    totals[previous["station_id"]][index] -= amount

            for candidate in candidates:
                if candidate is previous:
                    continue

                row = totals[candidate["station_id"]]
                original_row = row.copy()
                for index, amount in enumerate(candidate["materials"]):
                    row[index] += amount
                candidate_rank = ranking(totals)
                row[:] = original_row

                if candidate_rank > best_rank:
                    best_rank = candidate_rank
                    best_move = (asteroid_id, candidate)

            if previous is not None:
                for index, amount in enumerate(previous["materials"]):
                    totals[previous["station_id"]][index] += amount

        if best_move is None:
            return list(selected.values()), accepted_moves

        asteroid_id, candidate = best_move
        selected[asteroid_id] = candidate
        accepted_moves += 1


def print_schedule_result(title, order, schedule, score, station_ids):
    totals = calculate_material_totals(schedule, station_ids)
    weakest_station, weakest_material, weakest_amount = min(
        (
            (station_id, material_number, amount)
            for station_id, amounts in totals.items()
            for material_number, amount in enumerate(amounts, start=1)
        ),
        key=lambda entry: entry[2],
    )

    print()
    print(title)
    print("Renditja:", list(order))
    print("Dërgesa të zgjedhura:", len(schedule))
    print("Orari është i vlefshëm:", is_valid_schedule(schedule))
    print(f"Pikët: {score:.6f}")
    print(
        f"Totali më i vogël — stacioni {weakest_station}, "
        f"materiali {weakest_material}: {weakest_amount:.6f}"
    )


def main():
    argparse.ArgumentParser(description="Run the original greedy and local search experiments.").parse_args()
    project_dir = ROOT
    dataset_path = CANDIDATES_PATH
    deliveries, station_ids, asteroid_count = load_deliveries(dataset_path)

    print(f"Asteroidë: {asteroid_count}")
    print(f"Stacione: {len(station_ids)}")
    print(f"Mundësi të dërgesës: {len(deliveries)}")

    initial_schedule = build_greedy_schedule(deliveries, station_ids)
    initial_score = calculate_score(initial_schedule, station_ids)
    print_schedule_result(
        "1. Greedy me renditjen fillestare",
        station_ids,
        initial_schedule,
        initial_score,
        station_ids,
    )

    top_orders = search_station_orders(deliveries, station_ids)
    random_score, random_order, random_schedule = top_orders[0]
    print_schedule_result(
        "2. Kërkim i rastësishëm",
        random_order,
        random_schedule,
        random_score,
        station_ids,
    )

    print()
    print("Provat e kërkimit lokal")
    local_results = []

    for rank, (start_score, start_order, _) in enumerate(top_orders, start=1):
        order, schedule, score, swaps = improve_station_order(deliveries, start_order)
        local_results.append((score, order, schedule))

        print(
            f"Nisja {rank}: {start_score:.6f} -> {score:.6f} "
            f"({swaps} ndërrime të pranuara)"
        )

    single_score, single_order, single_schedule = local_results[0]
    print_schedule_result(
        "3. Kërkim lokal nga renditja më e mirë",
        single_order,
        single_schedule,
        single_score,
        station_ids,
    )

    multi_score, multi_order, multi_schedule = max(
        local_results, key=lambda result: result[0]
    )
    print_schedule_result(
        "4. Kërkim lokal nga disa renditje",
        multi_order,
        multi_schedule,
        multi_score,
        station_ids,
    )

    print(
        f"Përmirësimi ndaj kërkimit lokal me një nisje: "
        f"{multi_score - single_score:.6f}"
    )
    print(f"Përmirësimi ndaj orarit fillestar: {multi_score - initial_score:.6f}")

    ends, window_schedule, window_score, moves = improve_station_windows(
        deliveries, multi_order
    )
    print_schedule_result(
        "5. Kerkim lokal i dritareve kohore",
        multi_order,
        window_schedule,
        window_score,
        station_ids,
    )
    print("Ndryshime te pranuara:", moves)
    print(f"Permiresimi ndaj dritareve fikse: {window_score - multi_score:.6f}")
    for index, (station_id, end) in enumerate(zip(multi_order, ends)):
        start = 0 if index == 0 else ends[index - 1] + 1
        print(f"Stacioni {station_id:2}: [{start:.3f}, {end:.3f}]")

    windows = {
        station_id: (0 if index == 0 else ends[index - 1] + 1, end)
        for index, (station_id, end) in enumerate(zip(multi_order, ends))
    }
    final_schedule, assignment_moves = improve_assignments(
        deliveries, window_schedule, windows
    )
    final_score = calculate_score(final_schedule, station_ids)
    if final_score < window_score:
        final_schedule, final_score = window_schedule, window_score
        assignment_moves = 0

    print_schedule_result(
        "6. Kërkim lokal i caktimit të asteroidëve",
        multi_order,
        final_schedule,
        final_score,
        station_ids,
    )
    print("Caktime të ndryshuara:", assignment_moves)
    print(f"Përmirësimi ndaj metodës 5: {final_score - window_score:.6f}")

    output_path = project_dir / "schedule.json"
    result = {
        "score": final_score,
        "station_windows": [
            {
                "station_id": station_id,
                "start": 0 if index == 0 else ends[index - 1] + 1,
                "end": end,
            }
            for index, (station_id, end) in enumerate(zip(multi_order, ends))
        ],
        "deliveries": final_schedule,
    }
    output_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(f"Orari u ruajt te {output_path.name}.")


if __name__ == "__main__":
    main()
