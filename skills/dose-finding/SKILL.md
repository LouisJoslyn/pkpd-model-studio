---
name: dose-finding
description: Solve for the dose that achieves a target outcome (Cmax, AUC, trough, or a target duration above/below a threshold) using core.dose_finding.find_dose -- the inverse of simulating forward from a given dose. Use when the user asks "what dose do I need to...", "what dose keeps X above/below Y for N days", or any question phrased as a target outcome rather than a given dose.
---

# Dose finding (inverse simulation)

## When to use this

`core.simulate.simulate` (and the dashboard's `simulate` tool) only ever
run forward: give it a dose, get back a curve. Most real dose-selection
questions run the other way -- "what dose keeps trough above 5 ug/mL",
"what dose achieves 90% target suppression for two weeks" -- and that's
what `core.dose_finding.find_dose` answers directly, by root-finding on
the dose-response relationship rather than manually trying doses in a
loop.

## The five target metrics

```python
import sys; sys.path.insert(0, "pkpd_model_library")
from core.registry import REGISTRY
from core.dose_finding import find_dose

m = REGISTRY.resolve("2-compartment model")

# 1. Hit a target Cmax
r = find_dose(m, target={"species": "CentralConc", "metric": "cmax", "value": 100.0},
              route="iv", t_end=28.0)

# 2. Hit a target trough (value at t_end)
r = find_dose(m, target={"species": "CentralConc", "metric": "value_at_tend", "value": 5.0},
              route="iv", t_end=28.0)

# 3. Hit a target AUC
r = find_dose(m, target={"species": "CentralConc", "metric": "auc", "value": 500.0},
              route="iv", t_end=200.0)  # use a long t_end to approximate AUC(0-inf)

# 4/5. Hit a target DURATION above/below a threshold -- needs TWO numbers:
# `threshold` (the level) and `value` (the duration you want). Do not
# conflate them -- this is the single most common mistake with this tool.
tmdd = REGISTRY.resolve("tmdd")
r = find_dose(
    tmdd,
    target={"species": "TargetFracBound", "metric": "duration_above", "threshold": 0.9, "value": 14.0},
    dose_species="SCdepot", params={"KD": 0.1, "target_init": 1.0, "target_thalf": 3.0},
    t_end=28.0,
)
```

`r.found_amount` is the dose (native units -- see `model.SPECIES_UNITS`);
`r.achieved_value` is what that dose actually produces (should match the
target to solver tolerance); `r.converged` and `r.warning` should always
be checked before reporting the answer as certain; `r.result` is the full
`SimulationResult` at the found dose, for plotting.

## Method (why this is a root-find, not a search loop)

For a fixed dosing shape (route, bolus/infusion, n/interval) and fixed
model parameters, every metric above is monotonic in dose over any
pharmacologically sane range for every model in this library. `find_dose`
exploits that with `scipy.optimize.brentq` (bisection-family, not a
gradient method) -- deliberately, because duration-based targets in
particular have long flat plateaus (once a regimen keeps a target ~fully
suppressed for the whole interval, more dose barely moves the duration)
where a derivative-based solver can stall; bisection degrades gracefully
there since it only needs the bracket's sign to differ.

The search bracket expands automatically (`search_hi` doubling toward
`max_amount`) if the initial default is too low -- you don't need to
guess a starting range for typical requests, just override `search_hi` if
you already know the answer is far outside the default `[1e-6, 1000]`.

## Dosing shape stays fixed

`find_dose` solves for one number: the per-administration `amount`. Every
other dosing detail (route via `dose_species`/`route`, `kind`, `duration`
for infusions, `n`/`interval` for repeat dosing) is an input you set, held
fixed across every trial dose the solver tries -- exactly like choosing a
regimen *shape* first and then asking "what amount, at this shape,
produces X". If the question is really about the regimen shape itself
(e.g. "how many doses do I need"), that's a `simulate` dose sweep instead,
not a `find_dose` call.

## Reporting results

State the found dose with its units (from `model.SPECIES_UNITS`), the
achieved value next to the target value (they should match closely -- if
not, `converged` is probably false), and the dosing shape used (route,
schedule) so the answer is reproducible. If `warning` is set (the
dose-response didn't look cleanly monotonic across a coarse scan), say so
rather than presenting the answer as unambiguous.
