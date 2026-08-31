"""
Global sensitivity analysis via Latin Hypercube Sampling (LHS) + Partial
Rank Correlation Coefficients (PRCC), following the methodology in:

  Marino S, Hogue IB, Ray CJ, Kirschner DE. "A methodology for performing
  global uncertainty and sensitivity analysis in systems biology." J Theor
  Biol. 2008;254(1):178-96. https://doi.org/10.1016/j.jtbi.2008.04.011

  Renardy M, Joslyn LR, Millar JA, Kirschner DE. "To Sobol or not to
  Sobol? The effects of sampling schemes in systems biology applications."
  Math Biosci. 2021;337:108593. https://doi.org/10.1016/j.mbs.2021.108593

Why this method for this library: PRCC is the right default here (rather
than a variance-based method like Sobol indices) because these are
low-to-moderate dimensional ODE PK/PD models where the parameter->output
relationship is generally monotonic over a physiologically sane parameter
range (more clearance -> less exposure, monotonically; higher affinity ->
more target suppression, monotonically) -- exactly the regime PRCC is
built for, and it's far cheaper than Sobol (one LHS design serves every
parameter and every output, vs. Sobol's O(parameters) extra sample sets).
The second paper above is specifically a study of when that assumption
matters -- it finds LHS/PRCC can be unstable/misleading for models with
strong nonmonotonicity or interaction effects (an agent-based TB granuloma
model, in their case), and that replicate LHS runs are a cheap way to
detect that instability rather than trust a single sample. Both lessons
are implemented below: `run_sensitivity_analysis(..., n_replicates=N)`
repeats the whole LHS+PRCC procedure N times with independent samples and
reports how much the PRCC estimates move between replicates, and every
PRCC is reported alongside the *ordinary* (non-partial) Spearman
correlation as a cheap monotonicity sanity check (see `PRCCResult.monotonicity_flag`).

Method summary
--------------
1. Latin Hypercube Sample the parameter space: for k parameters and N
   samples, each parameter's range is divided into N equal-probability
   strata, one value is drawn uniformly within each stratum, and the N
   values for each parameter are independently randomly permuted before
   pairing into N parameter vectors -- this guarantees every 1-D marginal
   is evenly covered while avoiding the spurious correlation that ordered
   pairing across dimensions would introduce.
2. Simulate the model once per parameter vector (holding the dosing
   regimen fixed across all N runs -- sensitivity analysis asks "how do
   the model's own parameters drive the outcome", so dosing is a fixed
   input, not something being sampled) and extract one scalar output
   metric per run (Cmax, AUC, value at a time point, or -- for
   `time_points` -- the same metric evaluated at several times, giving a
   PRCC(t) trajectory).
3. Rank-transform every parameter column and the output column, then for
   each parameter compute the partial correlation between its ranks and
   the output's ranks, controlling for (partialling out via OLS residuals)
   the ranks of every other parameter -- this is what makes it "partial"
   rather than a plain Spearman correlation, isolating each parameter's
   own monotonic association with the output from ones it happens to be
   correlated with only because both were sampled independently but both
   also affect the output (Marino et al. section 2.4).
4. Test each PRCC against zero with a t-test (df = N - 2 - (k-1), the
   standard degrees of freedom for a partial correlation controlling for
   k-1 other variables) and apply a multiple-comparison correction across
   all k parameters (Bonferroni by default, matching Marino et al.'s own
   default; Benjamini-Hochberg FDR is also available and less conservative).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence

import numpy as np
from scipy import stats

from .dosing import Dose
from .simulate import simulate


# ---------------------------------------------------------------------------
# 1. Latin Hypercube Sampling
# ---------------------------------------------------------------------------

def latin_hypercube_sample(
    param_ranges: Dict[str, "tuple[float, float]"],
    n: int,
    seed: Optional[int] = None,
) -> Dict[str, np.ndarray]:
    """Draw an N-point Latin Hypercube sample over the given parameter
    ranges (uniform marginals -- the standard choice absent a specific
    literature distribution per parameter). Returns {param_name: array of
    length n}, each independently permuted so pairing across parameters is
    randomized (Marino et al. section 2.1)."""
    if n < 2:
        raise ValueError("Latin Hypercube sampling needs n >= 2")
    rng = np.random.default_rng(seed)
    samples: Dict[str, np.ndarray] = {}
    for name, (lo, hi) in param_ranges.items():
        if hi <= lo:
            raise ValueError(f"param_ranges[{name!r}] must have hi > lo, got ({lo}, {hi})")
        # Stratify [0,1) into n equal bins, one uniform draw per bin.
        edges = np.arange(n) / n
        within_bin = rng.uniform(0.0, 1.0 / n, size=n)
        unit_samples = edges + within_bin
        rng.shuffle(unit_samples)  # decorrelate this parameter's pairing with the others
        samples[name] = lo + unit_samples * (hi - lo)
    return samples


# ---------------------------------------------------------------------------
# 2. PRCC
# ---------------------------------------------------------------------------

@dataclass
class PRCCResult:
    param: str
    prcc: float
    spearman: float
    t_stat: float
    df: int
    p_value: float
    p_value_corrected: float
    significant: bool
    monotonicity_flag: bool  # True if PRCC and plain Spearman disagree in sign -- worth a look


def _rank(x: np.ndarray) -> np.ndarray:
    return stats.rankdata(x)


def _partial_corr(x: np.ndarray, y: np.ndarray, controls: np.ndarray) -> float:
    """Partial Pearson correlation of x and y, controlling for the columns
    of `controls` (an (N, m) array), via OLS-residual regression -- the
    standard construction of a partial correlation. Called on already
    rank-transformed x/y/controls, this gives the PRCC."""
    design = np.column_stack([np.ones(len(x)), controls])
    beta_x, *_ = np.linalg.lstsq(design, x, rcond=None)
    beta_y, *_ = np.linalg.lstsq(design, y, rcond=None)
    resid_x = x - design @ beta_x
    resid_y = y - design @ beta_y
    if np.std(resid_x) == 0 or np.std(resid_y) == 0:
        return 0.0
    return float(np.corrcoef(resid_x, resid_y)[0, 1])


def compute_prcc(
    samples: Dict[str, np.ndarray],
    output: np.ndarray,
    alpha: float = 0.05,
    correction: str = "bonferroni",
) -> Dict[str, PRCCResult]:
    """PRCC of every parameter in `samples` against `output` (one row per
    LHS draw), each controlling for all the *other* parameters, with a
    t-test for significance and a multiple-comparison correction applied
    across all parameters tested together.

    `correction`: "bonferroni" (default, matches Marino et al.'s own
    choice -- divide alpha by the number of parameters tested) or "fdr"
    (Benjamini-Hochberg, less conservative -- controls the expected
    proportion of false positives among significant results rather than
    the probability of any false positive at all)."""
    names = list(samples.keys())
    k = len(names)
    n = len(output)
    for name, vals in samples.items():
        if len(vals) != n:
            raise ValueError(f"samples[{name!r}] has length {len(vals)}, output has length {n}")

    df = n - 2 - (k - 1)  # standard df for a partial correlation controlling for k-1 variables
    if df < 1:
        raise ValueError(
            f"n={n} samples is too few for k={k} parameters (need n - k - 1 >= 1, i.e. n >= {k + 2}). "
            f"PRCC's t-test has no valid degrees of freedom below that -- use a larger n_samples."
        )

    ranked = {name: _rank(vals) for name, vals in samples.items()}
    ranked_output = _rank(output)

    raw_results: List[PRCCResult] = []
    p_values: List[float] = []
    for name in names:
        others = np.column_stack([ranked[o] for o in names if o != name]) if k > 1 else np.zeros((n, 0))
        r = _partial_corr(ranked[name], ranked_output, others)
        r_clamped = max(-0.999999, min(0.999999, r))
        t_stat = r_clamped * np.sqrt(df / (1 - r_clamped ** 2))
        p_value = float(2 * stats.t.sf(abs(t_stat), df))
        spearman = float(np.corrcoef(ranked[name], ranked_output)[0, 1])
        raw_results.append(PRCCResult(
            param=name, prcc=r, spearman=spearman, t_stat=float(t_stat), df=df,
            p_value=p_value, p_value_corrected=p_value, significant=False,
            # Only flag a real sign disagreement between PRCC and plain
            # Spearman -- both need to be large enough to mean something
            # first, or every negligible/noise-level parameter would flag
            # (two numbers near zero flip sign relative to each other
            # constantly by pure chance, which isn't informative).
            monotonicity_flag=(np.sign(r) != np.sign(spearman) and abs(r) > 0.1 and abs(spearman) > 0.1),
        ))
        p_values.append(p_value)

    corrected = _correct_p_values(p_values, correction)
    out: Dict[str, PRCCResult] = {}
    for res, p_corr in zip(raw_results, corrected):
        res.p_value_corrected = p_corr
        res.significant = p_corr < alpha
        out[res.param] = res
    return out


def _correct_p_values(p_values: List[float], method: str) -> List[float]:
    p = np.array(p_values)
    m = len(p)
    if m == 0:
        return []
    if method == "bonferroni":
        return list(np.minimum(p * m, 1.0))
    if method == "fdr":
        # Benjamini-Hochberg step-up procedure.
        order = np.argsort(p)
        ranked = p[order] * m / (np.arange(m) + 1)
        # enforce monotonicity from the largest p-value down
        ranked_min = np.minimum.accumulate(ranked[::-1])[::-1]
        corrected = np.empty(m)
        corrected[order] = np.minimum(ranked_min, 1.0)
        return list(corrected)
    raise ValueError(f"Unknown correction method {method!r}; use 'bonferroni' or 'fdr'")


def compare_prcc(r1: float, n1: int, k1: int, r2: float, n2: int, k2: int) -> "tuple[float, float]":
    """Test whether two PRCC values differ significantly (e.g. 'is
    parameter A really more sensitive than parameter B', or 'did this
    PRCC shift between two replicate LHS runs / two model conditions'),
    via Fisher z-transformation (Marino et al. section 2.5). Returns
    (z_statistic, two_tailed_p_value). Note this treats the two PRCCs as
    independent estimates, which is only an approximation when both come
    from the SAME LHS run (as when comparing two parameters within one
    analysis) -- it's still the standard approach in the PRCC literature,
    but is exact only when r1/r2 come from independent samples (e.g. two
    separate replicates)."""
    z1 = np.arctanh(max(-0.999999, min(0.999999, r1)))
    z2 = np.arctanh(max(-0.999999, min(0.999999, r2)))
    se = np.sqrt(1.0 / (n1 - k1 - 3) + 1.0 / (n2 - k2 - 3))
    z_stat = (z1 - z2) / se
    p_value = float(2 * stats.norm.sf(abs(z_stat)))
    return float(z_stat), p_value


# ---------------------------------------------------------------------------
# 3. End-to-end sensitivity analysis against this library's models
# ---------------------------------------------------------------------------

@dataclass
class SensitivityResult:
    output_spec: Dict[str, Any]
    n_samples: int
    n_replicates: int
    prcc: Dict[str, PRCCResult]                     # from the pooled/last replicate (see prcc_by_replicate)
    prcc_by_replicate: List[Dict[str, PRCCResult]]
    replicate_stability: Optional[Dict[str, Dict[str, float]]]  # param -> {mean, std} across replicates
    time_points: Optional[List[float]] = None
    prcc_over_time: Optional[Dict[str, List[float]]] = None      # param -> PRCC at each time_point (1st replicate)
    samples: Optional[Dict[str, np.ndarray]] = None               # last replicate's LHS draws (for plotting/audit)
    outputs: Optional[np.ndarray] = None                          # last replicate's output values


def _run_output_metric(model, params: Dict[str, float], doses: List[Dose], t_end: float, dt_eval: float,
                        species: str, metric: str, eval_time: Optional[float] = None) -> float:
    init = model.default_init_for_params(params) if hasattr(model, "default_init_for_params") else None
    res = simulate(model, params=params, doses=doses, t_end=(eval_time or t_end), dt_eval=dt_eval, init=init)
    if species in res.species:
        y = res.get(species)
    else:
        obs_df = res.observables_frame(model.observables)
        if species not in obs_df.columns:
            raise ValueError(f"{species!r} is not a species or observable of {model.MODEL_NAME!r}")
        y = obs_df[species].to_numpy()
    if metric == "cmax":
        return float(np.max(y))
    if metric == "value_at_t":
        return float(y[-1])
    if metric == "auc":
        return float(np.trapezoid(y, res.t))
    raise ValueError(f"Unknown output metric {metric!r} (use 'cmax', 'value_at_t', or 'auc')")


def _one_lhs_prcc_pass(
    model, param_ranges, output_spec, n_samples, doses, t_end, dt_eval, alpha, correction, seed,
) -> "tuple[Dict[str, PRCCResult], Dict[str, np.ndarray], np.ndarray]":
    samples = latin_hypercube_sample(param_ranges, n_samples, seed=seed)
    species = output_spec["species"]
    metric = output_spec["metric"]
    outputs = np.empty(n_samples)
    for i in range(n_samples):
        p = dict(model.DEFAULT_PARAMS)
        p.update({name: samples[name][i] for name in samples})
        outputs[i] = _run_output_metric(model, p, doses, t_end, dt_eval, species, metric)
    prcc = compute_prcc(samples, outputs, alpha=alpha, correction=correction)
    return prcc, samples, outputs


def run_sensitivity_analysis(
    model,
    param_ranges: Dict[str, "tuple[float, float]"],
    output_spec: Dict[str, Any],
    *,
    doses: Optional[List[Dose]] = None,
    n_samples: int = 1000,
    n_replicates: int = 1,
    t_end: float = 28.0,
    dt_eval: float = 0.5,
    alpha: float = 0.05,
    correction: str = "bonferroni",
    time_points: Optional[Sequence[float]] = None,
    seed: Optional[int] = None,
) -> SensitivityResult:
    """Global sensitivity of `output_spec` (a single scalar metric of one
    species/observable) to every parameter in `param_ranges`, over a fixed
    dosing regimen (`doses`, defaulting to a single unit IV/SC bolus in
    the model's default route if omitted).

    `output_spec` = {"species": str, "metric": "cmax" | "value_at_t" | "auc"}

    `n_replicates` > 1 repeats the whole LHS+PRCC procedure with
    independent samples and reports each parameter's PRCC mean/std across
    replicates (`replicate_stability`) -- per Renardy/Joslyn et al., this
    is the cheap way to tell a stable PRCC estimate from one that's an
    artifact of a single sample, without resorting to a much more
    expensive method like Sobol indices.

    `time_points`, if given, additionally computes PRCC at each of those
    times (using the SAME first-replicate LHS draws, just evaluated at
    different simulation lengths) and returns the PRCC(t) trajectory per
    parameter in `prcc_over_time` -- the classic "which parameter matters
    early vs. late" plot from Marino et al.'s own figures.
    """
    if doses is None:
        default_species = model.DOSE_COMPARTMENTS.get("iv") or next(iter(model.DOSE_COMPARTMENTS.values()))
        doses = [Dose(species=default_species, amount=1.0, time=0.0)]

    prcc_by_replicate: List[Dict[str, PRCCResult]] = []
    samples_last = None
    outputs_last = None
    for rep in range(n_replicates):
        rep_seed = None if seed is None else seed + rep
        prcc, samples, outputs = _one_lhs_prcc_pass(
            model, param_ranges, output_spec, n_samples, doses, t_end, dt_eval, alpha, correction, rep_seed,
        )
        prcc_by_replicate.append(prcc)
        samples_last, outputs_last = samples, outputs

    replicate_stability = None
    if n_replicates > 1:
        replicate_stability = {}
        for name in param_ranges:
            vals = [rep[name].prcc for rep in prcc_by_replicate]
            replicate_stability[name] = {"mean": float(np.mean(vals)), "std": float(np.std(vals)), "n_replicates": n_replicates}

    prcc_over_time = None
    time_points_list = None
    if time_points:
        time_points_list = list(time_points)
        prcc_over_time = {name: [] for name in param_ranges}
        species = output_spec["species"]
        metric = output_spec["metric"]
        for t in time_points_list:
            outputs_t = np.empty(n_samples)
            for i in range(n_samples):
                p = dict(model.DEFAULT_PARAMS)
                p.update({name: samples_last[name][i] for name in samples_last})
                outputs_t[i] = _run_output_metric(model, p, doses, t_end, dt_eval, species, metric, eval_time=t)
            prcc_t = compute_prcc(samples_last, outputs_t, alpha=alpha, correction=correction)
            for name in param_ranges:
                prcc_over_time[name].append(prcc_t[name].prcc)

    return SensitivityResult(
        output_spec=dict(output_spec),
        n_samples=n_samples,
        n_replicates=n_replicates,
        prcc=prcc_by_replicate[-1],
        prcc_by_replicate=prcc_by_replicate,
        replicate_stability=replicate_stability,
        time_points=time_points_list,
        prcc_over_time=prcc_over_time,
        samples=samples_last,
        outputs=outputs_last,
    )
