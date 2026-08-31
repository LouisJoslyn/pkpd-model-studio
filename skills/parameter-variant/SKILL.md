---
name: parameter-variant
description: Create and compare named parameter-override "variants" of a PK/PD model (e.g. high- vs low-affinity TMDD, fast vs slow clearance, different target expression levels) without touching the model defaults. Use when the user wants a sensitivity analysis, scenario comparison, or asks "what if <parameter> were different".
---

# Parameter variants and sensitivity sweeps

## Concept

A "variant" is just a named dict of parameter overrides, applied on top of
a model's `DEFAULT_PARAMS` (or a caller-supplied base). Never edit
`DEFAULT_PARAMS` in `models/*/model.py` to explore a scenario — those are
the validated baseline values transcribed from the source SimBiology
models. Always override at simulate-time instead.

## Using core.variants

```python
import sys; sys.path.insert(0, "pkpd_model_library")
from core.registry import REGISTRY
from core.variants import Variant, sweep_variants
from core.dosing import Dose

m = REGISTRY.resolve("tmdd")
variants = [
    Variant("high affinity",  {"KD": 0.1, "target_init": 10.0, "target_thalf": 3.0}),
    Variant("low affinity",   {"KD": 10.0, "target_init": 10.0, "target_thalf": 3.0}),
]
doses = [Dose(species="UnboundAbAmt", amount=1000.0, time=0.0)]
results = sweep_variants(m, variants, doses=doses, t_end=28.0)
# results = {"high affinity": SimulationResult, "low affinity": SimulationResult}

from core.plotting import plot_species
plot_species(results, "TargetFracBound", savepath="figures/affinity_comparison.png")
```

## Combining dose sweeps with variants

For "compare dose levels under scenario X", fix the variant's parameters
and then use `core.variants.sweep_doses` (see the add-dose-regimen skill),
or nest a loop: for each variant, call `sweep_doses(model, dose_levels,
params=variant_overridden_params, ...)`.

## One-off single-parameter sensitivity

For a quick single-parameter sweep (e.g. "how sensitive is Cmax to CL?"),
build variants programmatically:
```python
variants = [Variant(f"CL={v}", {"CL": v}) for v in [3, 5, 8, 12, 20]]
```

## Reporting results

When presenting a variant comparison to the user, always state: (1) which
parameters differ between variants and their values/units (pull units from
`model.PARAM_UNITS`), (2) the dose regimen used (identical across variants
unless the comparison is specifically about dosing), and (3) which
species/observable is plotted. This keeps the comparison reproducible and
avoids the reader misreading a dosing difference as a parameter effect or
vice versa.
