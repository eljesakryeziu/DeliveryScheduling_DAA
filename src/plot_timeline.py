"""Draw the original-model schedule and its arrival times."""

from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from validate_schedule import load_json, validate_schedule


def main():
    root = Path(__file__).resolve().parent.parent
    schedule = load_json(root / "schedule_esa_score_fixed_windows.json")
    data = load_json(root / "data" / "spoc" / "scheduling" / "candidates.txt")
    count, _, _, score, _, _ = validate_schedule(data, schedule)
    windows = sorted(schedule["station_windows"], key=lambda w: w["start"])
    arrivals = defaultdict(list)
    for delivery in schedule["deliveries"]:
        arrivals[delivery["station_id"]].append(float(delivery["arrival"]))

    fig, ax = plt.subplots(figsize=(12, 6))
    for row, window in enumerate(windows):
        start, end = float(window["start"]), float(window["end"])
        ax.barh(row, end - start, left=start, height=0.55, color="#b6dce0")
        times = arrivals[window["station_id"]]
        ax.scatter(times, [row] * len(times), s=13, color="#0f5962", zorder=3)
    ax.set_yticks(range(len(windows)), [f"Stacioni {w['station_id']}" for w in windows])
    ax.invert_yaxis()
    ax.set_xlabel("Koha e mbërritjes (ditë)")
    ax.set_title(
        f"Dritaret aktive dhe mbërritjet | {count} dërgesa | M_min = {score:.6f}"
    )
    ax.set_axisbelow(True)
    ax.grid(axis="x", alpha=0.2)
    fig.text(
        0.5,
        0.025,
        "Shiriti: dritarja aktive. Pika: mbërritja e një asteroidi.",
        ha="center",
    )
    fig.tight_layout(rect=(0, 0.06, 1, 1))
    target = root / "grafikat" / "orari_kohor.png"
    target.parent.mkdir(exist_ok=True)
    fig.savefig(target, dpi=180)
    plt.close(fig)
    print(f"Grafika u ruajt te {target.relative_to(root)}")


if __name__ == "__main__":
    main()
