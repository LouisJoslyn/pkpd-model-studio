"""
Case Study 2: Two-Compartment PK + Target-Mediated Drug Disposition (TMDD),
transcribed verbatim from the SimBiology model export
"casestudy2_TMDD_equations.pdf" (gPKPDSim supplementary material,
Dua, Ma & Wang, J Pharmacokinet Pharmacodyn 2017, Case Study 2).

This is the "quasi-full" single-target-compartment TMDD model: linear
2-compartment antibody disposition (central + peripheral) with a single
free target pool that binds antibody in the central compartment
reversibly (kon/koff via KD) to form a complex that is cleared with its
own (possibly accelerated) clearance factor. Target itself turns over with
a first-order half-life toward a homeostatic baseline (target_init).

Species (state vector, in SPECIES order):
    UnboundAbAmt   (mcg/kg)  -- free antibody, central compartment (amount)
    PeriAbAmt      (mcg/kg)  -- free antibody, peripheral compartment (amount)
    SCdepot        (mcg/kg)  -- subcutaneous depot amount
    FreeTarget     (nM)      -- free target concentration, central compartment
    Complex        (nM)      -- antibody-target complex concentration, central

Repeated assignments (derived/observable quantities):
    UnboundAbConc (mcg/mL) = UnboundAbAmt / V1
    PeriConc      (mcg/mL) = PeriAbAmt / V2
    UnboundAb     (nM)     = UnboundAbConc * 1000 / MWab
    TotalAbConc   (mcg/mL) = (UnboundAb + Complex) * MWab / 1000
    FreeTarget    (ng/mL)  = FreeTarget(nM) * MWtarget
    TotalTarget   (ng/mL)  = FreeTarget(ng/mL) + Complex(nM) * MWtarget
    TargetFracBound        = min(1, max(0, 1 - FreeTarget(nM)/target_init))

ODEs (exactly as exported by SimBiology; "TMDD model" compartment == 1):
    d(UnboundAbAmt)/dt = -(CLd*(UnboundAbConc-PeriConc)) - (CL*UnboundAbConc)
                          + (fbio*kabs*SCdepot)
                          - (kon*UnboundAb(nM)*FreeTarget(nM) - kon*KD*Complex) * MWab/1000 * V1
    d(PeriAbAmt)/dt    = CLd*(UnboundAbConc-PeriConc)
    d(SCdepot)/dt      = -(fbio*kabs*SCdepot) - ((1-fbio)*kabs*SCdepot)
    d(FreeTarget)/dt   = -(kon*UnboundAb(nM)*FreeTarget(nM) - kon*KD*Complex)
                          + (ln(2)/target_thalf)*target_init
                          - (ln(2)/target_thalf)*FreeTarget(nM)
    d(Complex)/dt      = (kon*UnboundAb(nM)*FreeTarget(nM) - kon*KD*Complex)
                          - complCLfactor*(CL/V1)*Complex

Default parameter values are the SimBiology model defaults. target_init
defaults to 0 nM (TMDD "off") in the shipped template -- set target_init
and target_thalf to turn on a physiological target pool, as done for the
paper's Case Study 2 simulations (KD = 0.1 nM and 10 nM scenarios at
1000-5000 mcg/kg Q4W dosing).
"""
from __future__ import annotations
import math

MODEL_NAME = "two_compartment_tmdd"
DISPLAY_NAME = "Two-Compartment PK + TMDD Model"
ALIASES = [
    "tmdd model", "tmdd", "target mediated drug disposition", "2-compartment tmdd",
    "two-compartment tmdd", "two compartment plus tmdd", "casestudy2", "case study 2",
]

SPECIES = ["UnboundAbAmt", "PeriAbAmt", "SCdepot", "FreeTarget", "Complex"]
SPECIES_UNITS = {
    "UnboundAbAmt": "mcg/kg",
    "PeriAbAmt": "mcg/kg",
    "SCdepot": "mcg/kg",
    "FreeTarget": "nM",
    "Complex": "nM",
}
DEFAULT_INIT = {
    "UnboundAbAmt": 0.0,
    "PeriAbAmt": 0.0,
    "SCdepot": 0.0,
    "FreeTarget": 0.0,   # SimBiology sets initial FreeTarget = target_init via IC at t=0 (set below in simulate_helpers)
    "Complex": 0.0,
}

