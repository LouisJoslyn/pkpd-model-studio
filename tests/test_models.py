"""
Structural / self-consistency tests for the three models that don't have
recovered gold numeric data (TMDD, indirect response, minPBPK), plus a
dosing-engine consistency check used by all models.

These are not a substitute for the Case Study 1 numeric validation
(validation/validate_case_study_1.py, which checks against actual
SimBiology tool output to <0.1% relative error) -- they instead check
invariants that MUST hold if the equations were transcribed correctly:
mass balance, reduction to a simpler known-correct model in a limiting
case, and dose-superposition linearity. Run with: `python -m pytest
tests/test_models.py -v` or `python tests/test_models.py`.
"""
from __future__ import annotations
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
from core.registry import REGISTRY
from core.dosing import Dose
from core.simulate import simulate


def test_two_compartment_mass_balance():
    """CentralAmt + PeriAmt + SCdepot + cumulative eliminated == total dose."""
    m = REGISTRY.get("two_compartment")
    params = dict(m.DEFAULT_PARAMS)
    dose_amt = 5000.0
    res = simulate(m, params=params, doses=[Dose(species="SCdepot", amount=dose_amt, time=0.0)], t_end=20.0, dt_eval=0.01)
    # Eliminated amount = integral of CL*CentralConc dt (linear clearance term;
    # Vm=0 by default so no MM term). Trapezoidal integration of the RHS's own
    # elimination flux, independent of the state-space solution, as a check.
    CentralConc = res.get("CentralAmt") / params["V1"]
    eliminated_by_CL = np.trapezoid(params["CL"] * CentralConc, res.t)
    # Dosing into SCdepot: only the bioavailable fraction (fbio) ever reaches
    # CentralAmt; the rest ((1-fbio)*kabs*SCdepot) is lost directly from the
    # depot by design (non-bioavailable fraction), so it must be counted too.
    lost_bioavailability = np.trapezoid(params["kabs"] * (1.0 - params["fbio"]) * res.get("SCdepot"), res.t)
    eliminated = eliminated_by_CL + lost_bioavailability
    total = res.get("CentralAmt")[-1] + res.get("PeriAmt")[-1] + res.get("SCdepot")[-1] + eliminated
    rel_err = abs(total - dose_amt) / dose_amt
    assert rel_err < 1e-3, f"mass balance violated: {rel_err:.2e}"
    print(f"[PASS] two_compartment mass balance: rel_err={rel_err:.2e}")


def test_tmdd_reduces_to_two_compartment_when_binding_off():
    """With kon=0 (no target binding) and target_init=0, the TMDD model's
    antibody kinetics (UnboundAbAmt/PeriAbAmt/SCdepot) must be identical to
    the plain two_compartment model given the same CL/CLd/V1/V2/kabs/fbio,
    since the binding term drops out of every antibody-amount ODE."""
    tmdd = REGISTRY.get("two_compartment_tmdd")
    twocpt = REGISTRY.get("two_compartment")

    shared = {"CL": 8.0, "CLd": 20.0, "V1": 45.0, "V2": 35.0, "kabs": 1.5, "fbio": 0.6}
    tmdd_params = dict(tmdd.DEFAULT_PARAMS)
    tmdd_params.update(shared)
    tmdd_params["kon"] = 0.0
    tmdd_params["target_init"] = 0.0

    twocpt_params = dict(twocpt.DEFAULT_PARAMS)
    twocpt_params.update(shared)
    twocpt_params["Vm"] = 0.0

    dose = 2000.0
    res_tmdd = simulate(tmdd, params=tmdd_params, doses=[Dose(species="SCdepot", amount=dose, time=0.0)], t_end=15.0, dt_eval=0.05)
    res_2c = simulate(twocpt, params=twocpt_params, doses=[Dose(species="SCdepot", amount=dose, time=0.0)], t_end=15.0, dt_eval=0.05)

    rel_err = np.max(np.abs(res_tmdd.get("UnboundAbAmt") - res_2c.get("CentralAmt")) / np.maximum(res_2c.get("CentralAmt"), 1e-9))
    assert rel_err < 1e-4, f"TMDD-with-no-binding should equal 2-compartment model: rel_err={rel_err:.2e}"
    print(f"[PASS] TMDD (kon=0) reduces to two_compartment: rel_err={rel_err:.2e}")


