#!/usr/bin/env python3
"""
Command-line entry point for the PK/PD model library. This is the primary
interface an agent (or a human) should use to run simulations without
writing Python.

Examples
--------
List available models:
    python run_model.py list

Simulate the 2-compartment model at three IV dose levels, plot central conc:
    python run_model.py simulate --model "2-compartment model" \\
        --route iv --doses 1,3,10 --dose-units mg/kg --t-end 28 \\
        --plot CentralConc --out figures/two_cpt_doses.png

Simulate TMDD with a parameter override (high vs low affinity variant):
    python run_model.py simulate --model tmdd --route iv --doses 1000,5000 \\
        --param target_init=10 --param target_thalf=3 --param KD=0.1 \\
        --t-end 28 --plot UnboundAbConc,TargetFracBound --out figures/tmdd.png

Repeated (multi-dose) regimen, e.g. Q1W x4:
    python run_model.py simulate --model "2-compartment model" --route iv \\
        --doses 10 --dose-units mg/kg --n-doses 4 --interval 7 --t-end 28 \\
        --plot CentralConc --out figures/qw_x4.png

Note on units: doses given in mg/kg are converted to the model's native
mcg/kg amount unit (x1000) for case studies 1-3. minPBPK doses are absolute
micrograms (not per-kg) -- pass --dose-units mcg for that model.
"""
from __future__ import annotations
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core.registry import REGISTRY
from core.dosing import Dose
from core.simulate import simulate
from core.plotting import plot_species, plot_grid


def parse_kv_param(s: str):
    k, v = s.split("=", 1)
    return k.strip(), float(v)


def cmd_list(args):
    print("Available models:\n")
    for name, display in REGISTRY.describe().items():
        mod = REGISTRY.get(name)
        print(f"  {name:24s} {display}")
        print(f"      aliases: {', '.join(mod.ALIASES)}")
        print(f"      species: {', '.join(mod.SPECIES)}")
        print(f"      dose routes: {mod.DOSE_COMPARTMENTS}")
        print()


def cmd_params(args):
    m = REGISTRY.resolve(args.model)
    print(f"Default parameters for {m.DISPLAY_NAME} ({m.MODEL_NAME}):\n")
    for k, v in m.DEFAULT_PARAMS.items():
        unit = m.PARAM_UNITS.get(k, "")
        print(f"  {k:16s} = {v!s:12s} {unit}")


def _unit_scale(dose_units: str, model_name: str) -> float:
    """Convert a --dose-units value into the model's native amount unit."""
    dose_units = dose_units.lower()
    if model_name == "minpbpk":
        # minPBPK amounts are absolute micrograms.
        return {"mcg": 1.0, "ug": 1.0, "mg": 1000.0}.get(dose_units, 1.0)
    # Case studies 1-3 use mcg/kg as the native amount unit.
    return {"mcg/kg": 1.0, "ug/kg": 1.0, "mg/kg": 1000.0}.get(dose_units, 1.0)


