"""
Case Study 4: Minimal Physiologically-Based PK (minPBPK) model with
target-mediated disposition in three tissue spaces, transcribed verbatim
from the SimBiology model export "casestudy4_minPBPK_equations.pdf"
(gPKPDSim supplementary material, Dua, Ma & Wang, J Pharmacokinet
Pharmacodyn 2017, Case Study 4; structure follows Cao & Jusko, J
Pharmacokinet Pharmacodyn 2014).

Four physiological spaces:
    Central (plasma), Tight tissue, Leaky tissue, Lymph
connected by convective lymph flow with vascular reflection coefficients
(Krogh-Erlang two-pore formalism), each of Central/Tight/Leaky carrying its
own free target pool with first-order turnover (ksyn/kdeg) and reversible
antibody binding (kon/KD) forming a complex cleared via internalization
(kint). Unlike Case Studies 1-3, amounts here are NOT per kg body weight --
AmtX is in micrograms and volumes are in liters (absolute, single-subject
scale), matching the Cao & Jusko physiological parameterization.

Species (state vector, in SPECIES order):
    AmtCentral, AmtTight, AmtLeaky, AmtLymph   (micrograms) -- antibody amounts
    TargetCentral, TargetTight, TargetLeaky    (nM) -- free target
    ComplexCentral, ComplexTight, ComplexLeaky (nM) -- antibody-target complex

Repeated assignments:
    ConcCentral    = AmtCentral / Vplasma           (mcg/L)
    ConcCentral_nM = ConcCentral / MWab              (nM)
    ConcTight      = AmtTight / Vtight               (mcg/L)
    ConcTight_nM   = ConcTight / MWab                (nM)
    ConcLeaky      = AmtLeaky / Vleaky               (mcg/L)
    ConcLeaky_nM   = ConcLeaky / MWab                (nM)
    Target_Tot     = TargetCentral + ComplexCentral  (nM)

ODEs (exactly as exported by SimBiology):
    d(AmtCentral)/dt = -(kon*ConcCentral_nM*TargetCentral - kon*KD*ComplexCentral)*Vplasma*MWab
                        - (1-sig_tight)*L_tight*ConcCentral
                        - (1-sig_leaky)*L_leaky*ConcCentral
                        + L*AmtLymph/Vlymph
                        - CLp*ConcCentral
    d(AmtTight)/dt   = (1-sig_tight)*L_tight*ConcCentral
                        - (1-sig_lymph)*L_tight*ConcTight
                        - (kon*ConcTight_nM*TargetTight - kon*KD*ComplexTight)*Vtight*MWab
    d(AmtLeaky)/dt   = (1-sig_leaky)*L_leaky*ConcCentral
                        - (1-sig_lymph)*L_leaky*ConcLeaky
                        - (kon*ConcLeaky_nM*TargetLeaky - kon*KD*ComplexLeaky)*Vleaky*MWab
    d(AmtLymph)/dt   = (1-sig_lymph)*L_tight*ConcTight + (1-sig_lymph)*L_leaky*ConcLeaky
                        - L*AmtLymph/Vlymph
    d(TargetCentral)/dt = ksyn_central - kdeg_central*TargetCentral
                        - (kon*ConcCentral_nM*TargetCentral - kon*KD*ComplexCentral)
    d(TargetLeaky)/dt   = ksyn_leaky - kdeg_leaky*TargetLeaky
                        - (kon*ConcLeaky_nM*TargetLeaky - kon*KD*ComplexLeaky)
    d(TargetTight)/dt   = ksyn_tight - kdeg_tight*TargetTight
                        - (kon*ConcTight_nM*TargetTight - kon*KD*ComplexTight)
    d(ComplexCentral)/dt = (kon*ConcCentral_nM*TargetCentral - kon*KD*ComplexCentral) - kint*ComplexCentral
    d(ComplexLeaky)/dt   = (kon*ConcLeaky_nM*TargetLeaky - kon*KD*ComplexLeaky) - kint*ComplexLeaky
    d(ComplexTight)/dt   = (kon*ConcTight_nM*TargetTight - kon*KD*ComplexTight) - kint*ComplexTight

Default parameter values are the SimBiology model defaults (Cao & Jusko
2014 physiological base case), and default initial target is 10 nM in the
central compartment only. Note (per the published erratum referenced in
the paper): CLp should be 1e-4 L/h -- the SimBiology template default of
0.07 L/h shown in the equations export is the *pre-correction* value shown
in the supplement; both are exposed as an overridable parameter, and the
validation script demonstrates the difference this correction makes.
"""
from __future__ import annotations

