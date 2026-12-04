import json
from decimal import Decimal
from pathlib import Path


def main():
    root = Path(__file__).resolve().parent.parent
    dataset_path = root / "data" / "spoc" / "scheduling" / "candidates.txt"

    with dataset_path.open(encoding="utf-8") as file:
        data = json.load(file, parse_float=Decimal)

    stations = sorted(
        {station for row in data.values() for station in row},
        key=int,
    )
    if len(data) != 340 or len(stations) != 12:
        raise ValueError("Priten 340 asteroidë dhe 12 stacione.")

    totals = {station: [Decimal(0)] * 3 for station in stations}
    arrivals = {station: [] for station in stations}
    deliveries = []

    for asteroid in sorted(data, key=int):
        options = [
            (station, index, arrival, materials)
            for station, candidates in data[asteroid].items()
            for index, (arrival, *materials) in enumerate(candidates)
        ]

        if not options:
            raise ValueError(f"Asteroidi {asteroid} s'ka asnjë mundësi dërgese.")

        # Përparësi ka stacioni me minimumin më të vogël deri tash.
        # Kur minimumi është i njëjtë, preferohet dërgesa që e rrit më shumë.
        def priority(option):
            station, index, _, materials = option
            current = totals[station]
            updated_minimum = min(
                total + amount for total, amount in zip(current, materials)
            )
            return (
                min(current),
                -updated_minimum,
                -sum(materials),
                len(arrivals[station]),
                int(station),
                index,
            )

        station, index, arrival, materials = min(options, key=priority)

        for material_index, amount in enumerate(materials):
            totals[station][material_index] += amount

        arrivals[station].append(arrival)
        deliveries.append(
            {
                "asteroid_id": int(asteroid),
                "station_id": int(station),
                "opportunity_index": index,
                "arrival": float(arrival),
                "materials": [float(amount) for amount in materials],
            }
        )

    windows = [
        {
            "station_id": int(station),
            "start": float(min(arrivals[station])),
            "end": float(max(arrivals[station])),
        }
        for station in stations
        if arrivals[station]
    ]
    score = min(min(amounts) for amounts in totals.values())

    result = {
        "overlap_allowed": True,
        "delivery_count": len(deliveries),
        "score": float(score),
        "station_windows": windows,
        "deliveries": deliveries,
    }

    output = root / "schedule_340_overlap.json"
    output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")

    print("Eksperiment me mbivendosje të lejuar")
    print(f"Dërgesa: {len(deliveries)}/{len(data)}")
    print(f"Stacione me dërgesa: {len(windows)}/{len(stations)}")
    print(f"Pikët e orarit: {score:.6f}")
    print(f"Skedari: {output.name}")


if __name__ == "__main__":
    main()