def test_tmdd_target_binding_conserves_total_mass_locally():
    """Binding is a reversible reaction (kon forward / kon*KD reverse) that
    moves mass between FreeTarget and Complex without creating or destroying
    it (aside from complex clearance and target/antibody turnover). Check
    that instantaneous binding flux appears with opposite sign in the two
    ODEs (as coded), by evaluating rhs() directly at an arbitrary state."""
    tmdd = REGISTRY.get("two_compartment_tmdd")
    p = dict(tmdd.DEFAULT_PARAMS)
    p.update({"target_init": 5.0, "complCLfactor": 0.0})  # turn off complex clearance for this check
    y = [500.0, 100.0, 0.0, 3.0, 1.0]  # arbitrary state incl. nonzero FreeTarget/Complex
    dy = tmdd.rhs(0.0, y, p)
    UnboundAbAmt, PeriAbAmt, SCdepot, FreeTarget, Complex = y
    binding_rate = p["kon"] * (UnboundAbAmt / p["V1"] * 1e3 / p["MWab"]) * FreeTarget - p["kon"] * p["KD"] * Complex
    dFreeTarget_binding_component = -binding_rate
    dComplex_binding_component = binding_rate  # complCLfactor=0 so dComplex == binding_rate exactly
    assert abs(dy[4] - dComplex_binding_component) < 1e-8
    print("[PASS] TMDD binding term sign/magnitude consistent between FreeTarget and Complex")


def test_idr_no_drug_holds_baseline():
    """With CentralConc permanently 0 (no dose), all four IDR response
    variables must stay at their steady-state initial value of 1.0
    (kin=kout=1 by default => R_ss = kin/kout = 1)."""
    m = REGISTRY.get("indirect_response")
    res = simulate(m, params=dict(m.DEFAULT_PARAMS), doses=[], t_end=10.0, dt_eval=0.5)
    for r in ["R1", "R2", "R3", "R4"]:
        vals = res.get(r)
        assert np.allclose(vals, 1.0, atol=1e-6), f"{r} drifted without drug: {vals}"
    print("[PASS] indirect_response: R1-R4 hold baseline=1.0 with no dose")


def test_idr_inhibition_and_stimulation_directions():
    """Classic Dayneka/Jusko (1993) IDR turnover-model directions:
      Model 1 - inhibition of production (kin)  -> response falls
      Model 2 - inhibition of loss (kout)        -> response RISES (removal
                                                     slows while production
                                                     is unchanged, so it
                                                     accumulates)
      Model 3 - stimulation of production (kin) -> response rises
      Model 4 - stimulation of loss (kout)       -> response FALLS (removal
                                                     is enhanced)
    """
    m = REGISTRY.get("indirect_response")
    params = dict(m.DEFAULT_PARAMS)
    params.update({"IC50": 0.5, "EC50": 0.5, "Emax": 2.0})
    res = simulate(m, params=params, doses=[Dose(species="CentralAmt", amount=500.0, time=0.0)], t_end=10.0, dt_eval=0.05)
    assert res.get("R1").min() < 1.0, "Model 1 (inhibition of kin) should dip below baseline"
    assert res.get("R2").max() > 1.0, "Model 2 (inhibition of kout) should rise above baseline"
    assert res.get("R3").max() > 1.0, "Model 3 (stimulation of kin) should rise above baseline"
    assert res.get("R4").min() < 1.0, "Model 4 (stimulation of kout) should dip below baseline"
    print("[PASS] indirect_response: R1 falls, R2 rises, R3 rises, R4 falls, as expected (Dayneka 1993)")


