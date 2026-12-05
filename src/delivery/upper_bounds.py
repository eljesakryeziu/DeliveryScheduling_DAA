"""Compute upper bounds for the joint Delivery Scheduling objective."""
import argparse
import csv
import json
import math
from collections import defaultdict
from decimal import Decimal, localcontext
from fractions import Fraction
from itertools import combinations
from pathlib import Path
from time import perf_counter

from ortools.linear_solver import pywraplp

from .data import MASS_SCALE, ROOT, TIME_SCALE, iter_opportunities, load_candidates, load_json, scaled
from .joint_optimizer import GAP, HORIZON
from .validate import validate_schedule


def analytical_inputs(data):
    station_ids = sorted({int(s) for row in data.values() for s in row})
    if not station_ids:
        raise ValueError("Dataseti nuk ka stacione.")
    maxima = defaultdict(lambda: [0, 0, 0])
    for asteroid, _, _, _, materials in iter_opportunities(data):
        for material, mass in enumerate(materials):
            units = scaled(mass, MASS_SCALE)
            if units < 0:
                raise ValueError("Sasitë e materialeve duhet të jenë jonegative.")
            maxima[asteroid][material] = max(maxima[asteroid][material], units)

    sums = [sum(row[material] for row in maxima.values()) for material in range(3)]
    return station_ids, sums


def decimal_text(number, places=6):
    with localcontext() as context:
        context.prec = 50
        return f"{Decimal(number.numerator) / Decimal(number.denominator):.{places}f}"


def rounded_upper(number):
    # The reported decimal must remain an upper bound.
    units = math.ceil(number * MASS_SCALE)
    return Fraction(units, MASS_SCALE)


class BoundedLP:
    """Store exact integer rows to certify a bound from GLOP multipliers."""

    def __init__(self):
        self.solver = pywraplp.Solver.CreateSolver("GLOP")
        if self.solver is None:
            raise RuntimeError("GLOP mungon në instalimin e OR-Tools.")
        self.upper_bounds = []
        self.rows = []

    def variable(self, name, upper):
        variable = self.solver.NumVar(0, upper, name)
        self.upper_bounds.append(upper)
        return variable

    def add_le(self, terms, right):
        row = self.solver.RowConstraint(-self.solver.infinity(), right, "")
        entries = [(variable.index(), coefficient) for variable, coefficient in terms if coefficient]
        for variable, coefficient in entries:
            row.SetCoefficient(self.solver.variable(variable), coefficient)
        self.rows.append((row, entries, right))

    def certify_upper_bound(self, objective_index):
        # For any y >= 0 and 0 <= x_j <= U_j,
        # c*x <= y*b + sum_j U_j * max(0, c_j - (A^T y)_j).
        # Treat returned floating multipliers as exact decimal rationals.
        residuals = [Fraction(0)] * len(self.upper_bounds)
        residuals[objective_index] = Fraction(1)
        bound = Fraction(0)
        for row, entries, right in self.rows:
            raw = row.dual_value()
            if not math.isfinite(raw):
                raise RuntimeError("GLOP ktheu një shumëzues dual jofundor.")
            multiplier = Fraction(str(max(raw, 0.0)))
            if not multiplier:
                continue
            bound += multiplier * right
            for index, coefficient in entries:
                residuals[index] -= multiplier * coefficient

        return bound + sum(
            upper * residual
            for upper, residual in zip(self.upper_bounds, residuals)
            if residual > 0
        )


def solve_lp(data, stations, material_sums, seconds):
    started = perf_counter()
    lp = BoundedLP()
    lp.solver.SetTimeLimit(math.ceil(seconds * 1000))
    starts = {s: lp.variable(f"start_{s}", HORIZON) for s in stations}
    ends = {s: lp.variable(f"end_{s}", HORIZON) for s in stations}
    for station in stations:
        lp.add_le([(starts[station], 1), (ends[station], -1)], 0)

    # Valid for any order: all durations and the mandatory gaps fit in the horizon.
    lp.add_le(
        [(ends[s], 1) for s in stations] + [(starts[s], -1) for s in stations],
        HORIZON - GAP * (len(stations) - 1),
    )

    big_m = HORIZON + GAP
    for first, second in combinations(stations, 2):
        before = lp.variable(f"before_{first}_{second}", 1)
        # before=1 means first precedes second; allow fractional orders in the LP.
        lp.add_le([(ends[first], 1), (starts[second], -1), (before, big_m)], HORIZON)
        lp.add_le([(ends[second], 1), (starts[first], -1), (before, -big_m)], -GAP)

    asteroid_choices = defaultdict(list)
    station_materials = defaultdict(list)
    eligible = 0
    for asteroid, station, index, arrival, materials in iter_opportunities(data):
        time = scaled(arrival, TIME_SCALE)
        if not 0 <= time <= HORIZON:
            continue  # These delivery variables are fixed to zero by the original horizon.
        station = int(station)
        choice = lp.variable(f"x_{asteroid}_{station}_{index}", 1)
        # x=1 requires start <= arrival <= end; x=0 leaves the full time domain.
        lp.add_le([(starts[station], 1), (choice, HORIZON - time)], HORIZON)
        lp.add_le([(ends[station], -1), (choice, time)], 0)
        asteroid_choices[asteroid].append(choice)
        for material, amount in enumerate(materials):
            station_materials[station, material].append((choice, -scaled(amount, MASS_SCALE)))
        eligible += 1

    for choices in asteroid_choices.values():
        lp.add_le([(choice, 1) for choice in choices], 1)

    minimum = lp.variable("minimum_mass", min(material_sums))
    for station in stations:
        for material in range(3):
            lp.add_le([(minimum, 1)] + station_materials[station, material], 0)

    objective = lp.solver.Objective()
    objective.SetCoefficient(minimum, 1)
    objective.SetMaximization()
    outcome = lp.solver.Solve()
    if outcome != pywraplp.Solver.OPTIMAL:
        raise RuntimeError(f"GLOP nuk provoi optimumin brenda limitit (status {outcome}).")

    certificate = lp.certify_upper_bound(minimum.index()) / MASS_SCALE
    return certificate, {
        "status": "OPTIMAL",
        "solver_version": lp.solver.SolverVersion(),
        "primal_objective": objective.Value() / MASS_SCALE,
        "exact_dual_upper_bound": str(certificate),
        "runtime_seconds": perf_counter() - started,
        "variables": lp.solver.NumVariables(),
        "constraints": lp.solver.NumConstraints(),
        "delivery_variables": eligible,
    }


