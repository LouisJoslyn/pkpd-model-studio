"""
Shared threshold-crossing utilities: given a simulated time series, find
every contiguous interval where it's above/below a value, using linear
interpolation between grid points to pinpoint crossing times precisely
(not snapped to the nearest dt_eval grid point).

This was originally written inline in dashboard/backend/tools.py for the
`simulate` tool's `thresholds` argument (answering "how long does X stay
above/below Y" exactly, instead of an eyeballed guess from a summary
table). It's factored out here because `core.dose_finding` needs the exact
same crossing-duration computation to solve the inverse problem ("what
dose achieves >=14 days above threshold Y") -- one implementation, used
both to *measure* a duration and to *target* one.
"""
from __future__ import annotations

from typing import Any, Dict


def interp_crossing(t0: float, y0: float, t1: float, y1: float, value: float) -> float:
    if y1 == y0:
        return float(t0)
    frac = (value - y0) / (y1 - y0)
    frac = min(1.0, max(0.0, frac))
    return float(t0 + frac * (t1 - t0))


def threshold_intervals(aug, species: str, comparator: str, value: float) -> Dict[str, Any]:
    """Find every contiguous time interval where `species` is above/below
    `value` in a SimulationResult-like object `aug` (must have `.species`,
    `.t`, `.get(name)`). Returns intervals plus total duration."""
    import numpy as np

    if species not in aug.species:
        return {"error": f"{species!r} was not in species_to_report / is not a valid species for this model"}

    t = aug.t
    y = aug.get(species)
    cond = (y >= value) if comparator == "above" else (y <= value)

    intervals = []
    in_run = False
    start_t = None
    for i in range(len(t)):
        if cond[i] and not in_run:
            if i == 0:
                start_t = t[0]
            else:
                start_t = interp_crossing(t[i - 1], y[i - 1], t[i], y[i], value)
            in_run = True
        elif not cond[i] and in_run:
            end_t = interp_crossing(t[i - 1], y[i - 1], t[i], y[i], value)
            intervals.append((start_t, end_t))
            in_run = False
    if in_run:
        intervals.append((start_t, float(t[-1])))

    total_duration = sum(b - a for a, b in intervals)
    return {
        "intervals": [{"start": round(a, 4), "end": round(b, 4)} for a, b in intervals],
        "total_duration": round(total_duration, 4),
        "never_true": len(intervals) == 0,
        "always_true": len(intervals) == 1 and intervals[0] == (float(t[0]), float(t[-1])),
    }


def total_duration(aug, species: str, comparator: str, value: float) -> float:
    """Convenience wrapper: just the total duration (float, native time
    units), for callers (like dose_finding) that don't need the interval
    breakdown."""
    result = threshold_intervals(aug, species, comparator, value)
    if "error" in result:
        raise ValueError(result["error"])
    return result["total_duration"]
