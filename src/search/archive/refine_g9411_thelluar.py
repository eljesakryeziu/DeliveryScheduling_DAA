"""Rafinon dritaret më të mira me modelin e plotë të caktimit."""
import argparse
from time import perf_counter

from ortools.sat.python import cp_model

from delivery.data import ROOT, load_candidates, load_json
from delivery.joint_optimizer import (
    add_starting_schedule, build_model, extract_schedule, save_checkpoint,
)
from structure_search import windows

LOGS = ROOT / "runs/improve/logs"


class Checkpoint(cp_model.CpSolverSolutionCallback):
    def __init__(self, joint, data, best, label):
        super().__init__()
        self.joint, self.data, self.best, self.label = joint, data, best, label

    def on_solution_callback(self):
        if self.value(self.joint.objective) <= self.best:
            return
        schedule, score = extract_schedule(self.joint, self.value)
        self.best = score
        save_checkpoint(LOGS / f"{self.label}_{score}.json", self.data, schedule, score,
                        {"method": self.label})
        print(f"Përmirësim {score/1e6:.6f} pas {self.wall_time:.1f} s", flush=True)
        if score >= 9_600_000:
            self.stop_search()


def refine(data, layout, best, seconds, workers, seed, label, radius=0, hint=None):
    joint = build_model(data)
    if hint is not None:
        add_starting_schedule(joint, data, hint)
    for station, start, end in layout:
        joint.model.add_linear_constraint(joint.starts[station], start-radius, start+radius)
        joint.model.add_linear_constraint(joint.ends[station], end-radius, end+radius)
    for left, right in zip(layout, layout[1:]):
        joint.model.add(joint.starts[right[0]] >= joint.ends[left[0]] + 1001)
    if radius:
        joint.model.add(joint.objective >= best + 1000)
    solver = cp_model.CpSolver()
    solver.parameters.num_search_workers = workers
    solver.parameters.max_time_in_seconds = seconds
    solver.parameters.random_seed = seed
    solver.parameters.linearization_level = 2
    callback = Checkpoint(joint, data, best if radius else -1, label)
    status = solver.solve(joint.model, callback)
    score = solver.objective_value / 1e6 if status in (cp_model.OPTIMAL, cp_model.FEASIBLE) else None
    print(f"{label}: {solver.status_name(status)} | M_min={score} | {solver.wall_time:.1f} s", flush=True)
    return callback.best


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--seconds", type=int, default=90)
    parser.add_argument("--joint", action="store_true")
    parser.add_argument('--budget', type=int, default=9000)
    args = parser.parse_args()
    deadline = perf_counter() + args.budget
    data = load_candidates()
    entries = load_json(LOGS / "goditje9404_top20.json")
    best = 9_279_116
    finalists = []
    for i, (bound, order, cuts) in enumerate(entries[:args.limit],1):
        print(f"Struktura {i}: LP={bound:.6f}", flush=True)
        label = f"struktura_g9411_thelluar_{i:02d}"
        layout = windows(order,cuts)
        hint = load_json(ROOT / "runs/improve/best_9.411689.json")
        score = refine(data,layout,best,args.seconds,args.workers,73,label,hint=hint)
        best = max(best,score)
        if score >= 0:
            finalists.append((score,layout,label))
        if best >= 9_600_000:
            return
    if args.joint:
        for score,layout,label in sorted(finalists,reverse=True):
            if score < best - 150_000:
                continue
            hint = load_json(LOGS / f"{label}.json")
            layout = tuple((st,a,b) for st,a,b in layout)
            for radius in (1000,2000,4000):
                for seed in (73,101):
                    if deadline - perf_counter() < 1200:
                        print('U arrit buxheti i rafinimit.', flush=True)
                        return
                    best = max(best,refine(data,layout,best,1200,args.workers,seed,
                               f"{label}_r{radius}_s{seed}",radius,hint))
                    if best >= 9_600_000:
                        return


if __name__ == "__main__":
    main()










