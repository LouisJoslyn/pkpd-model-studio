"""
Parameter "variants" -- named parameter override sets, for exploring
scenarios (e.g. high- vs low-affinity TMDD, fed-batch dose escalation,
population sensitivity sweeps) without editing model defaults.

A variant is just a dict of {param_name: value} overrides plus a name/
description; `apply_variant` merges it onto a base parameter dict. Variants
can be combined with dose-level overrides via `sweep_doses`, which returns
one SimulationResult per dose level so several dose arms can be compared
on one plot (this is the main entry point for "simulate several dose
levels" requests).
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Dict, List, Optional
import copy

from .dosing import Dose
from .simulate import simulate, SimulationResult


@dataclass
class Variant:
    name: str
    overrides: Dict[str, float] = field(default_factory=dict)
    description: str = ""


def apply_variant(base_params: Dict[str, float], variant: Optional[Variant]) -> Dict[str, float]:
    p = dict(base_params)
    if variant is not None:
        p.update(variant.overrides)
    return p


def sweep_doses(
    model,
    dose_levels: List[float],
    dose_species: Optional[str] = None,
    route: str = "iv",
    params: Optional[Dict[str, float]] = None,
    t_end: float = 28.0,
    dt_eval: float = 0.1,
    dose_time: float = 0.0,
    n: int = 1,
    interval: float = 0.0,
    init: Optional[Dict[str, float]] = None,
    **kwargs,
) -> Dict[float, SimulationResult]:
    """Simulate `model` at each dose level in `dose_levels`, holding all
    other parameters fixed. Returns {dose_level: SimulationResult}."""
    species = dose_species or model.DOSE_COMPARTMENTS[route]
    results = {}
    for level in dose_levels:
        doses = [Dose(species=species, amount=level, time=dose_time, n=n, interval=interval)]
        results[level] = simulate(
            model, params=params, doses=doses, t_end=t_end, dt_eval=dt_eval,
            init=init, **kwargs,
        )
    return results


def sweep_variants(
    model,
    variants: List[Variant],
    doses: Optional[List[Dose]] = None,
    base_params: Optional[Dict[str, float]] = None,
    t_end: float = 28.0,
    dt_eval: float = 0.1,
    init: Optional[Dict[str, float]] = None,
    **kwargs,
) -> Dict[str, SimulationResult]:
    """Simulate `model` once per variant (same dose regimen throughout).
    Returns {variant_name: SimulationResult}."""
    base = dict(model.DEFAULT_PARAMS)
    if base_params:
        base.update(base_params)
    results = {}
    for v in variants:
        p = apply_variant(base, v)
        results[v.name] = simulate(model, params=p, doses=doses, t_end=t_end, dt_eval=dt_eval, init=init, **kwargs)
    return results
