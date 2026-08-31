"""
In-process MCP tool server exposing the PK/PD model library to a Claude
agent, via the Claude Agent SDK's `@tool` / `create_sdk_mcp_server`. These
run as plain Python functions in this process (no subprocess, no network
hop) -- the agent calls them exactly like any other tool.

Three tools are exposed:
  - list_models        : model catalog (aliases, species, params, units, dosing)
  - get_model_defaults  : full default parameter table for one model
  - simulate            : run one or more named "runs" of one model (dose
                          levels, dose regimens, parameter overrides --
                          i.e. dose sweeps, variant/scenario comparisons,
                          repeat dosing, infusions, all in one call) and
                          optionally render a comparison plot.

Design choice: `simulate` is deliberately the single, general-purpose
simulation tool (rather than one tool per scenario type) so the agent
composes it for dose-response sweeps, "compare parameter set A vs B",
single runs, etc., all through one consistent interface -- this keeps the
tool surface small and predictable rather than needing an ever-growing set
of near-duplicate tools.
"""
from __future__ import annotations

import os
import sys
import time
import uuid
from typing import Any

LIBRARY_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, LIBRARY_ROOT)

from claude_agent_sdk import tool, create_sdk_mcp_server  # noqa: E402

from core.registry import REGISTRY  # noqa: E402
from core.dosing import Dose  # noqa: E402
from core.simulate import simulate as run_ode  # noqa: E402
from core.plotting import plot_species, plot_grid  # noqa: E402

FIGURES_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "figures")
os.makedirs(FIGURES_DIR, exist_ok=True)


def _model_catalog_entry(mod) -> dict[str, Any]:
    return {
        "name": mod.MODEL_NAME,
        "display_name": mod.DISPLAY_NAME,
        "aliases": mod.ALIASES,
        "species": mod.SPECIES,
        "species_units": mod.SPECIES_UNITS,
        "default_params": mod.DEFAULT_PARAMS,
        "param_units": mod.PARAM_UNITS,
        "dose_compartments": mod.DOSE_COMPARTMENTS,
    }


@tool(
    "list_models",
    "List every mechanistic PK/PD model available in the library: canonical name, "
    "display name, recognized aliases/# triggers, ODE state variable (species) names "
    "and units, default parameter values and units, and which species each dosing "
    "route (iv/sc/extravascular) delivers into. Call this first whenever you're not "
    "already certain of a model's exact species/parameter names.",
    {},
)
async def list_models_tool(args: dict[str, Any]) -> dict[str, Any]:
    catalog = [_model_catalog_entry(REGISTRY.get(name)) for name in REGISTRY.list_models()]
    return {"content": [{"type": "text", "text": _json(catalog)}]}


@tool(
    "get_model_defaults",
    "Get the full default parameter table (with units) and species list for one model. "
    "Use this before overriding parameters, so you override real parameter names with "
    "correct units rather than guessing.",
    {"model": str},
)
async def get_model_defaults_tool(args: dict[str, Any]) -> dict[str, Any]:
    try:
        mod = REGISTRY.resolve(args["model"])
    except KeyError as e:
        return _error(str(e))
    return {"content": [{"type": "text", "text": _json(_model_catalog_entry(mod))}]}


