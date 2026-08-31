"""
In-process MCP tool server exposing the PK/PD model library to a Claude
agent, via the Claude Agent SDK's `@tool` / `create_sdk_mcp_server`. These
run as plain Python functions in this process (no subprocess, no network
hop) -- the agent calls them exactly like any other tool.

Five tools are exposed:
  - list_models          : model catalog (aliases, species, params, units, dosing)
  - get_model_defaults    : full default parameter table for one model
  - simulate              : run one or more named "runs" of one model (dose
                            levels, dose regimens, parameter overrides --
                            i.e. dose sweeps, variant/scenario comparisons,
                            repeat dosing, infusions, all in one call) and
                            optionally render a comparison plot.
  - find_dose             : the inverse of simulate -- solve for the dose
                            that achieves a target Cmax/AUC/trough, or a
                            target duration above/below a threshold (e.g.
                            "what dose keeps the target >=90% suppressed
                            for 14 days"), via core.dose_finding.
  - sensitivity_analysis  : global parameter sensitivity of a chosen
                            outcome via Latin Hypercube Sampling + Partial
                            Rank Correlation Coefficients (Marino et al.
                            2008), with a tornado plot and (optionally)
                            replicate-stability / time-varying PRCC.

Design choice: `simulate` is deliberately the single, general-purpose
simulation tool (rather than one tool per scenario type) so the agent
composes it for dose-response sweeps, "compare parameter set A vs B",
single runs, etc., all through one consistent interface -- this keeps the
tool surface small and predictable rather than needing an ever-growing set
of near-duplicate tools. `find_dose` and `sensitivity_analysis` are kept
separate from `simulate` because they are genuinely different questions
(solve-for-input and explain-what-drives-the-output, respectively) with
their own argument shapes, not more scenario types `simulate` could absorb.
"""
from __future__ import annotations

import os
import re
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
from core.plotting import plot_species, plot_grid, plot_prcc_tornado, plot_prcc_over_time  # noqa: E402
from core.thresholds import threshold_intervals as _threshold_intervals  # noqa: E402
from core.thresholds import interp_crossing as _interp_crossing  # noqa: E402
from core.dose_finding import find_dose as _find_dose, DoseFindingError  # noqa: E402
from core.sensitivity import run_sensitivity_analysis  # noqa: E402

FIGURES_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "figures")
os.makedirs(FIGURES_DIR, exist_ok=True)


def _fig_name(prefix: str, *tags: str) -> str:
    """Build a figure filename that reads as content, not noise -- e.g.
    'sensitivity_R1_cmax_806642f0.png' instead of 'prcc_806642f0cc.png' --
    while keeping a short random suffix so concurrent/rapid calls never
    collide. Tags are slugified and empty/None ones are dropped."""
    parts = [prefix]
    for t in tags:
        if not t:
            continue
        slug = re.sub(r"[^a-zA-Z0-9]+", "-", str(t)).strip("-")
        if slug:
            parts.append(slug)
    parts.append(uuid.uuid4().hex[:8])
    return "_".join(parts) + ".png"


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
        species_tag = species_to_report[0] if len(species_to_report) == 1 else f"{len(species_to_report)}species"
        fname = _fig_name("sim", mod.MODEL_NAME, species_tag)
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