MODEL_NAME = "minpbpk"
DISPLAY_NAME = "Minimal PBPK Model with Tissue-Level TMDD"
ALIASES = [
    "minpbpk", "min pbpk", "minimal pbpk", "pbpk model", "pbpk", "minimal physiologically based pk",
    "casestudy4", "case study 4",
]

SPECIES = [
    "AmtCentral", "AmtTight", "AmtLeaky", "AmtLymph",
    "TargetCentral", "TargetTight", "TargetLeaky",
    "ComplexCentral", "ComplexTight", "ComplexLeaky",
]
SPECIES_UNITS = {
    "AmtCentral": "mcg", "AmtTight": "mcg", "AmtLeaky": "mcg", "AmtLymph": "mcg",
    "TargetCentral": "nM", "TargetTight": "nM", "TargetLeaky": "nM",
    "ComplexCentral": "nM", "ComplexTight": "nM", "ComplexLeaky": "nM",
}
DEFAULT_INIT = {
    "AmtCentral": 0.0, "AmtTight": 0.0, "AmtLeaky": 0.0, "AmtLymph": 0.0,
    "TargetCentral": 10.0, "TargetTight": 0.0, "TargetLeaky": 0.0,
    "ComplexCentral": 0.0, "ComplexTight": 0.0, "ComplexLeaky": 0.0,
}

DEFAULT_PARAMS = {
    "CentralTarget0": 10.0, "LeakyTarget0": 0.0, "TightTarget0": 0.0,  # nM, informational (mirrors initial conditions)
    "CLp": 0.07,          # L/hour  (see erratum note above: paper says should be 1e-4 L/h)
    "KD": 0.01,           # nM
    "kdeg_central": 0.01, "kdeg_leaky": 0.01, "kdeg_tight": 0.01,       # 1/hour
    "kint": 0.03,         # 1/hour
    "kon": 0.1,           # 1/nM/hour
    "ksyn_central": 0.1, "ksyn_leaky": 0.0, "ksyn_tight": 0.0,          # nM/hour
    "L": 0.121,           # L/hour  (total lymph flow)
    "L_leaky": 0.081,     # L/hour
    "L_tight": 0.04,      # L/hour
    "MWab": 150.0,        # mcg/nmol
    "sig_leaky": 0.687,   # reflection coefficient, leaky tissue
    "sig_lymph": 0.2,     # reflection coefficient, lymph
    "sig_tight": 0.945,   # reflection coefficient, tight tissue
    "Vleaky": 4.368,      # L
    "Vlymph": 5.2,        # L
    "Vplasma": 2.6,       # L
    "Vtight": 8.112,      # L
}
PARAM_UNITS = {
    "CentralTarget0": "nM", "LeakyTarget0": "nM", "TightTarget0": "nM",
    "CLp": "L/hour", "KD": "nM", "kdeg_central": "1/hour", "kdeg_leaky": "1/hour",
    "kdeg_tight": "1/hour", "kint": "1/hour", "kon": "1/nM/hour",
    "ksyn_central": "nM/hour", "ksyn_leaky": "nM/hour", "ksyn_tight": "nM/hour",
    "L": "L/hour", "L_leaky": "L/hour", "L_tight": "L/hour", "MWab": "mcg/nmol",
    "sig_leaky": "unitless", "sig_lymph": "unitless", "sig_tight": "unitless",
    "Vleaky": "L", "Vlymph": "L", "Vplasma": "L", "Vtight": "L",
}

# minPBPK dosing is a direct IV bolus/infusion into plasma (AmtCentral); no
# subcutaneous depot is part of this model.
DOSE_COMPARTMENTS = {"iv": "AmtCentral"}


