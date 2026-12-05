from pathlib import Path

import matplotlib.pyplot as plt

from delivery.data import load_json


def main():
    root = Path(__file__).resolve().parent.parent
    cases = [
        ("Përparësi dërgesave\nPa mbivendosje", "schedule_max_long.json", "#2563eb"),
        (
            "Përparësi pikëve\nTë njëjtat dritare",
            "schedule_esa_score_fixed_windows.json",
            "#0f766e",
        ),
        (
            "Me mbivendosje\nEksperiment",
            "schedule_340_overlap.json",
            "#ea580c",
        ),
    ]

    labels, counts, scores, colors = [], [], [], []

    for label, filename, color in cases:
        path = root / filename
        if not path.is_file():
            raise SystemExit(f"Nuk u gjet {filename} në dosjen kryesore të projektit.")

        result = load_json(path, parse_float=float)
        labels.append(label)
        counts.append(len(result["deliveries"]))
        scores.append(result["score"])
        colors.append(color)

    fig, (left, right) = plt.subplots(1, 2, figsize=(12, 5.5))
    fig.suptitle("Delivery Scheduling — krahasimi i orareve", fontweight="bold")

    bars = left.bar(labels, counts, color=colors, width=0.6)
    left.set_title("Asteroidët e caktuar")
    left.set_ylabel("Numri i dërgesave")
    left.set_ylim(0, 380)
    left.bar_label(bars, labels=[f"{count}/340" for count in counts], padding=5)

    bars = right.bar(labels, scores, color=colors, width=0.6)
    right.set_title("Totali më i vogël ndër stacionet dhe materialet")
    right.set_ylabel("Pikët (M_min)")
    right.set_ylim(0, max(1, max(scores) * 1.2))
    right.bar_label(bars, labels=[f"{score:.6f}" for score in scores], padding=5)

    for ax in (left, right):
        ax.set_axisbelow(True)
        ax.grid(axis="y", alpha=0.25)
        ax.tick_params(axis="x", labelsize=9, length=0)

    fig.text(
        0.5,
        0.025,
        "Dy oraret e para përdorin të njëjtat dritare, me së paku 1 ditë hapësirë.\n"
        "Eksperimenti portokalli lejon që stacionet të punojnë njëkohësisht.",
        ha="center",
        fontsize=9,
    )
    fig.tight_layout(rect=(0, 0.10, 1, 0.94))

    output = root / "grafikat" / "krahasimi_i_tri_orareve.png"
    output.parent.mkdir(exist_ok=True)
    fig.savefig(output, dpi=180, bbox_inches="tight")
    plt.close(fig)

    print("Grafika u ruajt te grafikat/krahasimi_i_tri_orareve.png")


if __name__ == "__main__":
    main()
