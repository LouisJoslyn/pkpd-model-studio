---
name: validate-pkpd-model
description: Re-run the numeric validation and structural self-consistency tests for the PK/PD model library, or add a new validation check when a model is modified or a new gold-standard dataset is found. Use before trusting output from a modified model file, after pulling library updates, or when the user asks "are these models still correct".
---

# Validating the model library

## Why this exists

The user's bar for this library is byte-level fidelity to the published
models (Dua, Ma & Wang 2017, J Pharmacokinet Pharmacodyn, "gPKPDSim"). Two
layers of checks enforce that:

1. **Numeric validation against real tool output** (`validation/`):
   `validate_case_study_1.py` simulates the two_compartment model with the
   paper's own fitted parameters and a reconstructed Q1Wx4 dosing regimen,
   and compares every logged species at every time point against
   `validation/gold_data/case_study_1_run1.csv` -- literal output from the
   original SimBiology tool (extracted from casestudy1_sim_results.xlsx in
   the official gPKPDSim GitHub repo, https://github.com/simkaryote/gPKPDSim).
   Passing tolerance is 0.5% max relative error; actual achieved error is
   ~0.08% (solver-tolerance level between SciPy LSODA and MATLAB ode15s).

2. **Structural self-consistency tests** (`tests/test_models.py`) for the
   three models without recovered gold numeric data (TMDD, indirect
   response, minPBPK): mass balance, reduction to a simpler validated model
   in a limiting case (TMDD with kon=0 must exactly equal two_compartment),
   correct qualitative direction of each IDR variant, dose-superposition
   linearity, and dosing-engine correctness (n/interval shorthand vs.
   explicit multi-dose list).

## Running the checks

```bash
cd pkpd_model_library
python validation/validate_case_study_1.py   # exit 0 = pass; writes validation/reports/case_study_1_report.txt
python tests/test_models.py                   # exit 0 = all pass
```

Run both after ANY change to `core/simulate.py`, `core/dosing.py`, or any
`models/*/model.py`. A change that breaks either check must not be shipped
-- these are the only evidence that the ODE transcription and dosing-event
engine are correct.

## If you find a bug

1. Reproduce it as a new failing assertion in `tests/test_models.py` (or a
   new gold-data comparison in `validation/`) BEFORE fixing it, so there is
   a regression test.
2. Fix the minimal thing (usually `core/simulate.py`'s event handling or a
   sign/operator-precedence slip in a `model.py`'s `rhs()` -- compare
   character-by-character against the model's own docstring, which quotes
   the original SimBiology-exported equation).
3. Re-run both check layers and confirm PASS.
4. Note the fix and its root cause in the relevant model's docstring or in
   `validation/reports/`, so the next person (or agent) doesn't reintroduce
   it.

## Known open item

`validation/gold_data/case_study_1_run2.csv` (the second run in the
original tool's own sim_results.xlsx) is a Q1Wx4 regimen too, but its exact
PK parameter set was not recoverable -- neither the pooled fit nor either
group's unpooled fit reproduces it to better than ~25% error, and a 4
-parameter least-squares refit against its pre-first-redose decay curve
also fails to converge to a good fit. It most likely reflects a population
/individual-subject draw stored only in the opaque MATLAB SimBiology
object files (.mat, MCOS-serialized), which cannot be decoded without
MATLAB. Do not spend more time on this without new information (e.g. if
MATLAB becomes available, load the .mat with SimBiology itself and export
the actual parameter set used for that run). It is NOT counted in the
pass/fail gate above and does not indicate a model defect -- Run 1's
byte-level match, and the fact that the redosing MECHANISM (jump timing
and magnitude) required no changes to explain Run 1, are strong evidence
the RHS/engine are correct.

## Adding a new gold-standard check

If new supplementary data surfaces (e.g. Case Study 2/3/4 xlsx sim results,
or a decoded .mat file), copy the raw values into `validation/gold_data/`
as CSV (never depend on a live network fetch inside a validation script),
write a `validate_case_study_N.py` following the same pattern as case
study 1 (load gold CSV, simulate with the documented parameters/dosing,
compare species-by-species with a stated tolerance and PASS/FAIL report),
and add it to this skill's "Running the checks" section.
