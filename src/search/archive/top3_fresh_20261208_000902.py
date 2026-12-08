"""Kërkon renditje dhe prerje të ndryshme me vlerësuesin LP."""
import json
from bisect import bisect_right
from concurrent.futures import ProcessPoolExecutor
from math import exp
from random import Random
from time import perf_counter

import structure_lp as lp

LOGS = lp.ROOT / "runs/improve/logs"
GAP = 1001


def windows(order, cuts):
    return tuple(zip(order, (0, *(cut + GAP for cut in cuts)), (*cuts, 80000)))


def mutate(order, cuts, times, rng):
    order, cuts = list(order), list(cuts)
    action = rng.randrange(6)
    if action < 3:
        i = rng.randrange(11)
        j = i + 1 if action == 0 else rng.randrange(i + 1, 12)
        if action == 2:
            order[i:j+1] = reversed(order[i:j+1])
        else:
            order[i], order[j] = order[j], order[i]
    else:
        i = rng.randrange(11)
        low = 0 if i == 0 else cuts[i-1] + GAP
        high = 80000 - GAP if i == 10 else cuts[i+1] - GAP
        target = cuts[i] + rng.choice((-1, 1)) * rng.randint(10, 3000)
        eligible = times[bisect_right(times, low-1):bisect_right(times, high)]
        if eligible:
            cuts[i] = min(eligible, key=lambda time: abs(time-target))
    return tuple(order), tuple(cuts)


def search(task):
    seed, order, cuts, iterations = task
    rng = Random(seed)
    times = sorted({arrival for arrivals, _ in lp.INDEX.values() for arrival in arrivals})
    current = best = lp.lp_value(windows(order, cuts))
    top = (best, order, cuts)
    archive = {order: top}
    stall = 0
    for step in range(iterations):
        if stall >= 25:
            current, order, cuts = top
            stall = 0
        stall += 1
        maybe_order, maybe_cuts = order, cuts
        if step % 3 == 0:
            for i in rng.sample(range(11), rng.randint(2, 4)):
                trial = list(maybe_cuts)
                low = 0 if i == 0 else trial[i-1] + GAP
                high = 80000 - GAP if i == 10 else trial[i+1] - GAP
                aim = trial[i] + rng.choice((-1, 1)) * rng.randint(500, 4000)
                options = times[bisect_right(times, low-1):bisect_right(times, high)]
                if options:
                    trial[i] = min(options, key=lambda time: abs(time-aim))
                    maybe_cuts = tuple(trial)
        else:
            maybe_order, maybe_cuts = mutate(order, cuts, times, rng)
        candidate = lp.lp_value(windows(maybe_order, maybe_cuts))
        previous = archive.get(maybe_order)
        if previous is None or candidate > previous[0]:
            archive[maybe_order] = (candidate, maybe_order, maybe_cuts)
        if candidate > best:
            best, top = candidate, (candidate, maybe_order, maybe_cuts)
            stall = 0
        temperature = max(.035, .45 * (1 - step / iterations))
        if candidate >= current or (candidate >= best - .3 and rng.random() < exp((candidate-current)/temperature)):
            order, cuts, current = maybe_order, maybe_cuts, candidate
    return sorted(archive.values(), reverse=True)[:20]


def cuts_for(rows, arrivals):
    cuts = tuple(arrivals[bisect_right(arrivals, end)-1] for _, _, end in rows[:-1])
    if any(b-a < GAP for a,b in zip(cuts,cuts[1:])):
        return None
    return cuts


def main():
    lp.initialize()
    arrivals = sorted({arrival for times, _ in lp.INDEX.values() for arrival in times})
    rng = Random(407)
    schedule = lp.load_json(lp.ROOT / "runs/improve/best_9.428259.json")
    rows = tuple((w["station_id"], int(w["start"] * 1000), int(w["end"] * 1000))
                 for w in sorted(schedule["station_windows"], key=lambda w: w["start"]))
    base_order = tuple(row[0] for row in rows)
    base_cuts = cuts_for(rows, arrivals)
    starts = [(base_order, base_cuts)]
    historical = []
    for path in sorted((lp.ROOT / "runs").glob("*.json")) + sorted((lp.ROOT / "runs/improve").glob("best_*.json")):
        record = lp.load_json(path)
        if not isinstance(record, dict) or len(record.get("station_windows", [])) != 12:
            continue
        ordered = sorted(record["station_windows"], key=lambda row: row["start"])
        if any(b["start"]-a["end"] < lp.Decimal("1.0005") for a,b in zip(ordered,ordered[1:])):
            continue
        historic = tuple((w["station_id"],int(w["start"]*1000),int(w["end"]*1000)) for w in ordered)
        cuts = cuts_for(historic, arrivals)
        if cuts:
            historical.append((float(record["score"]),tuple(w[0] for w in historic),cuts))
    starts.extend((order,cuts) for _,order,cuts in sorted(historical,reverse=True)[:10])
    equal = tuple(arrivals[bisect_right(arrivals, i*80000//12-500)-1] for i in range(1,12))
    starts.extend((tuple(rng.sample(base_order,12)),equal) for _ in range(208))
    archive = {}
    checkpoint = LOGS / 'top3_fresh_20261208_000902_top20.json'
    if checkpoint.exists():
        for score, order, cuts in json.loads(checkpoint.read_text(encoding='utf-8')):
            archive[tuple(order)] = (score, tuple(order), tuple(cuts))
        starts.clear()
    begin = perf_counter()
    logical_round = 0
    with ProcessPoolExecutor(max_workers=4, initializer=lp.initialize) as pool:
        while perf_counter() - begin < 7200:
            if starts:
                batch, starts = starts[:8], starts[8:]
                iterations = 90
            else:
                leaders = sorted(archive.values(),reverse=True)[:20]
                batch = [(order,cuts) for _,order,cuts in rng.choices(leaders,k=8)]
                iterations = 450
            tasks = [(rng.randrange(2**31),order,cuts,iterations) for order,cuts in batch]
            for packet in pool.map(search,tasks):
                for score,order,cuts in packet:
                    if order not in archive or score > archive[order][0]:
                        archive[order] = (score,order,cuts)
            logical_round += 1
            top = sorted(archive.values(),reverse=True)[:20]
            temp = LOGS / "top3_fresh_20261208_000902_top20.tmp"
            temp.write_text(json.dumps(top,indent=2),encoding="utf-8")
            temp.replace(LOGS / "top3_fresh_20261208_000902_top20.json")
            print(f"Raundi {logical_round} | {perf_counter()-begin:.1f} s | LP më i mirë {top[0][0]:.6f} | {len(archive)} renditje",flush=True)
            if top[0][0] >= 9.65:
                print("U gjet kandidat LP për rafinim të menjëhershëm.",flush=True)
                break


if __name__ == "__main__":
    main()


