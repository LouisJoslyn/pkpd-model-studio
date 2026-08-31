"""
Case Study 1: Two-Compartment PK model (with optional Michaelis-Menten
nonlinear clearance), transcribed verbatim from the SimBiology model export
"casestudy1_TwoCompPK_equations.pdf" (gPKPDSim supplementary material,
Dua, Ma & Wang, J Pharmacokinet Pharmacodyn 2017, Case Study 1).

Compartment "PK" has unit volume (PK = 1.0, dimensionless scale factor) so
it drops out of every term below but is kept explicit for fidelity to the
original equations.

Species (state vector, in SPECIES order):
    CentralAmt   (mcg/kg)  -- drug amount in central compartment
    PeriAmt      (mcg/kg)  -- drug amount in peripheral compartment
    SCdepot      (mcg/kg)  -- subcutaneous depot amount
    AUC          (mcg/mL * day) -- running AUC of central concentration
    Cmax         (mcg/mL)  -- running max central concentration (max-hold)

Repeated assignments (derived/observable quantities):
    CentralConc = CentralAmt / V1
    PeriConc    = PeriAmt / V2
    log10Conc   = log10(CentralConc + 1e-6)

ODEs (exactly as exported by SimBiology; PK == 1 so 1/PK terms are no-ops):
    d(CentralAmt)/dt = 1/PK * ( -(CLd*(CentralConc-PeriConc))
                                 - (CL*CentralConc)
                                 - (Vm*CentralConc/(Km+CentralConc))
                                 + (kabs*fbio*SCdepot)*PK )
    d(PeriAmt)/dt    = 1/PK * ( CLd*(CentralConc-PeriConc) )
    d(SCdepot)/dt    = 1/PK * ( -(kabs*fbio*SCdepot)*PK - (kabs*(1-fbio)*SCdepot)*PK )
    d(AUC)/dt        = 1/PK * ( CentralConc )
    d(Cmax)/dt       = 1/PK * ( 50*(CentralConc-Cmax)*(CentralConc>Cmax) )

Note on Cmax: SimBiology implements "running max" via a stiff relaxation
ODE (rate 50/day pulls Cmax up toward CentralConc whenever CentralConc
exceeds it, and holds otherwise). This is reproduced exactly rather than
replaced with a simpler post-hoc np.maximum.accumulate, to stay faithful to
the original model -- both give the same answer to solver tolerance, but
this is the literal transcription.

Default parameter values are the SimBiology model defaults (not yet fit to
any dataset). For byte-level validation against Case Study 1's own fitted
example (10 mg/kg IV bolus, pooled fit), see validation/case_study_1.py,
which overrides V1, V2, CL, CLd with the fitted values reported in
casestudy1_fitting_combined_pooled.xlsx (and Table 6 of the paper).
"""
from __future__ import annotations

MODEL_NAME = "two_compartment"
DISPLAY_NAME = "Two-Compartment PK Model (+ optional Michaelis-Menten clearance)"
ALIASES = [
    "2-compartment model", "2 compartment model", "two-compartment model",
    "two compartment model", "2cpt", "2-cpt", "twocomp", "two_compartment",
    "2cmpt-model", "2cmpt", "casestudy1", "case study 1",
]

SPECIES = ["CentralAmt", "PeriAmt", "SCdepot", "AUC", "Cmax"]
SPECIES_UNITS = {
    "CentralAmt": "mcg/kg",
    "PeriAmt": "mcg/kg",
    "SCdepot": "mcg/kg",
    "AUC": "mcg/mL*day",
    "Cmax": "mcg/mL",
}
DEFAULT_INIT = {
    "CentralAmt": 0.0,
    "PeriAmt": 0.0,
    "SCdepot": 0.0,
    "AUC": 0.0,
    "Cmax": 0.0,
}

# SimBiology default parameter values (see equations PDF parameter table).
DEFAULT_PARAMS = {
    "PK": 1.0,        # compartment scale factor (dimensionless, always 1)
    "CL": 5.0,        # mL/day/kg
    "CLd": 10.0,      # mL/day/kg
    "fbio": 0.7,      # fraction
    "kabs": 10.0,     # 1/day
    "Km": 5.0,        # mcg/mL
    "V1": 40.0,       # mL/kg
    "V2": 40.0,       # mL/kg
    "Vm": 0.0,        # mcg/day/kg  (0 => linear PK only, matches SimBiology default)
}
PARAM_UNITS = {
    "PK": "dimensionless", "CL": "mL/day/kg", "CLd": "mL/day/kg", "fbio": "fraction",
    "kabs": "1/day", "Km": "mcg/mL", "V1": "mL/kg", "V2": "mL/kg", "Vm": "mcg/day/kg",
}

# Default administration route: bolus/infusion into CentralAmt for IV,
# or bolus into SCdepot for extravascular/subcutaneous dosing.
DOSE_COMPARTMENTS = {"iv": "CentralAmt", "sc": "SCdepot", "extravascular": "SCdepot"}


def observables(t, y, p):
    CentralAmt, PeriAmt, SCdepot, AUC, Cmax = y
    CentralConc = CentralAmt / p["V1"]
    PeriConc = PeriAmt / p["V2"]
    import math
    log10Conc = math.log10(CentralConc + 1e-6)
    return {
        "CentralConc": CentralConc,
        "PeriConc": PeriConc,
        "log10Conc": log10Conc,
    }


def rhs(t, y, p):
    CentralAmt, PeriAmt, SCdepot, AUC, Cmax = y
    PK = p["PK"]
    CL, CLd, fbio, kabs, Km, V1, V2, Vm = (
        p["CL"], p["CLd"], p["fbio"], p["kabs"], p["Km"], p["V1"], p["V2"], p["Vm"]
    )

    CentralConc = CentralAmt / V1
    PeriConc = PeriAmt / V2

    dCentralAmt = (1.0 / PK) * (
        -(CLd * (CentralConc - PeriConc))
        - (CL * CentralConc)
        - (Vm * CentralConc / (Km + CentralConc))
        + ((kabs * fbio * SCdepot) * PK)
    )
    dPeriAmt = (1.0 / PK) * (CLd * (CentralConc - PeriConc))
    dSCdepot = (1.0 / PK) * (
        -((kabs * fbio * SCdepot) * PK) - ((kabs * (1.0 - fbio) * SCdepot) * PK)
    )
    dAUC = (1.0 / PK) * CentralConc
    dCmax = (1.0 / PK) * (50.0 * (CentralConc - Cmax) * (1.0 if CentralConc > Cmax else 0.0))

    return [dCentralAmt, dPeriAmt, dSCdepot, dAUC, dCmax]
