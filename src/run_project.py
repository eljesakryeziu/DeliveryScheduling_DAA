import argparse
import json
import webbrowser
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def schedule_page(path, label, note):
    schedule = json.loads((ROOT / path).read_text(encoding="utf-8"))
    stations = defaultdict(list)
    for delivery in schedule["deliveries"]:
        stations[delivery["station_id"]].append(delivery)

    rows = []
    for station, deliveries in sorted(stations.items()):
        deliveries.sort(key=lambda delivery: delivery["arrival"])
        first, last = deliveries[0]["arrival"], deliveries[-1]["arrival"]
        details = "".join(
            f'<tr><td>{delivery["asteroid_id"]}</td><td>{delivery["arrival"]:.3f}</td></tr>'
            for delivery in deliveries
        )
        rows.append(f"""
        <details>
          <summary>
            <strong>Stacioni {station}</strong>
            <span>{len(deliveries)} asteroidë</span>
            <span>{first:.3f}–{last:.3f} ditë</span>
            <meter min="0" max="{max(map(len, stations.values()))}"
                   value="{len(deliveries)}" aria-label="Numri i asteroidëve"></meter>
          </summary>
          <table>
            <thead><tr><th>Asteroidi</th><th>Dita e mbërritjes</th></tr></thead>
            <tbody>{details}</tbody>
          </table>
        </details>""")

    return f"""
    <h2>{label}</h2>
    <p class="note">{note}</p>
    <div class="totals">
      <p><strong>{len(schedule["deliveries"])}/340</strong> asteroidë të caktuar</p>
      <p><strong>{len(stations)}/12</strong> stacione</p>
      <p><strong>{schedule["score"]:.6f}</strong> M<sub>min</sub></p>
    </div>
    <h3>Dërgesat sipas stacionit</h3>
    <p>Kohët janë në ditë nga fillimi i planifikimit. Hape një stacion për listën e asteroidëve.</p>
    {"".join(rows)}"""


def main():
    parser = argparse.ArgumentParser(description="Hap pamjen e orareve të dërgesave.")
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()

    official = schedule_page(
        "runs/improve/best_9.431701.json",
        "Orari më i mirë",
        "Kontrolluar lokalisht me evaluatorin zyrtar të ESA-s. Fitness −9.431701660156.",
    )
    experiment = schedule_page(
        "schedule_340_overlap.json",
        "Orari eksperimental",
        "Ky variant lejon mbivendosjen e dritareve dhe është i pavlefshëm për dorëzim në ESA.",
    )
    template = Path(__file__).with_name("dashboard.html").read_text(encoding="utf-8")
    output = ROOT / "results" / "dashboard.html"
    output.parent.mkdir(exist_ok=True)
    output.write_text(
        template.replace("{{official}}", official).replace("{{experiment}}", experiment),
        encoding="utf-8",
    )
    if not args.no_browser and not webbrowser.open(output.as_uri()):
        parser.exit(1, f"Shfletuesi nuk u hap. Faqja u ruajt te {output}\n")


if __name__ == "__main__":
    main()

