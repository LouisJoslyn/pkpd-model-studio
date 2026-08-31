---
name: sensitivity-analysis
description: Global parameter sensitivity analysis via Latin Hypercube Sampling (LHS) + Partial Rank Correlation Coefficients (PRCC), following Marino et al. 2008, using core.sensitivity.run_sensitivity_analysis. Use when the user asks "which parameter matters most", "how sensitive is X to Y", wants a tornado plot, or wants a statistically ranked sensitivity analysis rather than a few hand-picked parameter-variant comparisons.
---

# Global sensitivity analysis (LHS + PRCC)

## When to use this vs. core.variants

`skills/parameter-variant` compares a handful of *named* scenarios you
pick by hand ("high affinity vs. low affinity"). This skill instead
samples the full parameter space and gives a statistically tested ranking
of every parameter's own effect on an outcome, controlling for the
others -- use it when the question is "which parameter drives this" or
"rank these parameters by sensitivity", not "compare these two specific
scenarios".

## Method (why LHS/PRCC, and its one real assumption)

References:
- Marino S, Hogue IB, Ray CJ, Kirschner DE. "A methodology for performing
  global uncertainty and sensitivity analysis in systems biology." J Theor
  Biol. 2008;254(1):178-96.
- Renardy M, Joslyn LR, Millar JA, Kirschner DE. "To Sobol or not to
  Sobol? The effects of sampling schemes in systems biology applications."
  Math Biosci. 2021;337:108593.

PRCC is the right default for these models because they're low-to-moderate
dimensional ODE systems where parameter->output relationships are
generally monotonic over a sane range (more clearance -> less exposure,
monotonically) -- exactly PRCC's regime, and far cheaper than a
variance-based method like Sobol indices (one LHS design serves every
parameter, vs. Sobol needing extra sample sets per parameter). Its one
real assumption is that monotonicity -- if a relationship isn't monotonic,
PRCC can understate or miss a real effect. This library reports a cheap
diagnostic for that (`monotonicity_flag`, PRCC vs. plain Spearman sign
disagreement) and supports repeating the whole analysis over independent
LHS replicates (`n_replicates`) to check the estimate is stable rather
than an artifact of one sample -- both directly follow the second paper's
practical findings about when LHS/PRCC needs a second look.

## Running it

```python
import sys; sys.path.insert(0, "pkpd_model_library")
from core.registry import REGISTRY
from core.dosing import Dose
from core.sensitivity import run_sensitivity_analysis
from core.plotting import plot_prcc_tornado, plot_prcc_over_time

m = REGISTRY.resolve("2-compartment model")

# 1. Always call get_model_defaults / check DEFAULT_PARAMS first, and pick
#    ranges around the defaults (+/-50-100% is a reasonable default absent
#    literature-specific bounds) -- never sample parameters you haven't
#    looked at the nominal value of.
param_ranges = {"CL": (2.5, 10.0), "CLd": (5.0, 20.0), "V1": (20.0, 80.0), "V2": (20.0, 80.0)}

result = run_sensitivity_analysis(
    m, param_ranges,
    output_spec={"species": "CentralConc", "metric": "cmax"},   # or "auc" / "value_at_t"
    doses=[Dose(species="CentralAmt", amount=1000.0, time=0.0)], # fixed regimen for every sample
    n_samples=1000,       # >= n_params + 2; a few hundred is usually enough to see a clear signal
    n_replicates=1,        # >1 to check stability -- see result.replicate_stability
    t_end=28.0,
    seed=42,               # set for reproducibility
)

for name, r in result.prcc.items():
    print(name, r.prcc, r.significant, r.monotonicity_flag)

plot_prcc_tornado(result.prcc, savepath="figures/sensitivity_tornado.png")
```

For a time-varying view ("which parameter matters early vs. late"), pass
`time_points=[1, 7, 14, 28]` and use `result.prcc_over_time` +
`plot_prcc_over_time` -- this re-evaluates the same LHS draws at each
time, so it costs `n_samples` extra simulations per time point.

## Cost awareness

One ODE simulation runs per LHS sample, so total cost scales as
`n_samples * n_replicates` (plus `n_samples` per `time_points` entry if
used). Defaults (a few hundred samples, one replicate) resolve in a few
seconds for these models; thousands of samples times several replicates
times many time points adds up quickly -- the dashboard's
`sensitivity_analysis` tool enforces caps (n_samples<=2000,
n_replicates<=5, time_points<=10, total simulations<=20000) for exactly
this reason.

## Statistical significance and reporting

Every PRCC comes with a t-test (df = n_samples - n_params - 1) and a
multiple-comparison-corrected p-value (`p_value_corrected`, Bonferroni by
default -- pass `correction="fdr"` for the less conservative
Benjamini-Hochberg alternative). Always report `significant` alongside
the PRCC value itself -- a small, non-significant PRCC means "no
detectable effect in this range", not "weakly sensitive". Never present a
sensitivity ranking as if every parameter's position in it were equally
trustworthy: significant parameters are a real ranking; non-significant
ones are indistinguishable from noise at this sample size and should be
described that way, not sorted confidently against each other.