FIND_DOSE_SCHEMA = {
    "type": "object",
    "properties": {
        "model": {"type": "string", "description": "Model name or alias, same as `simulate`."},
        "target": {
            "type": "object",
            "description": (
                "What outcome to solve the dose for. metric='cmax'|'value_at_tend'|'auc' need "
                "{species, metric, value}. metric='duration_above'|'duration_below' (e.g. 'keep "
                "the target suppressed for N days') need {species, metric, threshold, value} -- "
                "`threshold` is the concentration/fraction level that defines the interval (e.g. "
                "TargetFracBound >= 0.9), `value` is the DURATION you want that interval to last "
                "(e.g. 14 days). These are two different numbers; do not conflate them."
            ),
            "properties": {
                "species": {"type": "string", "description": "Species or observable to target, e.g. 'CentralConc', 'TargetFracBound'."},
                "metric": {"type": "string", "enum": ["cmax", "value_at_tend", "auc", "duration_above", "duration_below"]},
                "value": {"type": "number", "description": "The target value (or target duration, for the two duration_* metrics)."},
                "threshold": {"type": "number", "description": "Required only for duration_above/duration_below: the level that defines the interval being timed."},
            },
            "required": ["species", "metric", "value"],
        },
        "dose_species": {"type": "string", "description": "State variable to dose (defaults to the model's route-appropriate compartment)."},
        "route": {"type": "string", "enum": ["iv", "sc", "extravascular"], "default": "iv"},
        "kind": {"type": "string", "enum": ["bolus", "infusion"], "default": "bolus"},
        "duration": {"type": "number", "default": 0.0, "description": "Infusion duration per administration (only if kind=infusion), native time units."},
        "n": {"type": "integer", "default": 1, "description": "Number of repeated administrations at this (to-be-found) amount, e.g. 4 for Q1Wx4."},
        "interval": {"type": "number", "default": 0.0, "description": "Spacing between repeated administrations, native time units."},
        "dose_time": {"type": "number", "default": 0.0},
        "params": {"type": "object", "description": "Parameter overrides, merged onto model defaults.", "additionalProperties": {"type": "number"}},
        "t_end": {"type": "number", "description": "Simulation end time, native time units."},
        "dt_eval": {"type": "number", "default": 0.1},
        "search_hi": {"type": "number", "default": 1000.0, "description": "Initial upper bound for the dose search; expanded automatically (geometric doubling) if the true answer is higher, up to max_amount."},
        "max_amount": {"type": "number", "default": 1e8, "description": "Hard ceiling on how large a dose the search will try before giving up and reporting the target is unreachable."},
        "make_plot": {"type": "boolean", "default": True, "description": "Render the resulting concentration/effect curve at the found dose."},
        "species_to_plot": {"type": "array", "items": {"type": "string"}, "description": "Which species to plot (defaults to the target species)."},
        "ylog": {"type": "boolean", "default": False},
    },
    "required": ["model", "target", "t_end"],
}


@tool(
    "find_dose",
    "Solve for the dose that achieves a target outcome -- the inverse of `simulate`. Use for "
    "'what dose do I need to hit Cmax=X', 'what dose keeps trough above X', 'what dose achieves "
    "a target AUC', or 'what dose keeps the target suppressed >=90% for N days'. Roots the "
    "dose-response relationship with a bracketing solver (not a guess-and-check simulate loop), "
    "so the answer is exact to the requested tolerance, not an approximation.",
    FIND_DOSE_SCHEMA,
)
async def find_dose_tool(args: dict[str, Any]) -> dict[str, Any]:
    try:
        mod = REGISTRY.resolve(args["model"])
    except KeyError as e:
        return _error(str(e))

    target = args["target"]
    if target["metric"] in ("duration_above", "duration_below") and "threshold" not in target:
        return _error(
            f"target.metric={target['metric']!r} requires target.threshold (the level that "
            f"defines the interval) in addition to target.value (the duration you want)."
        )

    try:
        result = _find_dose(
            mod,
            target=target,
            dose_species=args.get("dose_species"),
            route=args.get("route", "iv"),
            kind=args.get("kind", "bolus"),
            duration=float(args.get("duration", 0.0)),
            n=int(args.get("n", 1)),
            interval=float(args.get("interval", 0.0)),
            dose_time=float(args.get("dose_time", 0.0)),
            params=args.get("params"),
            t_end=float(args["t_end"]),
            dt_eval=float(args.get("dt_eval", 0.1)),
            search_hi=float(args.get("search_hi", 1000.0)),
            max_amount=float(args.get("max_amount", 1e8)),
        )
    except DoseFindingError as e:
        return _error(str(e))

    dose_species = args.get("dose_species") or mod.DOSE_COMPARTMENTS.get(args.get("route", "iv"))
    amount_units = mod.SPECIES_UNITS.get(dose_species, "native units")

    figure_path = None
    if args.get("make_plot", True):
        species_to_plot = args.get("species_to_plot") or [target["species"]]
        obs_df = result.result.observables_frame(mod.observables)
        import numpy as np
        y_aug = np.vstack([result.result.y, obs_df.to_numpy().T])
        from core.simulate import SimulationResult
        aug = SimulationResult(result.result.t, y_aug, result.result.species + list(obs_df.columns), result.result.params, mod.MODEL_NAME)
        fname = _fig_name("dosefind", mod.MODEL_NAME, target["species"], target["metric"])
        fpath = os.path.join(FIGURES_DIR, fname)
        label = f"found dose = {result.found_amount:.4g} {amount_units}"
        if len(species_to_plot) == 1:
            plot_species({label: aug}, species_to_plot[0], ylog=bool(args.get("ylog", False)),
                         title=f"{mod.DISPLAY_NAME}: dose-finding result", savepath=fpath)
        else:
            plot_grid({label: aug}, species_to_plot, ylogs=[bool(args.get("ylog", False))] * len(species_to_plot), savepath=fpath)
        figure_path = fname

    payload = {
        "model": mod.MODEL_NAME,
        "target": target,
        "found_dose_amount": result.found_amount,
        "amount_units": amount_units,
        "achieved_value": result.achieved_value,
        "converged": result.converged,
        "iterations": result.iterations,
        "search_bracket_used": result.bracket_used,
        "warning": result.warning,
        "figure_file": figure_path,
    }
    return {"content": [{"type": "text", "text": _json(payload)}]}


