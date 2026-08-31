"""
20 case studies (5 per model) used to exercise the dashboard agent
end-to-end: natural-language prompts a real user might type, covering dose
levels, dose regimens (repeat/infusion/route), parameter-variant/scenario
comparisons (including an illustrative species comparison per model), and
model-specific mechanistic questions. Each prompt is sent as a fresh
conversation to core.agent.PkpdAgentSession by tests/run_live_tests.py.
"""

CASE_STUDIES = [
    # ---------------- two_compartment (5) ----------------
    {
        "id": "2CPT-01",
        "model": "two_compartment",
        "title": "Dose-response sweep",
        "prompt": "Run the #2cmpt-model at 1, 3, and 10 mg/kg IV bolus doses over 28 days. Plot central concentration on a log scale and tell me how Cmax and AUC scale with dose.",
    },
    {
        "id": "2CPT-02",
        "model": "two_compartment",
        "title": "Repeated dosing regimen",
        "prompt": "For the 2-compartment model, compare a single 10 mg/kg IV dose to a 10 mg/kg IV dose given once weekly for 4 doses. Show me central concentration over 28 days and how much accumulation happens by the last dose.",
    },
    {
        "id": "2CPT-03",
        "model": "two_compartment",
        "title": "SC vs IV route / bioavailability",
        "prompt": "Compare a 5 mg/kg IV bolus to a 5 mg/kg subcutaneous dose in the 2-compartment model over 14 days. How does the SC route change Cmax and Tmax given the default bioavailability?",
    },
    {
        "id": "2CPT-04",
        "model": "two_compartment",
        "title": "Nonlinear (Michaelis-Menten) clearance saturation",
        "prompt": "Turn on nonlinear clearance in the 2-compartment model (Vm=200 mcg/day/kg, Km=5 mcg/mL) and compare 1 mg/kg vs 20 mg/kg IV doses over 21 days. Does the low dose clear proportionally faster than the high dose, consistent with saturable clearance?",
    },
    {
        "id": "2CPT-05",
        "model": "two_compartment",
        "title": "Cyno vs human (species) comparison",
        "prompt": "Using the 2-compartment model, give me an illustrative comparison of a 3 mg/kg IV dose in a cynomolgus monkey versus a human, scaling clearance and volume allometrically by body weight. Plot both concentration-time profiles together.",
    },
    # ---------------- two_compartment_tmdd (5) ----------------
    {
        "id": "TMDD-01",
        "model": "two_compartment_tmdd",
        "title": "High vs low affinity",
        "prompt": "In the #tmdd model, compare a high-affinity antibody (KD=0.1 nM) to a low-affinity antibody (KD=10 nM) at the same 1000 mcg/kg IV dose, with a target baseline of 10 nM and target half-life of 3 days. Plot free antibody concentration and target fraction bound over 28 days.",
    },
    {
        "id": "TMDD-02",
        "model": "two_compartment_tmdd",
        "title": "Dose escalation and target suppression duration",
        "prompt": "For the TMDD model with KD=0.5 nM, target_init=10 nM, target_thalf=2 days, compare IV doses of 100, 1000, and 5000 mcg/kg over 28 days. At each dose, how many days does target fraction bound stay above 90%?",
    },
    {
        "id": "TMDD-03",
        "model": "two_compartment_tmdd",
        "title": "Infusion vs bolus",
        "prompt": "Compare giving 2000 mcg/kg of the TMDD-model antibody as an instant IV bolus versus as a 4-hour infusion (target_init=5 nM, KD=1 nM). Does the route change peak free antibody concentration much?",
    },
    {
        "id": "TMDD-04",
        "model": "two_compartment_tmdd",
        "title": "Repeated Q4W dosing",
        "prompt": "Simulate 1000 mcg/kg of the TMDD model dosed once every 4 weeks for 3 doses (target_init=8 nM, target_thalf=4 days, KD=0.2 nM). Track target fraction bound over 84 days -- does target suppression fully recover between doses?",
    },
    {
        "id": "TMDD-05",
        "model": "two_compartment_tmdd",
        "title": "Complex clearance factor sensitivity",
        "prompt": "Using the TMDD model at a fixed 1000 mcg/kg dose (target_init=10 nM), compare complCLfactor=1 (complex cleared same as free drug) vs complCLfactor=10 (complex cleared 10x faster). How does this change total antibody concentration over time?",
    },
    # ---------------- indirect_response (5) ----------------
    {
        "id": "IDR-01",
        "model": "indirect_response",
        "title": "Compare all four IDR turnover model variants",
        "prompt": "Using the #indirect-response model, give a 5 mg/kg IV dose and compare the response curve for all four turnover model variants (SimNo 1 through 4) with IC50=EC50=20 mcg/mL and Emax=1.5. Which ones rise and which fall relative to baseline?",
    },
    {
        "id": "IDR-02",
        "model": "indirect_response",
        "title": "Pyridostigmine-like inhibition-of-loss example",
        "prompt": "Model a 5 mg IV dose of a cholinesterase inhibitor in a 70 kg patient using the indirect response model, model variant 2 (inhibition of loss), with IC50=0.05 mcg/mL. Plot drug concentration and response over 10 hours (use days as your time unit, so 10 hours = 0.4167 days).",
    },
    {
        "id": "IDR-03",
        "model": "indirect_response",
        "title": "Dose-response of inhibition potency",
        "prompt": "For the indirect response model (SimNo=1, inhibition of production), compare 1, 5, and 20 mg/kg IV doses with IC50=10 mcg/mL over 10 days. How does the maximum percent suppression of response change with dose?",
    },
    {
        "id": "IDR-04",
        "model": "indirect_response",
        "title": "Emax/EC50 sensitivity for stimulation model",
        "prompt": "Using indirect response model variant 3 (stimulation of production) at a fixed 5 mg/kg IV dose, compare Emax=1 vs Emax=4 (EC50=5 mcg/mL both). How much higher does the peak response get with the larger Emax?",
    },
    {
        "id": "IDR-05",
        "model": "indirect_response",
        "title": "Fast vs slow turnover (kout) comparison",
        "prompt": "For the indirect response model, compare a fast-turnover response system (kin=2, kout=2) to a slow-turnover one (kin=0.2, kout=0.2) using model variant 2 at a 5 mg/kg IV dose. Which one shows a more delayed, blunted response?",
    },
    # ---------------- minpbpk (5) ----------------
    {
        "id": "PBPK-01",
        "model": "minpbpk",
        "title": "Dose escalation, nonlinear plasma PK",
        "prompt": "Using #minpbpk, simulate IV doses of 2.6, 130, and 1300 nmol over 28 days (672 hours). Plot plasma concentration on a log scale. Does the lowest dose clear disproportionately fast, consistent with target-mediated clearance?",
    },
    {
        "id": "PBPK-02",
        "model": "minpbpk",
        "title": "Tissue target expression comparison",
        "prompt": "In the minPBPK model at a fixed 130 nmol IV dose, compare low tight-tissue target synthesis (ksyn_tight=0) to high tight-tissue target synthesis (ksyn_tight=0.05 nM/hour, with TargetTight starting at 5 nM instead of 0). How does tissue antibody concentration differ?",
    },
    {
        "id": "PBPK-03",
        "model": "minpbpk",
        "title": "Affinity (KD) comparison",
        "prompt": "For the minPBPK model at 130 nmol IV, compare KD=0.01 nM (high affinity, the default) to KD=1 nM (lower affinity). Plot plasma concentration over 28 days and explain which one clears faster and why.",
    },
    {
        "id": "PBPK-04",
        "model": "minpbpk",
        "title": "Repeated dosing, trough tracking",
        "prompt": "Simulate the minPBPK model with 130 nmol IV dosed once weekly for 4 doses (672 hours total). Plot plasma concentration and tell me the trough (pre-dose) concentration just before each subsequent dose.",
    },
    {
        "id": "PBPK-05",
        "model": "minpbpk",
        "title": "Species/allometric-style clearance comparison",
        "prompt": "Using the minPBPK model, give an illustrative comparison of a small-animal-like scenario (scale CLp and plasma volume down for a ~3 kg body size) versus the default human-like parameterization, both dosed at 130 nmol IV. Plot plasma concentration for both and note this is an illustrative scaling, not validated species data.",
    },
]

assert len(CASE_STUDIES) == 20
assert sum(1 for c in CASE_STUDIES if c["model"] == "two_compartment") == 5
assert sum(1 for c in CASE_STUDIES if c["model"] == "two_compartment_tmdd") == 5
assert sum(1 for c in CASE_STUDIES if c["model"] == "indirect_response") == 5
assert sum(1 for c in CASE_STUDIES if c["model"] == "minpbpk") == 5
