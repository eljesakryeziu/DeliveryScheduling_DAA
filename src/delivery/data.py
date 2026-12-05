"""Read the project dataset and preserve its decimal values."""
import json
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CANDIDATES_PATH = ROOT / "data" / "spoc" / "scheduling" / "candidates.txt"
TIME_SCALE = 1000
MASS_SCALE = 1_000_000


def load_json(path: Path, *, parse_float=Decimal):
    return json.loads(path.read_text(encoding="utf-8-sig"), parse_float=parse_float)


def load_candidates(path=CANDIDATES_PATH, *, parse_float=Decimal):
    return load_json(path, parse_float=parse_float)


def iter_opportunities(data):
    for asteroid, stations in data.items():
        for station, rows in stations.items():
            for index, (arrival, *materials) in enumerate(rows):
                yield asteroid, station, index, arrival, tuple(materials)


def scaled(value, scale):
    units = value * scale
    if isinstance(units, Decimal) and not units.is_finite():
        raise ValueError(f"Vlera {value} nuk është e fundme.")
    if units != int(units):
        raise ValueError(f"Vlera {value} nuk përshtatet me shkallën {scale}.")
    return int(units)