SIMULATE_SCHEMA = {
    "type": "object",
    "properties": {
        "model": {
            "type": "string",
            "description": "Model name or alias, e.g. '2-compartment model', 'tmdd', 'indirect response', 'minpbpk'.",
        },
        "runs": {
            "type": "array",
            "description": (
                "One or more named simulation runs to execute and compare. Use "
                "multiple runs for a dose sweep (same params, different doses) or a "
                "scenario/variant comparison (same doses, different params) -- or "
                "both at once."
            ),
            "items": {
                "type": "object",
                "properties": {
                    "label": {"type": "string", "description": "Legend label for this run, e.g. '10 mg/kg' or 'cyno (allometric)'."},
                    "doses": {
                        "type": "array",
                        "description": "List of dose events for this run.",
                        "items": {
                            "type": "object",
                            "properties": {
                                "species": {"type": "string", "description": "State variable receiving the dose (e.g. CentralAmt, SCdepot, UnboundAbAmt, AmtCentral). Omit to use the model's default IV compartment."},
                                "amount": {"type": "number", "description": "Amount per administration, in the model's native amount unit (see get_model_defaults species_units) unless amount_units is given."},
                                "amount_units": {"type": "string", "description": "Optional: 'mg/kg', 'mcg/kg', 'mg', 'mcg', or 'nmol' (converted using the model's native unit and MWab where relevant). If omitted, amount is assumed already in native units."},
                                "time": {"type": "number", "default": 0.0, "description": "Time of first administration, in the model's native time unit (days for two_compartment/tmdd/indirect_response, hours for minpbpk)."},
                                "kind": {"type": "string", "enum": ["bolus", "infusion"], "default": "bolus"},
                                "duration": {"type": "number", "default": 0.0, "description": "Infusion duration (only used if kind=infusion), native time units."},
                                "n": {"type": "integer", "default": 1, "description": "Number of repeated administrations (e.g. 4 for Q1Wx4)."},
                                "interval": {"type": "number", "default": 0.0, "description": "Spacing between repeated administrations, native time units."},
                            },
                            "required": ["amount"],
                        },
                    },
                    "params": {
                        "type": "object",
                        "description": "Parameter overrides for this run (param_name: value), merged onto the model's defaults. Use get_model_defaults to see valid names/units first.",
                        "additionalProperties": {"type": "number"},
                    },
                },
                "required": ["label", "doses"],
            },
        },
        "t_end": {"type": "number", "description": "Simulation end time, native time units (days for case studies 1-3, hours for minpbpk)."},
        "dt_eval": {"type": "number", "default": 0.1, "description": "Output time-grid spacing, native time units."},
        "species_to_report": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Which species/observables to summarize and plot (e.g. ['CentralConc'], ['UnboundAbConc','TargetFracBound']). If omitted, a sensible default for the model is used.",
        },
        "ylog": {"type": "boolean", "default": False, "description": "Plot the y-axis on a log scale (recommended for concentration decay curves)."},
        "make_plot": {"type": "boolean", "default": True, "description": "Whether to render and save a comparison figure."},
        "thresholds": {
            "type": "array",
            "description": (
                "Use this to get an EXACT answer to any 'how long does X stay above/below Y' or "
                "'when does X cross Y' question -- computed by interpolating the actual simulated "
                "time series, not estimated. Do not eyeball Cmax/AUC and guess a duration; ask for "
                "the threshold instead and report the interval(s) this returns verbatim."
            ),
            "items": {
                "type": "object",
                "properties": {
                    "species": {"type": "string", "description": "Species/observable to test, e.g. 'TargetFracBound', 'CentralConc'."},
                    "comparator": {"type": "string", "enum": ["above", "below"], "description": "'above' finds intervals where value >= threshold; 'below' where value <= threshold."},
                    "value": {"type": "number", "description": "Threshold value, in the same units as the species."},
                },
                "required": ["species", "comparator", "value"],
            },
        },
    },
    "required": ["model", "runs", "t_end"],
}


