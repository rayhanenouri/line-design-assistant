"""Assembly-line model: stations, demand, takt time, balance and a throughput simulation.

Deliberately small and deterministic so every number the assistant reports can be checked by hand.
"""

from __future__ import annotations

import copy
import random
from dataclasses import asdict, dataclass, field


@dataclass
class Station:
    name: str
    operation: str
    cycle_time_s: float  # time one operator needs per unit
    operators: int = 1

    @property
    def effective_cycle_s(self) -> float:
        """Parallel operators share the work at this station."""
        return self.cycle_time_s / self.operators


@dataclass
class Line:
    name: str
    stations: list[Station] = field(default_factory=list)
    demand_per_day: int = 400
    shift_hours: float = 16.0  # productive hours per day

    # ---- lookups ---------------------------------------------------------
    def find(self, name: str) -> Station | None:
        key = name.strip().lower()
        for s in self.stations:
            if s.name.lower() == key:
                return s
        return None

    # ---- indicators ------------------------------------------------------
    @property
    def takt_s(self) -> float:
        return self.shift_hours * 3600 / self.demand_per_day

    def bottleneck(self) -> Station | None:
        if not self.stations:
            return None
        return max(self.stations, key=lambda s: s.effective_cycle_s)

    def capacity_per_day(self) -> float:
        b = self.bottleneck()
        return 0.0 if b is None else self.shift_hours * 3600 / b.effective_cycle_s

    def balance_efficiency(self) -> float:
        """Sum of work content over (stations x slowest station): 100% = perfectly balanced."""
        b = self.bottleneck()
        if b is None:
            return 0.0
        work = sum(s.effective_cycle_s for s in self.stations)
        return work / (len(self.stations) * b.effective_cycle_s)

    def kpis(self) -> dict:
        b = self.bottleneck()
        cap = self.capacity_per_day()
        return {
            "takt_s": round(self.takt_s, 1),
            "bottleneck": b.name if b else None,
            "bottleneck_cycle_s": round(b.effective_cycle_s, 1) if b else None,
            "capacity_per_day": round(cap),
            "demand_per_day": self.demand_per_day,
            "meets_demand": cap >= self.demand_per_day,
            "balance_efficiency_pct": round(100 * self.balance_efficiency(), 1),
            "total_operators": sum(s.operators for s in self.stations),
            "stations_over_takt": [s.name for s in self.stations if s.effective_cycle_s > self.takt_s],
        }

    def simulate(self, days: int = 20, variability: float = 0.10, seed: int = 7) -> dict:
        """Monte Carlo on daily output: each station's cycle time varies by +/- variability."""
        rng = random.Random(seed)
        outputs = []
        for _ in range(days):
            slowest = max(
                s.effective_cycle_s * (1 + rng.uniform(-variability, variability))
                for s in self.stations
            )
            outputs.append(self.shift_hours * 3600 / slowest)
        outputs.sort()
        hit = sum(o >= self.demand_per_day for o in outputs)
        return {
            "days": days,
            "variability_pct": round(variability * 100),
            "mean_output": round(sum(outputs) / days),
            "worst_day": round(outputs[0]),
            "best_day": round(outputs[-1]),
            "days_meeting_demand": hit,
        }

    def to_dict(self) -> dict:
        d = asdict(self)
        for s, raw in zip(self.stations, d["stations"], strict=True):
            raw["effective_cycle_s"] = round(s.effective_cycle_s, 1)
            raw["load_pct"] = round(100 * s.effective_cycle_s / self.takt_s, 1)
        d["kpis"] = self.kpis()
        return d

    def clone(self) -> Line:
        return copy.deepcopy(self)

    @classmethod
    def from_dict(cls, d: dict) -> Line:
        """Inverse of to_dict (derived fields such as kpis are ignored)."""
        return cls(
            name=d["name"],
            demand_per_day=int(d["demand_per_day"]),
            shift_hours=float(d["shift_hours"]),
            stations=[
                Station(s["name"], s["operation"], float(s["cycle_time_s"]), int(s["operators"]))
                for s in d["stations"]
            ],
        )


def sample_line() -> Line:
    """Fictional cabin-module assembly line used by the demo, the tests and the evaluation."""
    return Line(
        name="Ligne d'assemblage modules cabine",
        demand_per_day=400,
        shift_hours=16.0,
        stations=[
            Station("Réception", "Contrôle des pièces", 120, 1),
            Station("Perçage", "Perçage des fixations", 150, 1),
            Station("Câblage", "Pose du faisceau électrique", 260, 1),
            Station("Rivetage", "Assemblage structure", 135, 1),
            Station("Contrôle", "Test électrique final", 110, 1),
        ],
    )
