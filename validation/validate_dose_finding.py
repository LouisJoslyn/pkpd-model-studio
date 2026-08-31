"""
Validation for core.dose_finding: confirms the root-finder recovers doses
that match closed-form PK identities exactly (to solver tolerance), not
just "runs without crashing".

Two_compartment is linear (Vm=0, MM clearance off) whenever the dose is a
single IV bolus, which gives us two textbook identities to check against:

  1. Cmax after an IV bolus into the central compartment is exactly
     Dose / V1 -- the peak of a bolus dose is at t=0+, before any
     elimination or redistribution has had time to act.
  2. AUC(0->inf) of central concentration is exactly Dose / CL for any
     linear system with elimination only from the central compartment
     (a standard PK mass-balance identity) -- approximated here with a
     long t_end so AUC(0->t_end) is very close to AUC(0->inf).

If `find_dose` is correct, solving for the dose that hits a chosen
Cmax/AUC target should recover `target * V1` / `target * CL` respectively.
A third check confirms the duration-based target (used for "what dose
keeps the target suppressed for N days" questions) is self-consistent:
re-simulating at the found dose and re-measuring the duration must return
exactly the requested duration.

Run with: `python validation/validate_dose_finding.py`
"""
from __future__ import annotations
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.registry import REGISTRY
from core.dose_finding import find_dose, DoseFindingError

TOL_REL = 1e-3


def _check(label, expected, actual, tol=TOL_REL):
    rel_err = abs(actual - expected) / max(abs(expected), 1e-9)
    status = "PASS" if rel_err <= tol else "FAIL"
    print(f"  [{status}] {label}: expected={expected:.6g} actual={actual:.6g} rel_err={rel_err:.3e}")
    return status == "PASS"


def main() -> bool:
    all_pass = True
    m = REGISTRY.get("two_compartment")
    V1 = m.DEFAULT_PARAMS["V1"]
    CL = m.DEFAULT_PARAMS["CL"]

    print("Case 1: Cmax target -> dose should equal target * V1")
    for target_cmax in [50.0, 137.0, 250.0]:
        res = find_dose(m, target={"species": "CentralConc", "metric": "cmax", "value": target_cmax},
                         route="iv", t_end=28.0, dt_eval=0.1)
        all_pass &= _check(f"cmax={target_cmax}", target_cmax * V1, res.found_amount)
        all_pass &= _check(f"cmax={target_cmax} achieved value", target_cmax, res.achieved_value)

    print("\nCase 2: AUC(0-200d) target -> dose should approximate target * CL")
    for target_auc in [300.0, 800.0]:
        res = find_dose(m, target={"species": "CentralConc", "metric": "auc", "value": target_auc},
                         route="iv", t_end=200.0, dt_eval=0.5, search_hi=100000.0)
        # A longer t_end tightens this to the exact identity; 200 days is
        # already >>> the terminal half-life at default params, so allow a
        # slightly looser tolerance than Case 1's exact-at-any-t_end identity.
        all_pass &= _check(f"auc={target_auc}", target_auc * CL, res.found_amount, tol=0.02)

    print("\nCase 3: duration-based target is self-consistent (TMDD target suppression)")
    tmdd = REGISTRY.get("two_compartment_tmdd")
    for target_days in [5.0, 10.0, 18.0]:
        res = find_dose(
            tmdd,
            target={"species": "TargetFracBound", "metric": "duration_above", "threshold": 0.9, "value": target_days},
            dose_species="SCdepot", kind="bolus", n=1, interval=0.0,
            params={"KD": 0.1, "target_init": 1.0, "target_thalf": 3.0},
            t_end=28.0, dt_eval=0.05, search_lo=1.0, search_hi=2000.0,
        )
        all_pass &= _check(f"duration_above 0.9 for {target_days}d", target_days, res.achieved_value, tol=1e-2)
        if res.warning:
            print(f"    (warning: {res.warning})")

    print("\nCase 4: unreachable target raises DoseFindingError cleanly (not a crash)")
    try:
        find_dose(m, target={"species": "CentralConc", "metric": "cmax", "value": 1e12},
                  route="iv", t_end=28.0, search_hi=10.0, max_amount=100.0)
        print("  [FAIL] expected DoseFindingError, none raised")
        all_pass = False
    except DoseFindingError:
        print("  [PASS] DoseFindingError raised as expected")

    print(f"\nOverall: {'PASS' if all_pass else 'FAIL'}")
    return all_pass


if __name__ == "__main__":
    ok = main()
    sys.exit(0 if ok else 1)
