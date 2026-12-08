"""Liron dritaret dhe caktimet e grupeve të mëdha të stacioneve."""
from ortools.sat.python import cp_model

from delivery.data import ROOT, load_candidates, load_json, scaled
from delivery.joint_optimizer import add_starting_schedule, build_model
from refine_934 import Checkpoint

BASE = ROOT / "runs/improve/best_9.411689.json"


def main():
    data = load_candidates()
    hint = load_json(BASE)
    windows = sorted(hint["station_windows"], key=lambda row: row["start"])
    order = [w["station_id"] for w in windows]
    chosen = {(d["asteroid_id"], d["station_id"], d["opportunity_index"])
              for d in hint["deliveries"]}
    best = scaled(hint["score"], 1_000_000)
    for trial, offset in enumerate((0, 2, 4, 6), 1):
        free = set(order[offset:offset+6])
        joint = build_model(data)
        add_starting_schedule(joint, data, hint)
        joint.model.add(joint.objective >= best + 1000)
        for a, b in zip(order, order[1:]):
            joint.model.add(joint.starts[b] >= joint.ends[a] + 1001)
        for w in windows:
            station = w["station_id"]
            if station not in free:
                joint.model.add(joint.starts[station] == scaled(w["start"], 1000))
                joint.model.add(joint.ends[station] == scaled(w["end"], 1000))
        for var, option in joint.choices:
            if option.station not in free:
                joint.model.add(var == int(option.key in chosen))
        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = 180
        solver.parameters.num_search_workers = 6
        solver.parameters.random_seed = 73 + trial
        callback = Checkpoint(joint, data, best, f"lns_gjere9411_{trial}")
        print(f"Prova {trial}: lirohen {sorted(free)}", flush=True)
        status = solver.solve(joint.model, callback)
        best = max(best, callback.best)
        print(f"Prova {trial}: {solver.status_name(status)} | {solver.wall_time:.1f} s | më i miri {best/1e6:.6f}", flush=True)
        if best >= 9_600_000:
            return


if __name__ == "__main__":
    main()
