"""
Dosing utilities shared by all models in the library.

A "Dose" describes one administration event applied to a named species
(state variable) of a model. Doses are resolved into a flat, time-sorted
event list by `build_event_schedule`, which `core.simulate.simulate` then
walks, integrating the ODE between events and applying bolus jumps (or
turning infusions on/off) at each event time.

Supported dose types
---------------------
- "bolus":      instantaneous addition of `amount` to a species at `time`.
- "infusion":   constant-rate zero-order input of `amount` (total dose)
                delivered linearly over `duration`, starting at `time`.
- repeat dosing: any dose can be repeated `n` times every `interval` time
                units by setting `n` and `interval`.

All amounts are in the model's native amount units (see each model's
config.yaml / SPECIES metadata) -- e.g. mcg/kg for case studies 1-3
(normalized/per-kg dosing) and micrograms for case study 4 (minPBPK, which
is not per-kg).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class Dose:
    species: str                 # name of the state variable receiving the dose
    amount: float                # total amount per administration
    time: float = 0.0            # time of first administration
    kind: str = "bolus"          # "bolus" or "infusion"
    duration: float = 0.0        # infusion duration (only used if kind == "infusion")
    n: int = 1                   # number of repeated administrations
    interval: float = 0.0        # spacing between repeated administrations
    label: Optional[str] = None  # optional human-readable label

    def expand_times(self) -> List[float]:
        """Return the list of administration start times implied by n/interval."""
        if self.n <= 1:
            return [self.time]
        return [self.time + i * self.interval for i in range(self.n)]


@dataclass
class _Event:
    time: float
    kind: str            # "bolus_start", "infusion_start", "infusion_end"
    species: str
    amount: float = 0.0  # for bolus: amount added; for infusion: rate (amount/time)


def build_event_schedule(doses: List[Dose]) -> List[_Event]:
    """Flatten a list of Dose objects into a sorted list of atomic events."""
    events: List[_Event] = []
    for d in doses:
        for t0 in d.expand_times():
            if d.kind == "bolus":
                events.append(_Event(time=t0, kind="bolus_start", species=d.species, amount=d.amount))
            elif d.kind == "infusion":
                if d.duration <= 0:
                    raise ValueError(f"Infusion dose on {d.species!r} needs duration > 0")
                rate = d.amount / d.duration
                events.append(_Event(time=t0, kind="infusion_start", species=d.species, amount=rate))
                events.append(_Event(time=t0 + d.duration, kind="infusion_end", species=d.species, amount=rate))
            else:
                raise ValueError(f"Unknown dose kind: {d.kind!r}")
    events.sort(key=lambda e: (e.time, 0 if e.kind == "infusion_end" else 1))
    return events


def total_dose_amount(doses: List[Dose], species: Optional[str] = None) -> float:
    """Sum of all administered amounts, optionally filtered to one species."""
    total = 0.0
    for d in doses:
        if species is not None and d.species != species:
            continue
        total += d.amount * d.n
    return total
