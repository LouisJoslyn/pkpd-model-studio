---
name: run-pkpd-model
description: Simulate one of the four mechanistic PK/PD models in this library (2-compartment PK, 2-compartment+TMDD, indirect response, minimal PBPK) at one or more dose levels, and get back the resulting concentration/effect curves as CSV and/or a plot. Use whenever the user names one of these models (e.g. "#2-compartment model", "run the TMDD model", "simulate minPBPK") and gives (or implies) dose levels.
---

# Run a PK/PD model

## When to use this

The user names a model (by any of the aliases below) and wants a simulation
run, typically with one or more dose levels. Trigger phrases include:
"#2-compartment model", "simulate the TMDD model", "run indirect response
with a 5 mg/kg dose", "compare 1/3/10 mg/kg for the 2-compartment model",
"what does minPBPK look like at 1300 nmol".

## Model library layout

```
pkpd_model_library/
  models/
    two_compartment/model.py        # Case Study 1: 2-cpt PK (+MM clearance)
    two_compartment_tmdd/model.py   # Case Study 2: 2-cpt PK + TMDD
    indirect_response/model.py      # Case Study 3: 2-cpt PK + 4 IDR turnover models
    minpbpk/model.py                # Case Study 4: minimal PBPK + tissue TMDD
  core/
    dosing.py       # Dose class: bolus, infusion, repeat dosing
    simulate.py      # ODE integration engine with dose-event handling
    variants.py       # parameter-override / dose-sweep helpers
    plotting.py        # matplotlib helpers
    registry.py         # name/alias -> model resolution
  validation/         # gold-data numeric validation (see validate-pkpd-model skill)
  tests/              # structural self-consistency tests
  run_model.py        # CLI entry point (use this — don't write ad hoc scripts)
```

Every model module is self-documenting: read its module docstring for the
exact ODEs (transcribed verbatim from the original SimBiology equations
export), the full parameter table with units, and species names.

## How to run a simulation

Always prefer the CLI (`run_model.py`) over writing new Python — it already
handles dosing, units, parameter overrides, and plotting correctly and
consistently across models.

```bash
cd pkpd_model_library

# See what's available
python run_model.py list
python run_model.py params --model tmdd

# Basic dose-response sweep (2-compartment model, IV, 3 dose levels)
python run_model.py simulate --model "2-compartment model" --route iv \
    --doses 1,3,10 --dose-units mg/kg --t-end 28 \
    --plot CentralConc --ylog --out figures/my_run.png

# TMDD with parameter overrides (turn on a physiological target pool)
python run_model.py simulate --model tmdd --route iv --doses 1000,5000 \
    --dose-units mcg/kg --param target_init=10 --param target_thalf=3 \
    --param KD=0.1 --t-end 28 --plot UnboundAbConc,TargetFracBound \
    --out figures/tmdd_run.png

# Indirect response: pick which of the 4 turnover models via SimNo (1-4)
python run_model.py simulate --model "indirect response" --route iv \
    --doses 5 --dose-units mg/kg --param SimNo=2 --param IC50=20 \
    --t-end 10 --plot CentralConc,Response --out figures/idr_run.png

# minPBPK: doses are absolute (not per-kg); nmol is auto-converted via MWab
python run_model.py simulate --model minpbpk --route iv \
    --doses 2.6,26,130,1300 --dose-units nmol --t-end 672 --dt-eval 1 \
    --plot ConcCentral --ylog --out figures/minpbpk_run.png

# Repeated dosing (e.g. once-weekly x4)
python run_model.py simulate --model "2-compartment model" --route iv \
    --doses 10 --dose-units mg/kg --n-doses 4 --interval 7 --t-end 28 \
    --plot CentralConc --out figures/qw_x4.png

# Get raw numbers instead of / in addition to a plot
python run_model.py simulate --model tmdd --doses 1000 --dose-units mcg/kg \
    --t-end 28 --csv-out results/tmdd_1000
```

## Model name resolution

`--model` accepts the canonical name or any alias, case/whitespace/hyphen
-insensitive, and tolerates a leading `#` (so `#2-compartment model` works
directly). See each model's `ALIASES` list in its `model.py`, or run
`python run_model.py list`.

## Units

- Case studies 1-3 (two_compartment, two_compartment_tmdd,
  indirect_response): amounts are mcg/kg (per-kg dosing). `--dose-units`
  accepts `mg/kg` (auto x1000) or `mcg/kg`.
- Case study 4 (minpbpk): amounts are absolute micrograms (NOT per-kg).
  `--dose-units` accepts `mcg`, `mg` (x1000), or `nmol` (converted via the
  model's MWab parameter).

## If the user wants something the CLI doesn't expose

Import the model/core modules directly in a short Python script rather than
modifying the library files:

```python
import sys; sys.path.insert(0, "pkpd_model_library")
from core.registry import REGISTRY
from core.dosing import Dose
from core.simulate import simulate

m = REGISTRY.resolve("2-compartment model")
res = simulate(m, params={"CL": 8.0}, doses=[Dose(species="CentralAmt", amount=5000.0)], t_end=28.0)
res.to_dataframe().to_csv("out.csv", index=False)
```

Do not hand-edit `models/*/model.py` to "fix" behavior you don't
understand — those ODEs are byte-level transcriptions of the published
SimBiology models (see each file's docstring for the source). If a result
looks wrong, first suspect a parameter/unit/dosing mistake in how you
called it, and check `validation/` and `tests/` for known-good reference
behavior before concluding the model itself is wrong.
