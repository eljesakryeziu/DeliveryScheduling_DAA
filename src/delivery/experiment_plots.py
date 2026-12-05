"""Draw charts from validated experimental data."""
from collections import defaultdict
from decimal import Decimal

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from .data import ROOT, load_candidates, load_json
from .scoring import add_materials, empty_totals, weakest_material
from .validate import validate_schedule


def save_figure(figure, directory, title):
    figure.tight_layout()
    figure.savefig(directory / f"{title}.png", dpi=170)
    plt.close(figure)


def plot_experiments(records, output, config):
    folder = ROOT / "grafikat" / ("eksperiment_pilot" if config["kind"] == "pilot" else "eksperiment")
    folder.mkdir(parents=True, exist_ok=True)
    best = max(records, key=lambda record: record[1]["score"])
    archive = ROOT / "runs" / "lns_next.json"
    data = load_candidates()
    schedule = load_json(output / "trials" / best[0])
    selected_label = "orari më i mirë i provave"
    if archive.is_file():
        saved = load_json(archive)
        if saved["score"] > schedule["score"]:
            schedule = saved
            selected_label = "orari i ruajtur pas LNS"
    validate_schedule(data, schedule)

    fig, ax = plt.subplots(figsize=(10, 5))
    max_budget = max(r["budget_seconds"] for _, r in records if r["method"] in ("joint_lns", "fixed")) \
        if any(r["method"] in ("joint_lns", "fixed") for _, r in records) else None
    colors = {"joint_lns": "#176079", "fixed": "#ad622e"}
    labels = {"joint_lns": "Modeli i bashkuar + LNS", "fixed": "CP-SAT me dritare fikse"}
    added = set()
    for _, run in records:
        method = run["method"]
        if method not in colors or run["budget_seconds"] != max_budget:
            continue
        trace = run["trace"]
        line_label = labels[method] if method not in added else None
        added.add(method)
        times = [p["seconds"] for p in trace] + [run["runtime_seconds"]]
        scores = [p["score"] for p in trace] + [run["score"]]
        ax.step(times, scores, where="post", label=line_label, color=colors[method], alpha=0.75)
    ax.set(xlabel="Koha e matur (sekonda)", ylabel="M_min",
           title=f"Konvergjenca nga callback-u, limiti {max_budget} s" if max_budget else "Konvergjenca ende po mblidhet")
    if added:
        ax.legend()
    ax.grid(alpha=0.2)
    save_figure(fig, folder, "konvergjenca")

    windows = sorted(schedule["station_windows"], key=lambda row: row["start"])
    arrivals = defaultdict(list)
    for event in schedule["deliveries"]:
        arrivals[event["station_id"]].append(float(event["arrival"]))
    fig, ax = plt.subplots(figsize=(11, 6))
    for index, window in enumerate(windows):
        start, end = float(window["start"]), float(window["end"])
        ax.barh(index, end - start, left=start, height=0.56, color="#c0dae4")
        values = arrivals[window["station_id"]]
        ax.scatter(values, [index] * len(values), s=11, color="#176079")
    ax.set_yticks(range(len(windows)), [f"Stacioni {w['station_id']}" for w in windows])
    ax.invert_yaxis()
    ax.set(xlabel="Koha e mbërritjes (ditë)", title=f"Dritaret e stacioneve | {selected_label}", xlim=(0, 80))
    ax.grid(axis="x", alpha=0.2)
    save_figure(fig, folder, "orari_gantt")

    station_ids = sorted({int(s) for row in data.values() for s in row})
    totals = empty_totals(station_ids, Decimal(0))
    for event in schedule["deliveries"]:
        add_materials(totals, event["station_id"], event["materials"])
    _, low_station, low_material = weakest_material(totals)
    values = [[float(v) for v in totals[s]] for s in station_ids]
    fig, ax = plt.subplots(figsize=(7, 7))
    heat = ax.imshow(values, cmap="Blues", aspect="auto")
    for row, (station, amounts) in enumerate(zip(station_ids, values)):
        for col, amount in enumerate(amounts):
            weakest = station == low_station and col + 1 == low_material
            ax.text(col, row, f"{amount:.3f}", ha="center", va="center",
                    color="#8e290e" if weakest else ("white" if heat.norm(amount) > 0.62 else "#172d3e"),
                    fontweight="bold" if weakest else "normal",
                    bbox={"facecolor": "#fff0cf", "edgecolor": "#8e290e"} if weakest else None)
    ax.set_xticks(range(3), [f"Materiali {i}" for i in range(1, 4)])
    ax.set_yticks(range(len(station_ids)), [f"Stacioni {i}" for i in station_ids])
    ax.set_title(f"Materialet sipas stacionit | {selected_label}")
    fig.colorbar(heat, ax=ax, label="Sasia totale")
    save_figure(fig, folder, "materialet_heatmap")

    before = load_json(ROOT / "schedule_esa_score_fixed_windows.json")
    validate_schedule(data, before)
    fig, axes = plt.subplots(1, 2, figsize=(9, 4))
    for ax, numbers, title, pattern in (
        (axes[0], [len(before["deliveries"]), len(schedule["deliveries"])], "Dërgesa", "{}"),
        (axes[1], [float(before["score"]), float(schedule["score"])], "Pikët M_min", "{:.6f}"),
    ):
        bars = ax.bar(["Para", "Pas"], numbers, color=["#738596", "#176079"], width=0.55)
        ax.bar_label(bars, labels=[pattern.format(v) for v in numbers], padding=5)
        ax.set_ylim(0, max(1, max(numbers) * 1.2))
        ax.set_title(title)
    fig.suptitle(f"Para: dritaret fikse | Pas: {selected_label}")
    save_figure(fig, folder, "krahasimi_para_pas")
    print(f"Grafikat: {folder}", flush=True)

