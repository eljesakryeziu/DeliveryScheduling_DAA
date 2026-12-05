"""Shared accumulation and minimum score calculation."""


def empty_totals(station_ids, zero=0):
    return {station: [zero, zero, zero] for station in station_ids}


def add_materials(totals, station, materials):
    for index, amount in enumerate(materials):
        totals[station][index] += amount


def weakest_material(totals):
    return min(
        (amount, station, material)
        for station, amounts in totals.items()
        for material, amount in enumerate(amounts, start=1)
    )


def minimum_mass(totals):
    return weakest_material(totals)[0]

