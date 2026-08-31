"""
Generic simulation engine for the PK/PD model library.

Every model module exposes:
  - SPECIES: List[str]                names of ODE state variables, in order
  - SPECIES_UNITS: Dict[str, str]
  - DEFAULT_PARAMS: Dict[str, float]  default parameter values
  - PARAM_UNITS: Dict[str, str]
  - DEFAULT_INIT: Dict[str, float]    default initial conditions (species -> value)
  - rhs(t, y, p) -> dy/dt             the ODE right-hand side, p is a dict
  - observables(t, y, p) -> Dict[str, float]   derived (repeated-assignment) quantities

`simulate()` takes a model module, a parameter dict (overrides merged onto
DEFAULT_PARAMS), a list of core.dosing.Dose objects, and a time grid, and
integrates the ODE with scipy.integrate.solve_ivp, pausing exactly at every
dosing event to apply bolus jumps or toggle infusion rates. This mirrors how
SimBiology itself handles discrete dose events within a continuous ODE
integration, which is what byte-level parity with the paper's model requires
(dose events are not just initial conditions).
"""
from __future__ import annotations

from typing import Callable, Dict, List, Optional
import numpy as np
from scipy.integrate import solve_ivp

from .dosing import Dose, build_event_schedule


class SimulationResult:
    def __init__(self, t: np.ndarray, y: np.ndarray, species: List[str], params: Dict[str, float], model_name: str):
        self.t = t
        self.y = y  # shape (n_species, n_time)
        self.species = species
        self.params = params
        self.model_name = model_name

    def get(self, name: str) -> np.ndarray:
        return self.y[self.species.index(name)]

    def to_dataframe(self):
        import pandas as pd
        data = {"time": self.t}
        for i, s in enumerate(self.species):
            data[s] = self.y[i]
        return pd.DataFrame(data)

    def observables_frame(self, observables_fn: Callable):
        import pandas as pd
        rows = []
        for i in range(len(self.t)):
            y_i = self.y[:, i]
            obs = observables_fn(self.t[i], y_i, self.params)
            rows.append(obs)
        return pd.DataFrame(rows)


def simulate(
    model,
    params: Optional[Dict[str, float]] = None,
    doses: Optional[List[Dose]] = None,
    t_end: float = 28.0,
    dt_eval: float = 0.1,
    init: Optional[Dict[str, float]] = None,
    method: str = "LSODA",
    rtol: float = 1e-9,
    atol: float = 1e-12,
    max_step: Optional[float] = None,
) -> SimulationResult:
    """Integrate `model` from t=0 to t_end, applying `doses` along the way.

    params: overrides merged onto model.DEFAULT_PARAMS
    init:   overrides merged onto model.DEFAULT_INIT (species name -> value)
    """
    p = dict(model.DEFAULT_PARAMS)
    if params:
        p.update(params)

    y0_map = dict(model.DEFAULT_INIT)
    if init:
        y0_map.update(init)
    species = model.SPECIES
    y0 = np.array([y0_map.get(s, 0.0) for s in species], dtype=float)

    doses = doses or []
    events = build_event_schedule(doses)

    # infusion rate accumulator: species -> current total inflow rate
    infusion_rate = {s: 0.0 for s in species}

    def make_rhs():
        def _rhs(t, y):
            dy = model.rhs(t, y, p)
            dy = np.array(dy, dtype=float)
            for s, rate in infusion_rate.items():
                if rate:
                    dy[species.index(s)] += rate
            return dy
        return _rhs

    # Build the full list of breakpoints (event times) within [0, t_end],
    # deduplicated, plus t_end itself.
    breakpoints = sorted(set([0.0] + [e.time for e in events if 0.0 <= e.time <= t_end] + [t_end]))

    t_all: List[np.ndarray] = []
    y_all: List[np.ndarray] = []
    y_current = y0.copy()
    events_by_time: Dict[float, List] = {}
    for e in events:
        events_by_time.setdefault(e.time, []).append(e)

    for seg_i in range(len(breakpoints) - 1):
        t0, t1 = breakpoints[seg_i], breakpoints[seg_i + 1]

        # Apply any events scheduled exactly at t0 (bolus jumps / infusion toggles)
        for e in events_by_time.get(t0, []):
            idx = species.index(e.species)
            if e.kind == "bolus_start":
                y_current[idx] += e.amount
            elif e.kind == "infusion_start":
                infusion_rate[e.species] += e.amount
            elif e.kind == "infusion_end":
                infusion_rate[e.species] -= e.amount

        if t1 <= t0:
            continue

        n_pts = max(2, int(round((t1 - t0) / dt_eval)) + 1)
        t_eval_seg = np.linspace(t0, t1, n_pts)
        sol = solve_ivp(
            make_rhs(), (t0, t1), y_current, t_eval=t_eval_seg,
            method=method, rtol=rtol, atol=atol, max_step=max_step or np.inf,
        )
        if not sol.success:
            raise RuntimeError(f"Integration failed on segment [{t0}, {t1}]: {sol.message}")

        # If a previous segment was appended, its last recorded point is the
        # PRE-event value at this same t0 (a discontinuity boundary). Drop it
        # now and keep this segment's first point instead, which is the
        # POST-event value -- this matches how SimBiology logs dose jumps
        # (the value immediately after the bolus/infusion toggle is what's
        # reported at the event time), and is what Case Study 1's gold
        # data shows at every weekly redosing time point.
        if t_all and t_all[-1][-1] == t0:
            t_all[-1] = t_all[-1][:-1]
            y_all[-1] = y_all[-1][:, :-1]

        t_all.append(sol.t)
        y_all.append(sol.y)

        y_current = sol.y[:, -1].copy()

    # Apply any events sitting exactly at t_end (rare, but be consistent)
    for e in events_by_time.get(t_end, []):
        idx = species.index(e.species)
        if e.kind == "bolus_start":
            y_current[idx] += e.amount
            y_all[-1][idx, -1] = y_current[idx]

    t_full = np.concatenate(t_all)
    y_full = np.concatenate(y_all, axis=1)
    return SimulationResult(t_full, y_full, species, p, getattr(model, "MODEL_NAME", "model"))