SENSITIVITY_SCHEMA = {
    "type": "object",
    "properties": {
        "model": {"type": "string", "description": "Model name or alias, same as `simulate`."},
        "param_ranges": {
            "type": "object",
            "description": (
                "Which parameters to vary and over what range, e.g. {\"CL\": [3, 12], \"V1\": "
                "[20, 80]}. Use get_model_defaults first to see valid parameter names/units/defaults "
                "and pick physiologically sane ranges around them (e.g. +/-50-100% of the default is "
                "a reasonable starting point absent literature-specific bounds)."
            ),
            "additionalProperties": {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2},
        },
        "output": {
            "type": "object",
            "description": "The single outcome to compute sensitivity of.",
            "properties": {
                "species": {"type": "string"},
                "metric": {"type": "string", "enum": ["cmax", "value_at_t", "auc"]},
            },
            "required": ["species", "metric"],
        },
        "doses": {
            "type": "array",
            "description": "Dosing regimen held FIXED across every sampled parameter set (same shape as one `simulate` run's doses list). Defaults to a single unit dose in the model's IV route if omitted.",
            "items": {"type": "object"},
        },
        "n_samples": {"type": "integer", "default": 500, "description": "LHS sample size (capped at 2000 -- see tool description for cost)."},
        "n_replicates": {"type": "integer", "default": 1, "description": "Repeat the whole LHS+PRCC procedure this many times with independent samples to check PRCC stability (capped at 5)."},
        "t_end": {"type": "number", "description": "Simulation end time for every sampled run, native time units."},
        "dt_eval": {"type": "number", "default": 0.5},
        "alpha": {"type": "number", "default": 0.05, "description": "Significance threshold after multiple-comparison correction."},
        "correction": {"type": "string", "enum": ["bonferroni", "fdr"], "default": "bonferroni"},
        "time_points": {"type": "array", "items": {"type": "number"}, "description": "Optional: also compute PRCC at each of these times (capped at 10) to see which parameters matter early vs. late."},
        "seed": {"type": "integer", "description": "Optional RNG seed for reproducibility."},
        "make_plot": {"type": "boolean", "default": True},
    },
    "required": ["model", "param_ranges", "output", "t_end"],
}


