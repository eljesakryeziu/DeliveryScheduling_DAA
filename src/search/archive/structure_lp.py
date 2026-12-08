"""Vlerësimi LP i dritareve dhe krahasimi me CP-SAT."""
from bisect import bisect_left, bisect_right
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from decimal import Decimal
from functools import lru_cache
from random import Random
from statistics import correlation, mean
from time import perf_counter

from ortools.linear_solver import pywraplp

from delivery.data import ROOT, iter_opportunities, load_candidates, load_json
from delivery.fixed_optimizer import solve_fixed

DATA = None
INDEX = None


def initialize():
    global DATA, INDEX
    DATA = load_candidates()
    options = defaultdict(list)
    for asteroid, station, _, arrival, masses in iter_opportunities(DATA):
        options[int(station)].append((int(arrival * 1000), int(asteroid), tuple(map(float, masses))))
    INDEX = {}
    for station, rows in options.items():
        rows.sort()
        INDEX[station] = ([r[0] for r in rows], rows)


@lru_cache(maxsize=4096)
def lp_value(windows):
    lp = pywraplp.Solver.CreateSolver("GLOP")
    score = lp.NumVar(0, lp.infinity(), "minimumi")
    capacities = {}
    for station, start, end in windows:
        totals = [lp.RowConstraint(0, lp.infinity(), "") for _ in range(3)]
        for total in totals:
            total.SetCoefficient(score, -1)
        arrivals, rows = INDEX[station]
        for _, asteroid, masses in rows[bisect_left(arrivals, start):bisect_right(arrivals, end)]:
            if asteroid not in capacities:
                capacities[asteroid] = lp.RowConstraint(0, 1, "")
            chosen = lp.NumVar(0, 1, "")
            capacities[asteroid].SetCoefficient(chosen, 1)
            for total, mass in zip(totals, masses):
                total.SetCoefficient(chosen, mass)
    lp.Maximize(score)
    if lp.Solve() != pywraplp.Solver.OPTIMAL:
        raise RuntimeError("GLOP nuk dha optimumin e relaksimit.")
    return score.solution_value()


def windows_json(windows):
    return [
        {"station_id": station, "start": Decimal(start) / 1000, "end": Decimal(end) / 1000}
        for station, start, end in windows
    ]


def benchmark(windows):
    start = perf_counter()
    upper = lp_value(windows)
    lp_seconds = perf_counter() - start
    result = solve_fixed(DATA, windows_json(windows), "score", 10)
    return upper, result["score"], lp_seconds, result["solver_status"]


def baseline():
    schedule = load_json(ROOT / "runs/improve/best_8.792028.json")
    return tuple(
        (row["station_id"], int(row["start"] * 1000), int(row["end"] * 1000))
        for row in sorted(schedule["station_windows"], key=lambda row: row["start"])
    )


def main():
    rng = Random(73)
    base = baseline()
    cases = [base]
    for i in range(len(base) - 1):
        variant = list(base)
        if i % 3 == 0:
            left, right = variant[i], variant[i + 1]
            variant[i], variant[i + 1] = (right[0], *left[1:]), (left[0], *right[1:])
        else:
            st, start, end = variant[i]
            next_st, next_start, next_end = variant[i + 1]
            shift = rng.choice((-500, -250, 250, 500))
            variant[i] = st, start, end + shift
            variant[i + 1] = next_st, next_start + shift, next_end
        cases.append(tuple(variant))
    with ProcessPoolExecutor(max_workers=4, initializer=initialize) as pool:
        rows = list(pool.map(benchmark, cases))
    for i, (upper, score, seconds, status) in enumerate(rows, 1):
        print(f"{i:02d} LP={upper:.6f} CP-SAT={score:.6f} diferenca={upper-score:.6f} {status}")
    print(f"Korrelacioni Pearson: {correlation([r[0] for r in rows], [r[1] for r in rows]):.6f}")
    print(f"Diferenca mesatare LP–CP-SAT: {mean(r[0]-r[1] for r in rows):.6f}")
    print(f"Vlerësime LP/sekondë për proces: {1/mean(r[2] for r in rows):.2f}")


if __name__ == "__main__":
    main()
