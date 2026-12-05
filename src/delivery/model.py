"""Domain objects used to build and export schedules."""
from dataclasses import dataclass
from decimal import Decimal

from .data import MASS_SCALE


@dataclass(frozen=True)
class Opportunity:
    asteroid: int
    station: int
    index: int
    arrival: Decimal | int
    masses: tuple[int, int, int]

    @property
    def key(self):
        return self.asteroid, self.station, self.index

    def export(self):
        return {
            "asteroid_id": self.asteroid,
            "station_id": self.station,
            "opportunity_index": self.index,
            "arrival": float(self.arrival),
            "materials": [mass / MASS_SCALE for mass in self.masses],
        }


@dataclass(frozen=True)
class Window:
    station_id: int
    start: Decimal | int
    end: Decimal | int

    def export(self):
        return {"station_id": self.station_id, "start": float(self.start), "end": float(self.end)}


@dataclass(frozen=True)
class Schedule:
    windows: tuple[Window, ...]
    deliveries: tuple[Opportunity, ...]

    def export(self):
        return {
            "station_windows": [window.export() for window in self.windows],
            "deliveries": [delivery.export() for delivery in self.deliveries],
        }