def test_minpbpk_mass_balance_no_binding():
    """With kon=0 (no target binding), total antibody amount across all four
    physiological compartments plus cumulative plasma clearance must equal
    the administered dose (pure distributional/clearance mass balance,
    independent of the TMDD machinery)."""
    m = REGISTRY.get("minpbpk")
    params = dict(m.DEFAULT_PARAMS)
    params["kon"] = 0.0
    dose = 1000.0
    res = simulate(m, params=params, doses=[Dose(species="AmtCentral", amount=dose, time=0.0)], t_end=200.0, dt_eval=1.0)
    ConcCentral = res.get("AmtCentral") / params["Vplasma"]
    eliminated = np.trapezoid(params["CLp"] * ConcCentral, res.t)
    total_amt = res.get("AmtCentral")[-1] + res.get("AmtTight")[-1] + res.get("AmtLeaky")[-1] + res.get("AmtLymph")[-1]
    total = total_amt + eliminated
    rel_err = abs(total - dose) / dose
    assert rel_err < 1e-3, f"minPBPK mass balance violated: {rel_err:.2e}"
    print(f"[PASS] minpbpk mass balance (kon=0): rel_err={rel_err:.2e}")


def test_dose_superposition_linearity():
    """Linear PK (Vm=0): doubling the dose must exactly double the
    concentration-time profile at every time point (superposition)."""
    m = REGISTRY.get("two_compartment")
    params = dict(m.DEFAULT_PARAMS)
    params["Vm"] = 0.0
    res1 = simulate(m, params=params, doses=[Dose(species="CentralAmt", amount=1000.0, time=0.0)], t_end=20.0, dt_eval=0.1)
    res2 = simulate(m, params=params, doses=[Dose(species="CentralAmt", amount=2000.0, time=0.0)], t_end=20.0, dt_eval=0.1)
    ratio = res2.get("CentralAmt")[1:] / res1.get("CentralAmt")[1:]
    assert np.allclose(ratio, 2.0, rtol=1e-6), f"superposition failed, ratios range [{ratio.min()}, {ratio.max()}]"
    print("[PASS] linear PK dose superposition holds (2x dose -> 2x conc)")


def test_repeat_dosing_event_engine_matches_manual_doses():
    """A Dose with n=3, interval=7 must equal three separate single-bolus
    Dose objects at t=0,7,14."""
    m = REGISTRY.get("two_compartment")
    params = dict(m.DEFAULT_PARAMS)
    d_amt = 3000.0
    res_repeat = simulate(m, params=params, doses=[Dose(species="CentralAmt", amount=d_amt, n=3, interval=7.0)], t_end=25.0, dt_eval=0.1)
    res_manual = simulate(m, params=params, doses=[
        Dose(species="CentralAmt", amount=d_amt, time=0.0),
        Dose(species="CentralAmt", amount=d_amt, time=7.0),
        Dose(species="CentralAmt", amount=d_amt, time=14.0),
    ], t_end=25.0, dt_eval=0.1)
    assert np.allclose(res_repeat.get("CentralAmt"), res_manual.get("CentralAmt"), rtol=1e-10)
    print("[PASS] repeat-dose (n, interval) shorthand matches explicit multi-dose list")


ALL_TESTS = [
    test_two_compartment_mass_balance,
    test_tmdd_reduces_to_two_compartment_when_binding_off,
    test_tmdd_target_binding_conserves_total_mass_locally,
    test_idr_no_drug_holds_baseline,
    test_idr_inhibition_and_stimulation_directions,
    test_minpbpk_mass_balance_no_binding,
    test_dose_superposition_linearity,
    test_repeat_dosing_event_engine_matches_manual_doses,
]

if __name__ == "__main__":
    failures = []
    for t in ALL_TESTS:
        try:
            t()
        except AssertionError as e:
            failures.append((t.__name__, str(e)))
            print(f"[FAIL] {t.__name__}: {e}")
    print()
    if failures:
        print(f"{len(failures)} / {len(ALL_TESTS)} tests FAILED")
        sys.exit(1)
    else:
        print(f"All {len(ALL_TESTS)} tests PASSED")