DEFAULT_PARAMS = {
    "CL": 5.0,             # mL/day/kg
    "CLd": 10.0,           # mL/day/kg
    "complCLfactor": 1.0,  # fold
    "fbio": 0.7,           # fraction
    "kabs": 0.2,           # 1/day
    "KD": 0.1,             # nM
    "kon": 400.0,          # 1/nM/day
    "MWab": 150.0,         # mcg/nM  (i.e. kDa)
    "MWtarget": 38.0,      # mcg/nM  (i.e. kDa)
    "target_init": 0.0,    # nM  (baseline free target; 0 = TMDD "off")
    "target_thalf": 1.0,   # day
    "V1": 40.0,            # mL/kg
    "V2": 40.0,            # mL/kg
}
PARAM_UNITS = {
    "CL": "mL/day/kg", "CLd": "mL/day/kg", "complCLfactor": "fold", "fbio": "fraction",
    "kabs": "1/day", "KD": "nM", "kon": "1/nM/day", "MWab": "mcg/nmol", "MWtarget": "mcg/nmol",
    "target_init": "nM", "target_thalf": "day", "V1": "mL/kg", "V2": "mL/kg",
}

DOSE_COMPARTMENTS = {"iv": "UnboundAbAmt", "sc": "SCdepot", "extravascular": "SCdepot"}


def default_init_for_params(p):
    """SimBiology initializes FreeTarget at target_init (target starts at
    homeostatic baseline before any dosing). Call this to build an init
    dict consistent with the chosen target_init before simulating."""
    d = dict(DEFAULT_INIT)
    d["FreeTarget"] = p.get("target_init", DEFAULT_PARAMS["target_init"])
    return d


def observables(t, y, p):
    UnboundAbAmt, PeriAbAmt, SCdepot, FreeTarget_nM, Complex_nM = y
    V1, V2, MWab, MWtarget, target_init = p["V1"], p["V2"], p["MWab"], p["MWtarget"], p["target_init"]

    UnboundAbConc = UnboundAbAmt / V1
    PeriConc = PeriAbAmt / V2
    UnboundAb_nM = UnboundAbConc * 1e3 / MWab
    TotalAbConc = (UnboundAb_nM + Complex_nM) * MWab / 1e3
    FreeTarget_ngml = FreeTarget_nM * MWtarget
    TotalTarget_ngml = FreeTarget_ngml + Complex_nM * MWtarget
    TargetFracBound = min(1.0, max(0.0, 1.0 - FreeTarget_nM / target_init)) if target_init != 0 else 0.0

    return {
        "UnboundAbConc": UnboundAbConc,
        "PeriConc": PeriConc,
        "UnboundAb_nM": UnboundAb_nM,
        "TotalAbConc": TotalAbConc,
        "FreeTarget_ngml": FreeTarget_ngml,
        "TotalTarget_ngml": TotalTarget_ngml,
        "TargetFracBound": TargetFracBound,
    }


def rhs(t, y, p):
    UnboundAbAmt, PeriAbAmt, SCdepot, FreeTarget_nM, Complex_nM = y
    CL, CLd, complCLfactor, fbio, kabs, KD, kon, MWab, MWtarget, target_init, target_thalf, V1, V2 = (
        p["CL"], p["CLd"], p["complCLfactor"], p["fbio"], p["kabs"], p["KD"], p["kon"],
        p["MWab"], p["MWtarget"], p["target_init"], p["target_thalf"], p["V1"], p["V2"],
    )

    UnboundAbConc = UnboundAbAmt / V1
    PeriConc = PeriAbAmt / V2
    UnboundAb_nM = UnboundAbConc * 1e3 / MWab

    binding_rate = kon * UnboundAb_nM * FreeTarget_nM - kon * KD * Complex_nM

    dUnboundAbAmt = (
        -(CLd * (UnboundAbConc - PeriConc))
        - (CL * UnboundAbConc)
        + (fbio * kabs * SCdepot)
        - (binding_rate * MWab / 1e3 * V1)
    )
    dPeriAbAmt = CLd * (UnboundAbConc - PeriConc)
    dSCdepot = -(fbio * kabs * SCdepot) - ((1.0 - fbio) * kabs * SCdepot)
    dFreeTarget = (
        -binding_rate
        + (math.log(2.0) / target_thalf) * target_init
        - (math.log(2.0) / target_thalf) * FreeTarget_nM
    )
    dComplex = binding_rate - (complCLfactor * (CL / V1 * Complex_nM))

    return [dUnboundAbAmt, dPeriAbAmt, dSCdepot, dFreeTarget, dComplex]
