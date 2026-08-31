---
name: add-dose-regimen
description: Construct a dosing regimen (single bolus, infusion, repeated/multi-dose, or multiple simultaneous dosing routes) for any model in the PK/PD model library, using core.dosing.Dose. Use when the user describes a dosing schedule in words ("give 10 mg/kg IV every week for a month", "load then maintain", "infuse over 2 hours") that needs translating into simulation input.
---

# Constructing dose regimens

## The Dose primitive

`core.dosing.Dose` (see `pkpd_model_library/core/dosing.py`) describes one
administration pattern:

```python
from core.dosing import Dose

Dose(
    species="CentralAmt",  # which state variable receives the dose
    amount=10000.0,        # amount per administration, in the model's native unit
    time=0.0,               # time of first dose
    kind="bolus",            # "bolus" (instantaneous) or "infusion" (zero-order)
    duration=0.0,             # only for kind="infusion": total infusion time
    n=1,                       # number of repeated administrations
    interval=0.0,                # spacing between repeats (same units as model time)
)
```

A list of `Dose` objects is passed to `core.simulate.simulate(model, doses=[...])`
or built automatically by the CLI's `--doses/--n-doses/--interval/--infusion-duration`
flags (see the run-pkpd-model skill).

## Recipes

**Single IV bolus:**
```python
[Dose(species="CentralAmt", amount=10000.0, time=0.0)]
```

**Single subcutaneous (extravascular) dose** — goes into the SCdepot
compartment, absorbed via kabs/fbio, NOT directly into CentralAmt:
```python
[Dose(species="SCdepot", amount=10000.0, time=0.0)]
```

**IV infusion over 2 hours** (time units are days for case studies 1-3 and
hours for minPBPK — check the model's SPECIES_UNITS/PARAM_UNITS to confirm
the model's native time unit before converting):
```python
[Dose(species="CentralAmt", amount=10000.0, time=0.0, kind="infusion", duration=2.0/24.0)]  # 2h in day-units
```

**Repeated dosing, e.g. Q1W x4 (once weekly for 4 doses):**
```python
[Dose(species="CentralAmt", amount=10000.0, time=0.0, n=4, interval=7.0)]
```
This is exactly equivalent to four separate `Dose` objects at t=0,7,14,21 —
verified in `tests/test_models.py::test_repeat_dosing_event_engine_matches_manual_doses`.

**Loading dose + lower maintenance doses** (different amounts per
administration — use multiple Dose objects explicitly, since a single Dose
can only repeat the same amount):
```python
[
    Dose(species="CentralAmt", amount=20000.0, time=0.0),    # loading dose
    Dose(species="CentralAmt", amount=5000.0, time=7.0, n=5, interval=7.0),  # maintenance
]
```

**Simultaneous IV + SC (e.g. IV loading then switch to SC maintenance, or
a bioavailability comparison):** just include Dose objects for both
species — `simulate()` handles any number of doses across any number of
species; each species' ODE only sees its own dosing.

**Dose-level sweep for comparison plots:** use
`core.variants.sweep_doses(model, dose_levels=[1,3,10], route="iv", ...)`
which returns `{dose_level: SimulationResult}` ready for
`core.plotting.plot_species`/`plot_grid`. This is what the CLI's
`--doses 1,3,10` flag does internally.

## Common mistakes to avoid

- Dosing into the wrong species: check `model.DOSE_COMPARTMENTS` (e.g.
  `{"iv": "CentralAmt", "sc": "SCdepot"}`) rather than assuming the name.
- minPBPK has no SC/depot compartment at all — only `AmtCentral` (IV).
- Amounts for case studies 1-3 are per-kg (mcg/kg); minPBPK amounts are
  absolute (mcg). Mixing these up silently gives wrong-by-orders-of-
  magnitude results without erroring.
- `interval` must be given in the model's native time unit (days for case
  studies 1-3, hours for minPBPK).