@tool(
    "simulate",
    "Run one or more simulations of a PK/PD model (dose sweep and/or parameter-variant "
    "comparison) and get back summary statistics (Cmax, Tmax, terminal value, AUC at "
    "t_end) for each requested species/observable in each run, plus a saved comparison "
    "plot. This is the ONLY way results should be produced -- never hand-calculate or "
    "guess a concentration-time curve yourself.",
    SIMULATE_SCHEMA,
)
async def simulate_tool(args: dict[str, Any]) -> dict[str, Any]:
    try:
        mod = REGISTRY.resolve(args["model"])
    except KeyError as e:
        return _error(str(e))

    t_end = float(args["t_end"])
    dt_eval = float(args.get("dt_eval", 0.1))
    ylog = bool(args.get("ylog", False))
    make_plot = bool(args.get("make_plot", True))
    default_species = _default_species_for(mod)
    species_to_report = args.get("species_to_report") or default_species

    results = {}
    errors = []
    for run_spec in args["runs"]:
        label = run_spec["label"]
        try:
            params = dict(mod.DEFAULT_PARAMS)
            params.update(run_spec.get("params") or {})
            init = mod.default_init_for_params(params) if hasattr(mod, "default_init_for_params") else None

            doses = []
            for d in run_spec["doses"]:
                species = d.get("species") or mod.DOSE_COMPARTMENTS.get("iv")
                amount = _convert_amount(d["amount"], d.get("amount_units"), mod, params)
                doses.append(Dose(
                    species=species, amount=amount, time=float(d.get("time", 0.0)),
                    kind=d.get("kind", "bolus"), duration=float(d.get("duration", 0.0)),
                    n=int(d.get("n", 1)), interval=float(d.get("interval", 0.0)),
                ))

            res = run_ode(mod, params=params, doses=doses, t_end=t_end, dt_eval=dt_eval, init=init)
            results[label] = res
        except Exception as exc:  # surface per-run errors without killing the whole tool call
            errors.append(f"run {label!r}: {type(exc).__name__}: {exc}")

    if not results:
        return _error("All runs failed:\n" + "\n".join(errors))

    # Build observable-augmented results + summary stats
    import numpy as np
    from core.simulate import SimulationResult

    summary = {}
    aug_results = {}
    for label, res in results.items():
        obs_df = res.observables_frame(mod.observables)
        extra_species = list(obs_df.columns)
        y_aug = np.vstack([res.y, obs_df.to_numpy().T])
        aug = SimulationResult(res.t, y_aug, res.species + extra_species, res.params, res.model_name)
        aug_results[label] = aug

        stats = {}
        for sp in species_to_report:
            if sp not in aug.species:
                continue
            vals = aug.get(sp)
            imax = int(np.argmax(vals))
            stats[sp] = {
                "Cmax": float(vals[imax]),
                "Tmax": float(aug.t[imax]),
                "value_at_t_end": float(vals[-1]),
                "AUC_0_to_tend_trapezoid": float(np.trapezoid(vals, aug.t)),
            }
        summary[label] = stats

    threshold_results = {}
    for spec in (args.get("thresholds") or []):
        key = f"{spec['species']} {spec['comparator']} {spec['value']}"
        threshold_results[key] = {
            label: _threshold_intervals(aug, spec["species"], spec["comparator"], spec["value"])
            for label, aug in aug_results.items()
        }

    figure_path = None
    if make_plot and aug_results:
        fname = f"sim_{uuid.uuid4().hex[:10]}.png"
        fpath = os.path.join(FIGURES_DIR, fname)
        if len(species_to_report) == 1:
            plot_species(aug_results, species_to_report[0], ylog=ylog,
                         title=f"{mod.DISPLAY_NAME}: {species_to_report[0]}", savepath=fpath)
        else:
            plot_grid(aug_results, species_to_report, ylogs=[ylog] * len(species_to_report), savepath=fpath)
        figure_path = fname

    payload = {
        "model": mod.MODEL_NAME,
        "t_end": t_end,
        "species_reported": species_to_report,
        "summary": summary,
        "threshold_crossings": threshold_results or None,
        "figure_file": figure_path,
        "errors": errors or None,
    }
    return {"content": [{"type": "text", "text": _json(payload)}]}


def _threshold_intervals(aug, species: str, comparator: str, value: float) -> dict[str, Any]:
    """Find every contiguous time interval where `species` is above/below
    `value`, using linear interpolation between grid points to pinpoint the
    crossing times precisely (not just snapping to the nearest dt_eval grid
    point). Returns intervals plus total duration -- this is what backs any
    "how long does X stay above/below Y" question with an exact number
    instead of an eyeballed guess."""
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
            # interpolate crossing between i-1 and i, if not already true at t[0]
            if i == 0:
                start_t = t[0]
            else:
                start_t = _interp_crossing(t[i - 1], y[i - 1], t[i], y[i], value)
            in_run = True
        elif not cond[i] and in_run:
            end_t = _interp_crossing(t[i - 1], y[i - 1], t[i], y[i], value)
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


def _interp_crossing(t0: float, y0: float, t1: float, y1: float, value: float) -> float:
    if y1 == y0:
        return float(t0)
    frac = (value - y0) / (y1 - y0)
    frac = min(1.0, max(0.0, frac))
    return float(t0 + frac * (t1 - t0))


def _default_species_for(mod) -> list[str]:
    defaults = {
        "two_compartment": ["CentralConc"],
        "two_compartment_tmdd": ["UnboundAbConc", "TargetFracBound"],
        "indirect_response": ["CentralConc", "Response"],
        "minpbpk": ["ConcCentral"],
    }
    return defaults.get(mod.MODEL_NAME, [mod.SPECIES[0]])


def _convert_amount(amount: float, units: str | None, mod, params: dict) -> float:
    if not units:
        return amount
    units = units.lower()
    if units == "nmol":
        mwab = params.get("MWab", 150.0)
        return amount * mwab if mod.MODEL_NAME == "minpbpk" else amount * mwab * 1000.0
    if mod.MODEL_NAME == "minpbpk":
        return {"mcg": amount, "ug": amount, "mg": amount * 1000.0}.get(units, amount)
    return {"mcg/kg": amount, "ug/kg": amount, "mg/kg": amount * 1000.0}.get(units, amount)


def _json(obj) -> str:
    import json

    def default(o):
        if hasattr(o, "item"):
            return o.item()
        return str(o)

    return json.dumps(obj, indent=2, default=default)


def _error(msg: str) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": f"ERROR: {msg}"}], "isError": True}


PKPD_SERVER = create_sdk_mcp_server(
    name="pkpd",
    version="1.0.0",
    tools=[list_models_tool, get_model_defaults_tool, simulate_tool],
)
