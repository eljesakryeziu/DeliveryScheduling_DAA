"""Build window bounds directly from the assigned arrival times."""


def tighten_windows(schedule):
    bounds = {}
    for delivery in schedule["deliveries"]:
        station = delivery["station_id"]
        arrival = delivery["arrival"]
        start, end = bounds.get(station, (arrival, arrival))
        bounds[station] = min(start, arrival), max(end, arrival)

    windows = []
    removed = set()
    for window in schedule["station_windows"]:
        station = window["station_id"]
        if station in bounds:
            start, end = bounds[station]
            windows.append({**window, "start": start, "end": end})
        else:
            removed.add(station)

    result = {**schedule, "station_windows": windows}
    if "unused_station_ids" in result:
        result["unused_station_ids"] = sorted(set(result["unused_station_ids"]) | removed)
    return result

