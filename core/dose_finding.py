"""
Dose finding: the inverse of simulation. Instead of "given this dose, what
happens", solve "what dose achieves this outcome" -- the question drug
development teams actually ask most often (what dose keeps trough above X,
what dose achieves >=90% target suppression for 14 days, what dose hits a
target AUC), and one the library couldn't answer at all before this: the
`simulate` tool only ever ran forward.

Method
------
For a fixed dosing *shape* (route, schedule: bolus/infusion, number of
administrations, interval) and fixed model parameters, the mapping from a
single scalar -- the dose amount per administration -- to any of the
outcome metrics below is monotonic over any pharmacologically sane range
for every model in this library (more drug in -> more/longer exposure or
effect out; see `_check_monotonic_bracket` for the runtime check this
doesn't just assume). That makes this a 1-D root-finding problem:

    f(amount) = metric(simulate(model, dose=amount, ...)) - target_value

solved with `scipy.optimize.brentq`, a bracketing (bisection-family)
method rather than a gradient method such as Newton's method. That choice
is deliberate: several metrics here (in particular threshold-crossing
*duration*) are monotonic but not smooth -- once a regimen keeps a target
essentially fully suppressed for the whole dosing interval, more dose
barely moves the duration, producing long near-flat plateaus. A
derivative-based solver can stall or take a huge step on a plateau;
bisection only ever needs the bracket's sign to differ and shrinks
geometrically regardless of local flatness, so it degrades gracefully
exactly where this problem is hardest.

Supported target metrics
-------------------------
- "cmax":              peak value of `species` over [0, t_end]; target = {"species", "metric", "value"}
- "value_at_tend":      value of `species` at t_end (e.g. a trough); target = {"species", "metric", "value"}
- "auc":                trapezoidal AUC of `species` over [0, t_end]; target = {"species", "metric", "value"}
- "duration_above":     find the dose that makes `species` spend exactly
                        `value` (a DURATION, native time units) at or above
                        `threshold` (a concentration/fraction cutoff);
                        target = {"species", "metric", "threshold", "value"}
- "duration_below":     same, but `species` at or below `threshold`;
                        target = {"species", "metric", "threshold", "value"}

Note the duration metrics need two numbers, not one -- a threshold
*level* (e.g. TargetFracBound >= 0.9) and a target *duration* for how long
that condition should hold (e.g. 14 days) -- so their `target` dict carries
both `threshold` and `value`, where only `value` is what's being solved
for; the other three metrics only need `value`.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import Any, Dict, List, Optional

import numpy as np
from scipy.optimize import brentq

from .dosing import Dose
from .simulate import simulate, SimulationResult
from .thresholds import total_duration as _threshold_duration


class DoseFindingError(RuntimeError):
    pass


@dataclass
class DoseFindingResult:
    target: Dict[str, Any]
    found_amount: float
    achieved_value: float
    iterations: int
    converged: bool
    bracket_used: tuple
    result: SimulationResult
    warning: Optional[str] = None


def _metric_value(res: SimulationResult, model, species: str, metric: str, threshold: Optional[float] = None) -> float:
    """Compute one summary metric of `species` from a completed simulation.
    `threshold` is only used (and required) by the two duration metrics --
    it's the concentration/fraction cutoff that defines the interval being
    timed, NOT the target duration itself (that's handled by the caller's
    root-finding objective, not in here)."""
    if species not in res.species:
        # fall back to observables (e.g. *Conc species computed at report time)
        obs_df = res.observables_frame(model.observables)
        if species not in obs_df.columns:
            raise DoseFindingError(f"{species!r} is not a species or observable of {model.MODEL_NAME!r}")
        y = obs_df[species].to_numpy()
    else:
        y = res.get(species)

    if metric == "cmax":
        return float(np.max(y))
    if metric == "value_at_tend":
        return float(y[-1])
    if metric == "auc":
        return float(np.trapezoid(y, res.t))
    if metric in ("duration_above", "duration_below"):
        if threshold is None:
            raise DoseFindingError(f"metric={metric!r} requires target['threshold'] (the level, not the duration)")
        comparator = "above" if metric == "duration_above" else "below"
        # core.thresholds.total_duration only needs `.t`, `.species`, and
        # `.get(name)` -- wrap the already-resolved series in a minimal
        # stand-in rather than depending on `species` being a literal ODE
        # state of `res` (it may be an observable pulled from observables_frame above).
        aug = SimpleNamespace(t=res.t, species=[species], get=lambda name: y)
        return _threshold_duration(aug, species, comparator, threshold)
    raise DoseFindingError(f"Unknown metric {metric!r}")


def _run_at_amount(
    model, amount: float, *, dose_species: str, dose_time: float, kind: str, duration: float,
    n: int, interval: float, params: Optional[Dict[str, float]], t_end: float, dt_eval: float,
    init: Optional[Dict[str, float]],
) -> SimulationResult:
    p = dict(model.DEFAULT_PARAMS)
    if params:
        p.update(params)
    resolved_init = model.default_init_for_params(p) if hasattr(model, "default_init_for_params") else init
    doses = [Dose(species=dose_species, amount=amount, time=dose_time, kind=kind,
                  duration=duration, n=n, interval=interval)]
    return simulate(model, params=p, doses=doses, t_end=t_end, dt_eval=dt_eval, init=resolved_init)


def _find_bracket(objective, lo: float, hi: float, max_amount: float, max_expand: int = 60):
    """Expand [lo, hi] geometrically until objective(lo) and objective(hi)
    have opposite signs (or `objective` itself signals non-monotonicity by
    still failing after full-range expansion), or give up at max_amount."""
    f_lo = objective(lo)
    f_hi = objective(hi)
    expand = 0
    while f_lo * f_hi > 0 and hi < max_amount and expand < max_expand:
        hi *= 2.0
        f_hi = objective(hi)
        expand += 1
    if f_lo * f_hi > 0:
        raise DoseFindingError(
            f"Could not bracket a solution: objective has the same sign at amount={lo:g} "
            f"({f_lo:+.6g}) and amount={hi:g} ({f_hi:+.6g}) even after expanding toward "
            f"max_amount={max_amount:g}. Either the target is unreachable in this dosing "
            f"shape/range, or (less likely for these models) the dose-response relationship "
            f"is not monotonic here -- check with a manual dose sweep before trusting this."
        )
    return lo, hi


def _check_monotonic_bracket(objective, lo: float, hi: float, n_probe: int = 5) -> Optional[str]:
    """Cheap runtime sanity check, not a proof: sample a few points across
    the bracket and confirm the objective doesn't reverse direction. This
    catches the case where brentq still finds *a* root inside a bracket
    that is only monotonic near the endpoints but wiggles in between (rare
    for these models, but the method's validity depends on it, so check
    rather than assume). Returns a warning string if the trend looks
    non-monotonic, else None."""
    probes = np.linspace(lo, hi, n_probe)
    vals = [objective(x) for x in probes]
    diffs = np.diff(vals)
    if len(diffs) == 0:
        return None
    increasing = np.all(diffs >= -1e-9)
    decreasing = np.all(diffs <= 1e-9)
    if not (increasing or decreasing):
        return (
            "The target metric did not vary monotonically across a coarse scan of the "
            "search range -- brentq's root is still mathematically valid for the bracket "
            "it converged on, but with a non-monotonic relationship there could be more "
            "than one dose that satisfies the target, or the search could have missed the "
            "one you actually want. Worth confirming with a manual dose sweep."
        )
    return None


def find_dose(
    model,
    target: Dict[str, Any],
    *,
    dose_species: Optional[str] = None,
    route: str = "iv",
    dose_time: float = 0.0,
    kind: str = "bolus",
    duration: float = 0.0,
    n: int = 1,
    interval: float = 0.0,
    params: Optional[Dict[str, float]] = None,
    t_end: float = 28.0,
    dt_eval: float = 0.1,
    init: Optional[Dict[str, float]] = None,
    search_lo: float = 1e-6,
    search_hi: float = 1000.0,
    max_amount: float = 1e8,
    xtol: float = 1e-4,
    max_iter: int = 100,
) -> DoseFindingResult:
    """Solve for the per-administration dose `amount` (same dosing shape --
    route/kind/n/interval -- for every trial) that makes `metric(species)`
    equal `target["value"]`.

    `target` = {"species": str, "metric": one of the 5 in the module
    docstring, "value": float, "threshold": float (only for the two
    duration_* metrics -- see module docstring for why these two need both)}
    """
    species = target["species"]
    metric = target["metric"]
    target_value = float(target["value"])
    threshold = target.get("threshold")
    if metric in ("duration_above", "duration_below") and threshold is None:
        raise DoseFindingError(
            f"metric={metric!r} needs target['threshold'] (the concentration/fraction "
            f"level that defines the interval) in addition to target['value'] (the "
            f"duration you want that interval to last)."
        )
    threshold = float(threshold) if threshold is not None else None

    dose_sp = dose_species or model.DOSE_COMPARTMENTS.get(route)
    if dose_sp is None:
        raise DoseFindingError(f"No dose compartment for route {route!r} on model {model.MODEL_NAME!r}")

    def objective(amount: float) -> float:
        res = _run_at_amount(
            model, amount, dose_species=dose_sp, dose_time=dose_time, kind=kind, duration=duration,
            n=n, interval=interval, params=params, t_end=t_end, dt_eval=dt_eval, init=init,
        )
        return _metric_value(res, model, species, metric, threshold) - target_value

    lo, hi = _find_bracket(objective, search_lo, search_hi, max_amount)
    warning = _check_monotonic_bracket(objective, lo, hi)

    root, r = brentq(objective, lo, hi, xtol=xtol, maxiter=max_iter, full_output=True)
    # SciPy's brentq has a known quirk: when the root sits exactly at a
    # bracket endpoint (f(lo) or f(hi) == 0 -- which happens here whenever
    # `_find_bracket`'s geometric doubling lands exactly on the answer, as
    # it will for round numbers), it takes an early-return fast path that
    # can leave `RootResults.iterations` as uninitialized memory rather
    # than 0. Sanitize rather than surface a garbage number.
    safe_iterations = r.iterations if 0 <= r.iterations <= max_iter else 0
    final_res = _run_at_amount(
        model, root, dose_species=dose_sp, dose_time=dose_time, kind=kind, duration=duration,
        n=n, interval=interval, params=params, t_end=t_end, dt_eval=dt_eval, init=init,
    )
    achieved = _metric_value(final_res, model, species, metric, threshold)

    return DoseFindingResult(
        target=dict(target),
        found_amount=float(root),
        achieved_value=achieved,
        iterations=safe_iterations,
        converged=bool(r.converged),
        bracket_used=(lo, hi),
        result=final_res,
        warning=warning,
    )
