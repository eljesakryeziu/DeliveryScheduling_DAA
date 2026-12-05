from decimal import Decimal
from itertools import pairwise

from .scoring import add_materials, empty_totals, weakest_material


SCORE_TOLERANCE = Decimal("0.000000001")


ARRIVAL_HORIZON_DAYS = 80


def station_gaps(windows):
    ordered = sorted(windows, key=lambda w: (w["start"], w["end"], w["station_id"]))
    for first, second in pairwise(ordered):
        yield first["station_id"], second["station_id"], second["start"] - first["end"]


def gap_summary(schedule, allow_overlap=False):
    if allow_overlap:
        return "Marzhi i hapësirës: nuk zbatohet në eksperimentin me mbivendosje."
    gaps = list(station_gaps(schedule["station_windows"]))
    if not gaps:
        return "Marzhi i hapësirës: nuk ka dy dritare për krahasim."
    first, second, minimum = min(gaps, key=lambda row: row[2])
    maximum = max(gap for _, _, gap in gaps)
    return (
        f"Hapësira mes dritareve: {minimum:.3f}–{maximum:.3f} ditë. "
        f"Marzhi minimal mbi 1 ditë: {minimum - 1:.3f} ditë "
        f"(stacionet {first} dhe {second})."
    )


def validate_schedule(data, schedule, allow_overlap=False, *, minimum_gap=1):
    station_ids = {int(station) for row in data.values() for station in row}
    windows = {}

    for window in schedule["station_windows"]:
        station = window["station_id"]
        start, end = window["start"], window["end"]

        if station not in station_ids or station in windows:
            raise ValueError(f"Stacion i panjohur ose i përsëritur: {station}.")
        if not 0 <= start <= end:
            raise ValueError(f"Dritare e pavlefshme për stacionin {station}.")

        windows[station] = (start, end)

    if not allow_overlap:
        for first, second, gap in station_gaps(schedule["station_windows"]):
            if gap < minimum_gap:
                raise ValueError(
                    f"Mes stacioneve {first} dhe {second} ka më pak se "
                    + ("një ditë." if minimum_gap == 1 else f"{minimum_gap} ditë.")
                )

    totals = empty_totals(station_ids, Decimal(0))
    assigned = set()
    served = set()

    for delivery in schedule["deliveries"]:
        asteroid = delivery["asteroid_id"]
        station = delivery["station_id"]
        arrival = delivery["arrival"]
        materials = delivery["materials"]

        if asteroid in assigned:
            raise ValueError(f"Asteroidi {asteroid} është caktuar dy herë.")
        if station not in windows:
            raise ValueError(f"Stacioni {station} nuk ka dritare aktive.")

        if not 0 <= arrival <= ARRIVAL_HORIZON_DAYS:
            raise ValueError(f"Asteroidi {asteroid} mbërrin jashtë horizontit 0–80 ditë.")

        candidates = data.get(str(asteroid), {}).get(str(station), [])
        selected = [arrival, *materials]

        if "opportunity_index" in delivery:
            index = delivery["opportunity_index"]
            if (
                type(index) is not int
                or not 0 <= index < len(candidates)
                or candidates[index] != selected
            ):
                raise ValueError(f"Indeks i pavlefshëm për asteroidin {asteroid}.")
        elif selected not in candidates:
            raise ValueError(f"Dërgesa për asteroidin {asteroid} mungon në dataset.")

        start, end = windows[station]
        if not start <= arrival <= end:
            raise ValueError(f"Asteroidi {asteroid} mbërrin jashtë dritares.")

        assigned.add(asteroid)
        served.add(station)

        add_materials(totals, station, materials)

    if "delivery_count" in schedule and schedule["delivery_count"] != len(assigned):
        raise ValueError("Numri i dërgesave në JSON nuk përputhet me listën.")

    score, weakest_station, weakest_material_index = weakest_material(totals)

    if abs(score - schedule["score"]) > SCORE_TOLERANCE:
        raise ValueError(
            f"Pikët e ruajtura janë {schedule['score']}, "
            f"ndërsa pikët e rillogaritura janë {score}."
        )

    return (
        len(assigned),
        len(served),
        len(station_ids),
        score,
        weakest_station,
        weakest_material_index,
    )


