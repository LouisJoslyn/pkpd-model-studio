# PK/PD Mechanistic Model Library

![Dashboard demo: picking a model with #, running a live simulation, and getting back a rendered figure](docs/demo.gif)

*Live run against the actual dashboard (not a mockup) -- typing `#tmdd` to pick
a model, describing a dosing regimen in plain English, and getting back a
real simulated figure plus a written interpretation from the agent, backed
by the model library below.*

A small, agent-friendly library of four mechanistic PK/PD models,
transcribed byte-for-byte from the SimBiology models published in:

> **gPKPDSim: a SimBiology®-based GUI application for
> PK/PD modeling in drug development.** *J Pharmacokinet Pharmacodyn*
> (2017) 44:601-611. https://doi.org/10.1007/s10928-017-9562-9

Source equations and default parameters were recovered from the official
open-source code release, https://github.com/simkaryote/gPKPDSim
(MATLAB File Exchange #65399), specifically from the four
`casestudyN_*_equations.pdf` files exported directly from SimBiology,
which report the exact ODEs, repeated assignments, and default parameter
values used in the paper. These are quoted verbatim in each model's
docstring in `models/*/model.py`.

## The four models

| Model | Directory | Paper case study | What it captures |
|---|---|---|---|
| Two-compartment PK | `models/two_compartment` | 1 | Central+peripheral distribution, linear + optional Michaelis-Menten clearance, SC absorption |
| Two-compartment + TMDD | `models/two_compartment_tmdd` | 2 | Case 1's PK plus reversible antibody-target binding and target turnover |
| Indirect response | `models/indirect_response` | 3 | Case 1's PK driving all four classic Dayneka/Jusko (1993) turnover response models |
| Minimal PBPK | `models/minpbpk` | 4 | Central/tight-tissue/leaky-tissue/lymph physiological distribution with tissue-level TMDD (after Cao & Jusko 2014) |

## Validation status

- **two_compartment**: validated to <0.1% max relative error against
  literal SimBiology tool output (see `validation/validate_case_study_1.py`
  and `validation/reports/case_study_1_report.txt`), using the paper's own
  fitted parameters (V1=49.15, V2=34.61 mL/kg, CL=6.89, CLd=45.50 mL/day/kg
  — matches Table 6 of the paper) and a reconstructed Q1Wx4 IV dosing
  regimen at 10 mg/kg.
- **two_compartment_tmdd, indirect_response, minpbpk**: no gold numeric
  output was recoverable from the public supplement for these three
  (their `_final.mat` SimBiology objects are MATLAB-proprietary MCOS
  serializations that cannot be decoded without MATLAB itself). Their
  ODEs are still the verbatim SimBiology transcription (see each module's
  docstring), and they pass a battery of structural self-consistency
  checks in `tests/test_models.py`: mass balance, exact reduction to the
  validated two_compartment model in the kon=0 limiting case (TMDD),
  correct qualitative direction for all four IDR variants, and dose
  -superposition linearity.
- Run `python validation/validate_case_study_1.py && python tests/test_models.py`
  any time to re-verify (see `skills/validate-pkpd-model/SKILL.md`).
- **dose_finding**: validated against analytic PK identities in
  `validation/validate_dose_finding.py` -- a Cmax target recovers
  `target*V1` exactly (IV bolus, Cmax = Dose/V1 at t=0+), an AUC target
  recovers `target*CL` to <2% (AUC(0-inf) = Dose/CL for linear
  central-elimination kinetics), a TMDD duration-above-threshold target is
  self-consistent, and an unreachable target raises a clean error rather
  than returning a wrong answer.
- **sensitivity** (LHS/PRCC): validated in
  `validation/validate_sensitivity_analysis.py` against known structural
  facts -- Cmax after an IV bolus is driven almost entirely by V1 (PRCC
  approx -1.0, all other parameters non-significant), AUC(0-inf) is driven
  almost entirely by CL, PRCC is stable across independent LHS replicates,
  and the Benjamini-Hochberg FDR correction matches its textbook worked
  example exactly.

## Quick start

**Requires Python 3.10+.** (The core model library alone would run on
older Python, but the dashboard's `claude-agent-sdk` dependency needs
3.10+, so this is the floor for the whole project -- check with
`python3 --version` before installing, especially if you have an older
Anaconda/system Python also on your machine.)

```bash
cd pkpd_model_library
pip install -r requirements.txt

python run_model.py list
python run_model.py simulate --model "2-compartment model" --route iv \
    --doses 1,3,10 --dose-units mg/kg --t-end 28 \
    --plot CentralConc --ylog --out figures/demo.png
```

See `skills/run-pkpd-model/SKILL.md` for the full CLI reference,
`skills/add-dose-regimen/SKILL.md` for dosing patterns (bolus, infusion,
repeat dosing, loading+maintenance), and `skills/parameter-variant/SKILL.md`
for scenario/sensitivity comparisons.

## Dose finding and global sensitivity analysis

Beyond forward simulation, the library answers two questions a `simulate`
call can't:

**"What dose do I need?"** -- `core/dose_finding.py` solves the inverse
problem (target outcome -> required dose) via bisection root-finding
(`scipy.optimize.brentq`) rather than a manual search loop, chosen because
duration-based targets have long flat plateaus that stall gradient
methods. Supports Cmax, trough (value at t_end), AUC, and duration
above/below a threshold as targets.

```bash
python run_model.py find-dose --model "2-compartment model" --route iv \
    --species CentralConc --metric cmax --value 100 --t-end 28
```

**"Which parameter matters most?"** -- `core/sensitivity.py` implements
global sensitivity analysis via Latin Hypercube Sampling + Partial Rank
Correlation Coefficients (PRCC), following:

> Marino S, Hogue IB, Ray CJ, Kirschner DE. "A methodology for performing
> global uncertainty and sensitivity analysis in systems biology." *J
> Theor Biol.* 2008;254(1):178-96.
>
> Renardy M, Joslyn LR, Millar JA, Kirschner DE. "To Sobol or not to
> Sobol? The effects of sampling schemes in systems biology applications."
> *Math Biosci.* 2021;337:108593.

PRCC is the appropriate default here because these are ODE PK/PD models
where parameter-output relationships are generally monotonic -- exactly
PRCC's regime, and far cheaper than a variance-based method like Sobol
indices. Every PRCC ships with a significance test (multiple-comparison
corrected), a monotonicity sanity check against plain Spearman
correlation, and an optional replicate-stability check (independent LHS
re-runs), following the second paper's findings on when LHS/PRCC needs a
second look.

```bash
python run_model.py sensitivity --model "2-compartment model" \
    --range CL=2.5,10.0 --range CLd=5.0,20.0 --range V1=20.0,80.0 --range V2=20.0,80.0 \
    --species CentralConc --metric cmax --dose-amount 1000 --route iv \
    --n-samples 1000 --seed 42 --out figures/sensitivity_tornado.png
```

See `skills/dose-finding/SKILL.md` and `skills/sensitivity-analysis/SKILL.md`
for the full reference, including all five dose-finding target metrics and
cost-awareness guidance for larger sensitivity runs.

## Layout

```
pkpd_model_library/
  models/<name>/model.py   # RHS, params, species -- one per model
  core/dosing.py            # Dose primitive + event-schedule builder
  core/simulate.py           # ODE integration engine (handles dose events)
  core/variants.py             # parameter-override & dose-sweep helpers
  core/thresholds.py             # threshold-crossing interval/duration logic (shared)
  core/dose_finding.py             # inverse simulation: target outcome -> required dose
  core/sensitivity.py                # global sensitivity analysis (LHS + PRCC)
  core/plotting.py                     # matplotlib helpers
  core/registry.py                       # name/alias resolution ("#2-compartment model" -> two_compartment)
  validation/                              # gold-data numeric validation
  tests/                               # structural self-consistency tests
  skills/                               # SKILL.md files for agent use
  run_model.py                           # CLI entry point
```

## Design notes for future extension

- Adding a fifth model: create `models/<name>/model.py` following the
  existing four as a template (MODEL_NAME, DISPLAY_NAME, ALIASES, SPECIES,
  SPECIES_UNITS, DEFAULT_INIT, DEFAULT_PARAMS, PARAM_UNITS,
  DOSE_COMPARTMENTS, `rhs(t, y, p)`, `observables(t, y, p)`), then add it
  to `core/registry.py`'s `_MODEL_MODULE_NAMES`.
- The dosing/simulation engine (`core/simulate.py`) is model-agnostic: it
  only needs `SPECIES`, `DEFAULT_PARAMS`, `DEFAULT_INIT`, and `rhs()` from
  a model module, plus a list of `core.dosing.Dose` objects. It integrates
  piecewise between dose events with `scipy.integrate.solve_ivp` (LSODA,
  rtol=1e-9) rather than relying on SciPy's built-in event detection,
  because dose times are known exactly in advance -- this both matches how
  SimBiology itself logs dose-jump values and avoids any event-detection
  numerical slop.
- A future frontend/dashboard should sit entirely on top of `core/` and
  `models/` (e.g. call `core.simulate.simulate` and `core.variants.*`
  directly) rather than shelling out to `run_model.py`; the CLI is a thin
  convenience wrapper, not the "real" API.