def cmd_simulate(args):
    m = REGISTRY.resolve(args.model)

    params = dict(m.DEFAULT_PARAMS)
    if args.param:
        for kv in args.param:
            k, v = parse_kv_param(kv)
            if k not in params:
                print(f"warning: {k!r} is not a known parameter of {m.MODEL_NAME}; setting it anyway", file=sys.stderr)
            params[k] = v

    init = None
    if hasattr(m, "default_init_for_params"):
        init = m.default_init_for_params(params)

    species = args.dose_species or m.DOSE_COMPARTMENTS.get(args.route)
    if species is None:
        raise SystemExit(f"Model {m.MODEL_NAME} has no default dose compartment for route={args.route!r}; pass --dose-species")

    if args.dose_units.lower() == "nmol":
        # Convert nmol -> native mass unit using the model's antibody MW (mcg/nmol).
        mwab = params.get("MWab", 150.0)
        scale = mwab * (1000.0 if m.MODEL_NAME != "minpbpk" else 1.0)
    else:
        scale = _unit_scale(args.dose_units, m.MODEL_NAME)
    dose_levels = [float(x) * scale for x in args.doses.split(",")]

    results = {}
    for level, label in zip(dose_levels, args.doses.split(",")):
        doses = [Dose(species=species, amount=level, time=args.dose_time, n=args.n_doses, interval=args.interval,
                       kind="infusion" if args.infusion_duration else "bolus", duration=args.infusion_duration or 0.0)]
        res = simulate(m, params=params, doses=doses, t_end=args.t_end, dt_eval=args.dt_eval, init=init)
        results[f"{label.strip()} {args.dose_units}"] = res

    if args.csv_out:
        for label, res in results.items():
            df = res.to_dataframe()
            obs = res.observables_frame(m.observables)
            df = df.join(obs)
            safe_label = label.replace("/", "-").replace(" ", "_")
            path = f"{args.csv_out}_{safe_label}.csv"
            df.to_csv(path, index=False)
            print(f"wrote {path}")

    if args.plot:
        species_to_plot = args.plot.split(",")
        # build augmented results with observables merged in as extra "species"
        aug_results = {}
        for label, res in results.items():
            obs_df = res.observables_frame(m.observables)
            import numpy as np
            extra_species = list(obs_df.columns)
            y_aug = np.vstack([res.y, obs_df.to_numpy().T])
            from core.simulate import SimulationResult
            aug = SimulationResult(res.t, y_aug, res.species + extra_species, res.params, res.model_name)
            aug_results[label] = aug

        os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True) if args.out else None
        if len(species_to_plot) == 1:
            plot_species(aug_results, species_to_plot[0], ylog=args.ylog, savepath=args.out)
        else:
            plot_grid(aug_results, species_to_plot, ylogs=[args.ylog] * len(species_to_plot), savepath=args.out)
        print(f"wrote plot: {args.out}")

    if not args.csv_out and not args.plot:
        # default: print a short summary table to stdout
        for label, res in results.items():
            print(f"\n=== {label} ===")
            df = res.to_dataframe()
            print(df.iloc[[0, len(df) // 4, len(df) // 2, 3 * len(df) // 4, -1]].to_string(index=False))


def main():
    parser = argparse.ArgumentParser(description="PK/PD mechanistic model library CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p_list = sub.add_parser("list", help="list available models")
    p_list.set_defaults(func=cmd_list)

    p_params = sub.add_parser("params", help="show default parameters for a model")
    p_params.add_argument("--model", required=True)
    p_params.set_defaults(func=cmd_params)

    p_sim = sub.add_parser("simulate", help="run a simulation")
    p_sim.add_argument("--model", required=True, help="model name or alias, e.g. '2-compartment model', 'tmdd', 'minpbpk'")
    p_sim.add_argument("--route", default="iv", choices=["iv", "sc", "extravascular"])
    p_sim.add_argument("--dose-species", default=None, help="override the species that receives the dose")
    p_sim.add_argument("--doses", required=True, help="comma-separated dose levels, e.g. '1,3,10'")
    p_sim.add_argument("--dose-units", default="mg/kg")
    p_sim.add_argument("--dose-time", type=float, default=0.0)
    p_sim.add_argument("--n-doses", type=int, default=1, help="number of repeated administrations")
    p_sim.add_argument("--interval", type=float, default=0.0, help="spacing between repeated doses")
    p_sim.add_argument("--infusion-duration", type=float, default=0.0, help="if >0, deliver as a zero-order infusion over this duration instead of a bolus")
    p_sim.add_argument("--param", action="append", help="override a model parameter, e.g. --param KD=0.5 (repeatable)")
    p_sim.add_argument("--t-end", type=float, default=28.0)
    p_sim.add_argument("--dt-eval", type=float, default=0.1)
    p_sim.add_argument("--plot", default=None, help="comma-separated species/observables to plot")
    p_sim.add_argument("--ylog", action="store_true")
    p_sim.add_argument("--out", default=None, help="output image path for --plot")
    p_sim.add_argument("--csv-out", default=None, help="prefix for per-dose CSV output files")
    p_sim.set_defaults(func=cmd_simulate)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