def read_joint_bound(data, path):
    record = load_json(path)
    validate_schedule(data, record)
    if record.get("model") != "joint_cp_sat":
        raise ValueError("Kufiri CP-SAT duhet të vijë nga ekzekutimi i modelit të bashkuar.")
    bound = record.get("score_upper_bound")
    if bound is None or not math.isfinite(bound) or bound < record["score"]:
        raise ValueError("Skedari CP-SAT nuk ka kufi të sipërm të përdorshëm.")
    return Fraction(bound)


def bound_row(name, upper, score):
    if upper < score:
        raise ValueError(f"Kufiri {name} është nën pikët e një orari të verifikuar.")
    gap = upper - score
    return {
        "bound_type": name,
        "upper_bound": decimal_text(upper),
        "best_feasible": decimal_text(score),
        "absolute_gap": decimal_text(gap),
        "relative_gap_pct": decimal_text(100 * gap / upper if upper else Fraction(0), 4),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--schedule", type=Path, default=ROOT / "runs" / "lns_next.json")
    parser.add_argument("--joint-run", type=Path, default=ROOT / "runs" / "joint_best.json")
    parser.add_argument("--lp-time-limit", type=float, default=60)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "runs" / "bounds")
    args = parser.parse_args()
    if not math.isfinite(args.lp_time_limit) or args.lp_time_limit <= 0:
        parser.error("--lp-time-limit must be positive and finite")

    try:
        data = load_candidates()
        schedule = load_json(args.schedule)
        _, _, _, verified, _, _ = validate_schedule(data, schedule)
        best = Fraction(verified)
        stations, sums = analytical_inputs(data)
        materials = [Fraction(total, MASS_SCALE * len(stations)) for total in sums]
        analytical = min(materials)
        joint = read_joint_bound(data, args.joint_run)
        print("Po zgjidh relaksimin LP të modelit të bashkuar...", flush=True)
        lp, lp_info = solve_lp(data, stations, sums, args.lp_time_limit)
        rows = [
            bound_row("analytical_no_windows", rounded_upper(analytical), best),
            bound_row("joint_lp_relaxation", rounded_upper(lp), best),
            bound_row("joint_cp_sat_bound", rounded_upper(joint), best),
        ]

        overlap = load_json(ROOT / "schedule_340_overlap.json")
        _, _, _, overlap_score, _, _ = validate_schedule(data, overlap, allow_overlap=True)
        result = {
            "best_schedule": args.schedule.name,
            "joint_run": args.joint_run.name,
            "station_count": len(stations),
            "analytical_bounds_per_material": [
                {"material": index, "exact": str(value), "upper_bound": decimal_text(rounded_upper(value))}
                for index, value in enumerate(materials, 1)
            ],
            "lp": lp_info,
            "relative_gap_formula": "(upper_bound - best_feasible) / upper_bound * 100",
            "bounds": rows,
            "relaxed_feasible_score_not_a_bound": str(overlap_score),
        }
        args.output_dir.mkdir(parents=True, exist_ok=True)
        (args.output_dir / "bounds.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        with (args.output_dir / "bounds.csv").open("w", encoding="utf-8", newline="") as file:
            writer = csv.DictWriter(file, fieldnames=rows[0])
            writer.writeheader()
            writer.writerows(rows)
    except (ValueError, OSError, KeyError, RuntimeError) as error:
        parser.exit(1, f"Llogaritja dështoi: {error}\n")

    print("Metoda | Kufiri | Diferenca | Diferenca (%)")
    for row in rows:
        print(f"{row['bound_type']} | {row['upper_bound']} | "
              f"{row['absolute_gap']} | {row['relative_gap_pct']}")
    print(f"Rezultati me mbivendosje: {overlap_score:.6f} (orar i gjetur, pa provë optimaliteti).")
    print(f"Skedarët: {args.output_dir}")

