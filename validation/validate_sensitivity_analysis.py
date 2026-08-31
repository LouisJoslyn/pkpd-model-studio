"""
Validation for core.sensitivity (LHS + PRCC, Marino et al. 2008
methodology): confirms the implementation recovers known, closed-form
dose-response structure -- not just "produces some numbers".

Uses the same two textbook two_compartment identities as
validate_dose_finding.py, from the other direction:

  1. Cmax after an IV bolus = Dose / V1 exactly (linear system, Vm=0).
     So a PRCC sensitivity of Cmax to {CL, CLd, V1, V2} should find V1
     completely dominant (|PRCC| close to 1, significant) and the other
     three statistically indistinguishable from zero.
  2. AUC(0->inf) = Dose / CL exactly for this linear system. A PRCC
     sensitivity of AUC(0-200d) (long enough to approximate 0->inf) to the
     same four parameters should find CL dominant -- though, unlike Cmax,
     not with the other three pinned at exactly zero: AUC truncated at a
     finite t_end retains a real (much weaker) secondary dependence on the
     distribution parameters, since they affect how much of the terminal
     phase is captured by t_end. The assertion below reflects that: CL
     must dominate by a wide margin, not that the others must vanish.

Also checks the statistical machinery directly (independent of any PK
model): the Benjamini-Hochberg FDR correction against its textbook
worked example, and that Bonferroni is never less conservative than FDR.

Run with: `python validation/validate_sensitivity_analysis.py`
"""
from __future__ import annotations
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
from core.registry import REGISTRY
from core.dosing import Dose
from core.sensitivity import run_sensitivity_analysis, _correct_p_values

PARAM_RANGES = {"CL": (2.0, 10.0), "CLd": (5.0, 20.0), "V1": (20.0, 80.0), "V2": (20.0, 80.0)}


def main() -> bool:
    all_pass = True
    m = REGISTRY.get("two_compartment")
    doses = [Dose(species="CentralAmt", amount=1000.0, time=0.0)]

    print("Case 1: Cmax sensitivity -> V1 must dominate completely")
    res = run_sensitivity_analysis(
        m, PARAM_RANGES, {"species": "CentralConc", "metric": "cmax"},
        doses=doses, n_samples=300, t_end=28.0, dt_eval=0.2, seed=42,
    )
    v1 = res.prcc["V1"]
    ok = abs(v1.prcc) > 0.95 and v1.significant
    print(f"  [{'PASS' if ok else 'FAIL'}] V1 PRCC={v1.prcc:+.4f} significant={v1.significant}")
    all_pass &= ok
    for name in ["CL", "CLd", "V2"]:
        r = res.prcc[name]
        ok = (not r.significant) or abs(r.prcc) < 0.1
        print(f"  [{'PASS' if ok else 'FAIL'}] {name} PRCC={r.prcc:+.4f} significant={r.significant} (expected negligible)")
        all_pass &= ok

    print("\nCase 2: AUC(0-200d) sensitivity -> CL must dominate by a wide margin")
    res2 = run_sensitivity_analysis(
        m, PARAM_RANGES, {"species": "CentralConc", "metric": "auc"},
        doses=doses, n_samples=300, t_end=200.0, dt_eval=0.5, seed=42,
    )
    cl = res2.prcc["CL"]
    others_max = max(abs(res2.prcc[n].prcc) for n in ["CLd", "V1", "V2"])
    ok = abs(cl.prcc) > 0.95 and cl.significant and abs(cl.prcc) > 2 * others_max
    print(f"  [{'PASS' if ok else 'FAIL'}] CL PRCC={cl.prcc:+.4f} (next-largest |PRCC| among others: {others_max:.4f})")
    all_pass &= ok

    print("\nCase 3: replicate stability -- independent LHS replicates should agree on the dominant driver")
    res3 = run_sensitivity_analysis(
        m, PARAM_RANGES, {"species": "CentralConc", "metric": "cmax"},
        doses=doses, n_samples=150, n_replicates=3, t_end=28.0, dt_eval=0.3, seed=7,
    )
    v1_stability = res3.replicate_stability["V1"]
    ok = v1_stability["std"] < 0.05
    print(f"  [{'PASS' if ok else 'FAIL'}] V1 PRCC across 3 replicates: mean={v1_stability['mean']:+.4f} std={v1_stability['std']:.4f}")
    all_pass &= ok

    print("\nCase 4: Benjamini-Hochberg FDR correction matches its textbook worked example")
    p = [0.001, 0.01, 0.02, 0.03, 0.5]
    expected_fdr = [0.005, 0.025, 1 / 30, 0.0375, 0.5]
    fdr = _correct_p_values(p, "fdr")
    ok = all(abs(a - b) < 1e-6 for a, b in zip(fdr, expected_fdr))
    print(f"  [{'PASS' if ok else 'FAIL'}] FDR={[round(x,4) for x in fdr]} expected={[round(x,4) for x in expected_fdr]}")
    all_pass &= ok

    bonf = _correct_p_values(p, "bonferroni")
    ok = all(f <= b + 1e-9 for f, b in zip(fdr, bonf))
    print(f"  [{'PASS' if ok else 'FAIL'}] FDR is never more conservative than Bonferroni")
    all_pass &= ok

    print(f"\nOverall: {'PASS' if all_pass else 'FAIL'}")
    return all_pass


if __name__ == "__main__":
    ok = main()
    sys.exit(0 if ok else 1)
