from decimal import Decimal
from ortools.sat.python import cp_model
from delivery.data import ROOT, load_candidates, load_json
from delivery.joint_optimizer import (
    add_starting_schedule, build_model, extract_schedule, save_checkpoint,
)

data = load_candidates()
hint = load_json(ROOT / "runs/improve/best_9.428259.json")
joint = build_model(data)
best = add_starting_schedule(joint, data, hint)
joint.model.add(joint.objective >= best + 1000)
windows = sorted(hint["station_windows"], key=lambda row: row["start"])
for window in windows:
    station = window["station_id"]
    for variable, field in ((joint.starts[station], "start"), (joint.ends[station], "end")):
        center = int(window[field] * 1000)
        joint.model.add_linear_constraint(variable, center - 1000, center + 1000)
for first, second in zip(windows, windows[1:]):
    joint.model.add(joint.starts[second["station_id"]] >= joint.ends[first["station_id"]] + 1001)

class RuajPermiresimet(cp_model.CpSolverSolutionCallback):
    def __init__(self, baseline):
        super().__init__()
        self.best = baseline

    def on_solution_callback(self):
        schedule, score = extract_schedule(joint, self.value)
        if score > self.best:
            save_checkpoint(ROOT / "runs/improve/logs/rank7_20261208_152530_candidate.json",
                            data, schedule, score,
                            {"method": "cp_sat_fokusuar", "seed": 101, "workers": 8})
            self.best = score
            print(f"Përmirësim: {score / 1_000_000:.6f} pas {self.wall_time:.1f} s", flush=True)
        if score >= 9_433_000:
            self.stop_search()

solver = cp_model.CpSolver()
solver.parameters.max_time_in_seconds = 300
solver.parameters.num_search_workers = 8
solver.parameters.random_seed = 101
print("Nisi prova me renditje fikse dhe kufij ±1 ditë.", flush=True)
status = solver.solve(joint.model, RuajPermiresimet(best))
print(f"Statusi: {solver.status_name(status)} | Koha: {solver.wall_time:.1f} s", flush=True)