@tool(
    "sensitivity_analysis",
    "Global parameter sensitivity analysis via Latin Hypercube Sampling + Partial Rank "
    "Correlation Coefficients (Marino et al. 2008 methodology). Use for 'which parameter drives "
    "Cmax/AUC/exposure', 'how sensitive is this model to <parameter>', or any request for a "
    "tornado plot / sensitivity ranking -- this is NOT the same as `simulate` with several runs "
    "(which only compares a few hand-picked scenarios): it samples the full parameter space and "
    "gives a statistically tested ranking of every parameter's own effect, controlling for the "
    "others. Cost note: total ODE simulations run = n_samples * n_replicates, plus n_samples per "
    "time_points entry if given -- keep n_samples/n_replicates/time_points modest (defaults are "
    "sensible) unless the user explicitly asks for a larger run.",
    SENSITIVITY_SCHEMA,
)
async def sensitivity_analysis_tool(args: dict[str, Any]) -> dict[str, Any]:
    try:
        mod = REGISTRY.resolve(args["model"])
    except KeyError as e:
        return _error(str(e))

    param_ranges_raw = args["param_ranges"]
    try:
        param_ranges = {k: (float(v[0]), float(v[1])) for k, v in param_ranges_raw.items()}
    except (KeyError, IndexError, TypeError) as e:
        return _error(f"param_ranges must map each parameter name to a [lo, hi] pair: {e}")

    n_samples = int(args.get("n_samples", 500))
    n_replicates = int(args.get("n_replicates", 1))
    time_points = args.get("time_points")
    if n_samples > 2000:
        return _error(f"n_samples={n_samples} exceeds the cap of 2000 (cost control -- one ODE simulation per sample).")
    if n_replicates > 5:
        return _error(f"n_replicates={n_replicates} exceeds the cap of 5.")
    if time_points and len(time_points) > 10:
        return _error(f"time_points has {len(time_points)} entries, exceeds the cap of 10.")
    total_sims = n_samples * n_replicates + (n_samples * len(time_points) if time_points else 0)
    if total_sims > 20000:
        return _error(
            f"This request would run {total_sims} total simulations (n_samples * n_replicates, "
            f"plus n_samples per time_points entry) -- exceeds the cap of 20000. Reduce n_samples, "
            f"n_replicates, or the number of time_points."
        )
    k = len(param_ranges)
    if n_samples < k + 2:
        return _error(f"n_samples={n_samples} is too small for {k} parameters -- PRCC's t-test needs n_samples >= {k + 2}.")

    doses_raw = args.get("doses")
    doses = None
    if doses_raw:
        doses = []
        for d in doses_raw:
            species = d.get("species") or mod.DOSE_COMPARTMENTS.get("iv")
            amount = _convert_amount(d["amount"], d.get("amount_units"), mod, dict(mod.DEFAULT_PARAMS))
            doses.append(Dose(species=species, amount=amount, time=float(d.get("time", 0.0)),
                               kind=d.get("kind", "bolus"), duration=float(d.get("duration", 0.0)),
                               n=int(d.get("n", 1)), interval=float(d.get("interval", 0.0))))

    try:
        result = run_sensitivity_analysis(
            mod, param_ranges, args["output"],
            doses=doses, n_samples=n_samples, n_replicates=n_replicates,
            t_end=float(args["t_end"]), dt_eval=float(args.get("dt_eval", 0.5)),
            alpha=float(args.get("alpha", 0.05)), correction=args.get("correction", "bonferroni"),
            time_points=time_points, seed=args.get("seed"),
        )
    except ValueError as e:
        return _error(str(e))

    figure_file = None
    figure_file_time = None
    if args.get("make_plot", True):
        fname = _fig_name("sensitivity", mod.MODEL_NAME, args["output"]["species"], args["output"]["metric"])
        fpath = os.path.join(FIGURES_DIR, fname)
        plot_prcc_tornado(result.prcc, title=f"{mod.DISPLAY_NAME}: PRCC of {args['output']['species']} ({args['output']['metric']})", savepath=fpath)
        figure_file = fname
        if result.prcc_over_time:
            fname_t = _fig_name("sensitivity-time", mod.MODEL_NAME, args["output"]["species"], args["output"]["metric"])
            fpath_t = os.path.join(FIGURES_DIR, fname_t)
            plot_prcc_over_time(result.prcc_over_time, result.time_points,
                                title=f"{mod.DISPLAY_NAME}: PRCC({args['output']['species']}) over time", savepath=fpath_t)
            figure_file_time = fname_t

    prcc_table = {
        name: {
            "prcc": round(r.prcc, 4),
            "p_value_corrected": r.p_value_corrected,
            "significant": r.significant,
            "monotonicity_flag": r.monotonicity_flag,
        }
        for name, r in result.prcc.items()
    }

    payload = {
        "model": mod.MODEL_NAME,
        "output": args["output"],
        "n_samples": n_samples,
        "n_replicates": n_replicates,
        "correction": args.get("correction", "bonferroni"),
        "prcc": prcc_table,
        "replicate_stability": result.replicate_stability,
        "prcc_over_time": result.prcc_over_time,
        "time_points": result.time_points,
        "figure_file": figure_file,
        "figure_file_over_time": figure_file_time,
        "note": (
            "PRCC assumes a monotonic parameter-output relationship (Marino et al. 2008). "
            "monotonicity_flag=true on a parameter means its PRCC and its plain (non-partial) "
            "Spearman correlation disagree in sign -- worth a manual dose/parameter sweep before "
            "trusting that parameter's ranking."
        ),
    }
    return {"content": [{"type": "text", "text": _json(payload)}]}


PKPD_SERVER = create_sdk_mcp_server(
    name="pkpd",
    version="1.0.0",
    tools=[list_models_tool, get_model_defaults_tool, simulate_tool, find_dose_tool, sensitivity_analysis_tool],
)
