"""
Case Study 3: Indirect Response (IDR) models driven by a two-compartment PK
model, transcribed verbatim from the SimBiology model export
"casestudy3_IDR_TwoCompPK_equations.pdf" (gPKPDSim supplementary material,
Dua, Ma & Wang, J Pharmacokinet Pharmacodyn 2017, Case Study 3).

The PK sub-model is identical to Case Study 1 (two-compartment + optional
Michaelis-Menten clearance). Four classic Dayneka/Jusko indirect-response
turnover models are computed in parallel from the same central-compartment
concentration driver; `SimNo` (1-4) selects which one is exposed as
`Response` (matching the SimBiology piecewise repeated assignment), but all
four state variables are always integrated so any of them can be inspected.

    Model 1 - Inhibition of production (kin):
        dR1/dt = kin*(1 - C/(IC50+C)) - kout*R1
    Model 2 - Inhibition of loss (kout):
        dR2/dt = kin - kout*(1 - C/(IC50+C))*R2
    Model 3 - Stimulation of production (kin):
        dR3/dt = kin*(1 + Emax*C/(EC50+C)) - kout*R3
    Model 4 - Stimulation of loss (kout):
        dR4/dt = kin - kout*(1 + Emax*C/(EC50+C))*R4

All four response species initialize at 1.0 (steady state at C=0, since
kin/kout = 1/1 = 1 by default), matching the SimBiology defaults.

Species (state vector, in SPECIES order):
    CentralAmt, PeriAmt, SCdepot, AUC   -- identical PK states to Case Study 1
    R1, R2, R3, R4                      -- the four IDR response variables

Worked examples from the paper (Case Study 3):
    Example 1 - Pyridostigmine 5 mg IV in a 70 kg subject; Model 2
                (inhibition of loss) on acetylcholinesterase-mediated
                muscle response (Jusko & Ko 1994).
    Example 2 - Cimetidine 300 mg IV; Model 3 (stimulation of production)
                on plasma prolactin (Jusko & Ko 1994).
See validation/case_study_3.py for parameterization notes; exact fitted
parameter values for these two literature examples were not recovered from
the public supplement (only the model equations/defaults were exported),
so those two examples are documented as illustrative rather than
byte-validated -- the underlying IDR equations themselves are the
byte-exact SimBiology transcription above.
"""
from __future__ import annotations

MODEL_NAME = "indirect_response"
DISPLAY_NAME = "Indirect Response (Turnover) Model + Two-Compartment PK"
ALIASES = [
    "indirect response model", "idr model", "indirect response", "turnover model",
    "pd model", "idr", "indirect-response", "casestudy3", "case study 3",
]

SPECIES = ["CentralAmt", "PeriAmt", "SCdepot", "AUC", "R1", "R2", "R3", "R4"]
SPECIES_UNITS = {
    "CentralAmt": "mcg/kg", "PeriAmt": "mcg/kg", "SCdepot": "mcg/kg", "AUC": "mcg/mL*day",
    "R1": "unitless", "R2": "unitless", "R3": "unitless", "R4": "unitless",
}
DEFAULT_INIT = {
    "CentralAmt": 0.0, "PeriAmt": 0.0, "SCdepot": 0.0, "AUC": 0.0,
    "R1": 1.0, "R2": 1.0, "R3": 1.0, "R4": 1.0,
}

DEFAULT_PARAMS = {
    "CL": 5.0, "CLd": 10.0, "V1": 40.0, "V2": 40.0, "Vm": 0.0, "Km": 5.0,
    "kabs": 10.0, "fbio": 0.7,
    "kin": 1.0, "kout": 1.0, "IC50": 1.0, "EC50": 1.0, "Emax": 1.0,
    "SimNo": 2.0,   # which response variant is exposed as `Response` (1-4)
}
PARAM_UNITS = {
    "CL": "mL/day/kg", "CLd": "mL/day/kg", "V1": "mL/kg", "V2": "mL/kg",
    "Vm": "mcg/day/kg", "Km": "mcg/mL", "kabs": "1/day", "fbio": "fraction",
    "kin": "1/day (model-dependent)", "kout": "1/day", "IC50": "mcg/mL", "EC50": "mcg/mL",
    "Emax": "unitless", "SimNo": "unitless (1-4)",
}

DOSE_COMPARTMENTS = {"iv": "CentralAmt", "sc": "SCdepot", "extravascular": "SCdepot"}

RESPONSE_LABELS = {
    1: "R1 (Inhibition of production, kin)",
    2: "R2 (Inhibition of loss, kout)",
    3: "R3 (Stimulation of production, kin)",
    4: "R4 (Stimulation of loss, kout)",
}


def observables(t, y, p):
    CentralAmt, PeriAmt, SCdepot, AUC, R1, R2, R3, R4 = y
    CentralConc = CentralAmt / p["V1"]
    PeriConc = PeriAmt / p["V2"]
    sim_no = int(round(p["SimNo"]))
    response = {1: R1, 2: R2, 3: R3, 4: R4}.get(sim_no, 0.0)
    return {"CentralConc": CentralConc, "PeriConc": PeriConc, "Response": response}


def rhs(t, y, p):
    CentralAmt, PeriAmt, SCdepot, AUC, R1, R2, R3, R4 = y
    CL, CLd, V1, V2, Vm, Km, kabs, fbio = (
        p["CL"], p["CLd"], p["V1"], p["V2"], p["Vm"], p["Km"], p["kabs"], p["fbio"]
    )
    kin, kout, IC50, EC50, Emax = p["kin"], p["kout"], p["IC50"], p["EC50"], p["Emax"]

    CentralConc = CentralAmt / V1
    PeriConc = PeriAmt / V2

    dCentralAmt = (
        -(CLd * (CentralConc - PeriConc))
        - (CL * CentralConc)
        - (Vm * CentralConc / (Km + CentralConc))
        + (kabs * fbio * SCdepot)
    )
    dPeriAmt = CLd * (CentralConc - PeriConc)
    dSCdepot = -(kabs * fbio * SCdepot) - (kabs * (1.0 - fbio) * SCdepot)
    dAUC = CentralConc

    C = CentralConc
    dR1 = (kin * (1.0 - C / (IC50 + C))) - (kout * R1)
    dR2 = -(kout * (1.0 - C / (IC50 + C)) * R2) + kin
    dR3 = -(kout * R3) + (kin * (1.0 + Emax * C / (EC50 + C)))
    dR4 = -(kout * (1.0 + Emax * C / (EC50 + C)) * R4) + kin

    return [dCentralAmt, dPeriAmt, dSCdepot, dAUC, dR1, dR2, dR3, dR4]