def observables(t, y, p):
    (AmtCentral, AmtTight, AmtLeaky, AmtLymph,
     TargetCentral, TargetTight, TargetLeaky,
     ComplexCentral, ComplexTight, ComplexLeaky) = y
    Vplasma, Vtight, Vleaky, MWab = p["Vplasma"], p["Vtight"], p["Vleaky"], p["MWab"]

    ConcCentral = AmtCentral / Vplasma
    ConcCentral_nM = ConcCentral / MWab
    ConcTight = AmtTight / Vtight
    ConcTight_nM = ConcTight / MWab
    ConcLeaky = AmtLeaky / Vleaky
    ConcLeaky_nM = ConcLeaky / MWab
    Target_Tot = TargetCentral + ComplexCentral

    return {
        "ConcCentral": ConcCentral, "ConcCentral_nM": ConcCentral_nM,
        "ConcTight": ConcTight, "ConcTight_nM": ConcTight_nM,
        "ConcLeaky": ConcLeaky, "ConcLeaky_nM": ConcLeaky_nM,
        "Target_Tot": Target_Tot,
    }


def rhs(t, y, p):
    (AmtCentral, AmtTight, AmtLeaky, AmtLymph,
     TargetCentral, TargetTight, TargetLeaky,
     ComplexCentral, ComplexTight, ComplexLeaky) = y

    CLp = p["CLp"]
    KD = p["KD"]
    kdeg_central, kdeg_leaky, kdeg_tight = p["kdeg_central"], p["kdeg_leaky"], p["kdeg_tight"]
    kint = p["kint"]
    kon = p["kon"]
    ksyn_central, ksyn_leaky, ksyn_tight = p["ksyn_central"], p["ksyn_leaky"], p["ksyn_tight"]
    L, L_leaky, L_tight = p["L"], p["L_leaky"], p["L_tight"]
    MWab = p["MWab"]
    sig_leaky, sig_lymph, sig_tight = p["sig_leaky"], p["sig_lymph"], p["sig_tight"]
    Vleaky, Vlymph, Vplasma, Vtight = p["Vleaky"], p["Vlymph"], p["Vplasma"], p["Vtight"]

    ConcCentral = AmtCentral / Vplasma
    ConcCentral_nM = ConcCentral / MWab
    ConcTight = AmtTight / Vtight
    ConcTight_nM = ConcTight / MWab
    ConcLeaky = AmtLeaky / Vleaky
    ConcLeaky_nM = ConcLeaky / MWab

    bind_central = kon * ConcCentral_nM * TargetCentral - kon * KD * ComplexCentral
    bind_tight = kon * ConcTight_nM * TargetTight - kon * KD * ComplexTight
    bind_leaky = kon * ConcLeaky_nM * TargetLeaky - kon * KD * ComplexLeaky

    dAmtCentral = (
        -(bind_central * Vplasma * MWab)
        - ((1.0 - sig_tight) * L_tight * ConcCentral)
        - ((1.0 - sig_leaky) * L_leaky * ConcCentral)
        + (L * AmtLymph / Vlymph)
        - (CLp * ConcCentral)
    )
    dAmtTight = (
        ((1.0 - sig_tight) * L_tight * ConcCentral)
        - ((1.0 - sig_lymph) * L_tight * ConcTight)
        - (bind_tight * Vtight * MWab)
    )
    dAmtLeaky = (
        ((1.0 - sig_leaky) * L_leaky * ConcCentral)
        - ((1.0 - sig_lymph) * L_leaky * ConcLeaky)
        - (bind_leaky * Vleaky * MWab)
    )
    dAmtLymph = (
        ((1.0 - sig_lymph) * L_tight * ConcTight)
        + ((1.0 - sig_lymph) * L_leaky * ConcLeaky)
        - (L * AmtLymph / Vlymph)
    )

    dTargetCentral = ksyn_central - (kdeg_central * TargetCentral) - bind_central
    dTargetLeaky = ksyn_leaky - (kdeg_leaky * TargetLeaky) - bind_leaky
    dTargetTight = ksyn_tight - (kdeg_tight * TargetTight) - bind_tight

    dComplexCentral = bind_central - (kint * ComplexCentral)
    dComplexLeaky = bind_leaky - (kint * ComplexLeaky)
    dComplexTight = bind_tight - (kint * ComplexTight)

    return [
        dAmtCentral, dAmtTight, dAmtLeaky, dAmtLymph,
        dTargetCentral, dTargetTight, dTargetLeaky,
        dComplexCentral, dComplexTight, dComplexLeaky,
    ]
