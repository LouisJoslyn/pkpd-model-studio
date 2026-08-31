# Live case-study test report

**20/20 run.** PASS=20  REVIEW=0  FAIL=0

## 2CPT-01 — Dose-response sweep (two_compartment)  [PASS]
*1 simulate call(s), 3 run(s) total, 1 figure(s)* — cost $0.0246  time 19.4s

**Prompt:** Run the #2cmpt-model at 1, 3, and 10 mg/kg IV bolus doses over 28 days. Plot central concentration on a log scale and tell me how Cmax and AUC scale with dose.

**Response:**

Here are the results for a single IV bolus over 28 days using the two-compartment model (figure: **sim_ac91a8baa1.png**).

---

### Key Summary (CentralConc, mcg/mL)

| Dose | Cmax (mcg/mL) | AUC₀₋₂₈ (mcg/mL·day) | Conc at Day 28 |
|------|--------------|----------------------|----------------|
| 1 mg/kg | 25.0 | 162.8 | 2.04 |
| 3 mg/kg | 75.0 | 488.3 | 6.12 |
| 10 mg/kg | 250.0 | 1627.7 | 20.41 |

---

### Dose–Exposure Scaling: Perfectly Linear

Both **Cmax** and **AUC scale exactly proportionally with dose** (dose-proportional PK):

- **Cmax:** 25 → 75 → 250 mcg/mL = **exactly 3× and 10× the 1 mg/kg value**
- **AUC₀₋₂₈:** 162.8 → 488.3 → 1627.7 mcg·day/mL = **exactly 3× and 10× the 1 mg/kg value**

This is expected for a standard two-compartment model with **linear (first-order) clearance** — the ODEs are linear in drug amount, so halving or doubling the dose produces an identical fold-change in every exposure metric at every time point. The log-scale plot confirms this: all three curves are perfectly parallel, separated by constant vertical offsets of log(3) and log(10).

> If non-linear (Michaelis-Menten) clearance were switched on (by setting the MM clearance parameters), dose-proportionality would break down at high doses — Cmax would scale super-proportionally while AUC would scale even more so.

**Figures:** sim_ac91a8baa1.png

**Tool calls:** 1
  - `mcp__pkpd__simulate` args: `{"model": "2cmpt-model", "runs": [{"label": "1 mg/kg", "doses": [{"amount": 1, "amount_units": "mg/kg", "species": "CentralAmt", "kind": "bolus", "time": 0}]}, {"label": "3 mg/kg", "doses": [{"amount": 3, "amount_units": "mg/kg", "species": "CentralAmt", "kind": "bolus", "time": 0}]}, {"label": "10 mg/kg", "doses": [{"amount": 10, "amount_units": "mg/kg", "species": "CentralAmt", "kind": "bolus", `

---

## 2CPT-02 — Repeated dosing regimen (two_compartment)  [PASS]
*1 simulate call(s), 2 run(s) total, 1 figure(s)* — cost $0.0392  time 31.4s

**Prompt:** For the 2-compartment model, compare a single 10 mg/kg IV dose to a 10 mg/kg IV dose given once weekly for 4 doses. Show me central concentration over 28 days and how much accumulation happens by the last dose.

**Response:**

I'll run both regimens simultaneously — let me pull the model defaults first to confirm parameter names, then simulate.
Good — now I'll run both regimens in one call, and use thresholds to precisely quantify accumulation at the 4th dose.
Here are the results from **sim_055d01d085.png**:

---

### Key Numbers

| Metric | Single Dose | Q1W × 4 |
|---|---|---|
| **Cmax (1st dose)** | 250.0 mcg/mL | 250.0 mcg/mL |
| **Cmax (peak overall)** | 250.0 mcg/mL | 391.3 mcg/mL (at Day 21, 4th dose) |
| **Conc at Day 28** | 20.4 mcg/mL | 161.8 mcg/mL |
| **AUC₀₋₂₈** | 1,628 mcg/mL·day | 5,135 mcg/mL·day |

---

### Accumulation Summary

- **Accumulation ratio at Cmax: 1.57×** — the peak after the 4th dose (391.3 mcg/mL) is 57% higher than after the 1st dose (250.0 mcg/mL), because drug carried over from prior doses adds to each subsequent bolus.
- **Trough accumulation is more pronounced**: at Day 28 (one week after the 4th dose), the multi-dose trough is **~7.9× higher** than the single-dose trough (161.8 vs 20.4 mcg/mL) — reflecting the substantial drug retained after four weeks of loading.
- The modest Cmax accumulation (1.57×) vs. large trough accumulation reflects the relatively fast distribution and moderate clearance (CL = 5 mL/day/kg, V₁ = 40 mL/kg) — peaks are dominated by each new bolus, but pre-dose troughs build up over the four-week period.

**Figures:** sim_055d01d085.png

**Tool calls:** 2
  - `mcp__pkpd__get_model_defaults` args: `{"model": "two_compartment"}`
  - `mcp__pkpd__simulate` args: `{"model": "two_compartment", "t_end": 28, "species_to_report": ["CentralConc"], "ylog": true, "runs": [{"label": "Single dose (10 mg/kg IV)", "doses": [{"species": "CentralAmt", "amount": 10, "amount_units": "mg/kg", "time": 0}]}, {"label": "Q1W x4 (10 mg/kg IV)", "doses": [{"species": "CentralAmt", "amount": 10, "amount_units": "mg/kg", "time": 0, "n": 4, "interval": 7}]}]}`

---

## 2CPT-03 — SC vs IV route / bioavailability (two_compartment)  [PASS]
*1 simulate call(s), 2 run(s) total, 1 figure(s)* — cost $0.0385  time 30.8s

**Prompt:** Compare a 5 mg/kg IV bolus to a 5 mg/kg subcutaneous dose in the 2-compartment model over 14 days. How does the SC route change Cmax and Tmax given the default bioavailability?

**Response:**

I'll grab the model defaults to confirm species/parameter names, then run both simulations in one shot.
Good. Default bioavailability is **fbio = 0.70** and absorption rate **kabs = 10 day⁻¹**. Now simulating both routes:
Here's the comparison (figure: **sim_b55ede201d.png**):

| Metric | 5 mg/kg IV bolus | 5 mg/kg SC |
|---|---|---|
| **Cmax** (mcg/mL) | 125.0 | 77.2 |
| **Tmax** (days) | 0.0 (instantaneous) | 0.35 (~8.4 h) |
| **Conc at Day 14** (mcg/mL) | 22.0 | 15.5 |
| **AUC₀₋₁₄** (mcg/mL·day) | 598.9 | 417.5 |

### Key takeaways

- **Cmax drops ~38%** with SC: from 125 → 77.2 mcg/mL. This is a *larger* reduction than bioavailability alone predicts — the absorption delay (kabs = 10 day⁻¹) spreads drug entry into the central compartment, blunting the peak beyond the 30% dose lost to bioavailability.
- **Tmax shifts from 0 → ~8.4 hours**: SC absorption creates a gradual rise rather than an instantaneous jump.
- **AUC₀₋₁₄ is ~30% lower** (599 → 418 mcg/mL·day), nearly exactly matching the default fbio = 0.70, confirming that the long-term systemic exposure loss is driven primarily by incomplete bioavailability, not the absorption rate.
- **Terminal concentrations** are also ~30% lower (22.0 → 15.5 mcg/mL) by Day 14, again tracking the bioavailability fraction once absorption is complete.

In summary: SC dosing trades a sharper, higher IV peak for a slower, lower, more sustained profile — classic flip-flop kinetics driven by kabs — with a permanent ~30% AUC penalty from the 70% bioavailability.

**Figures:** sim_b55ede201d.png

**Tool calls:** 2
  - `mcp__pkpd__get_model_defaults` args: `{"model": "two_compartment"}`
  - `mcp__pkpd__simulate` args: `{"model": "two_compartment", "t_end": 14, "runs": [{"label": "5 mg/kg IV bolus", "doses": [{"amount": 5, "amount_units": "mg/kg", "species": "CentralAmt", "kind": "bolus", "time": 0}]}, {"label": "5 mg/kg SC", "doses": [{"amount": 5, "amount_units": "mg/kg", "species": "SCdepot", "kind": "bolus", "time": 0}]}], "species_to_report": ["CentralConc"], "ylog": true, "dt_eval": 0.05}`

---

## 2CPT-04 — Nonlinear (Michaelis-Menten) clearance saturation (two_compartment)  [PASS]
*1 simulate call(s), 2 run(s) total, 1 figure(s)* — cost $0.0502  time 39.7s

**Prompt:** Turn on nonlinear clearance in the 2-compartment model (Vm=200 mcg/day/kg, Km=5 mcg/mL) and compare 1 mg/kg vs 20 mg/kg IV doses over 21 days. Does the low dose clear proportionally faster than the high dose, consistent with saturable clearance?

**Response:**

Let me first check the model's parameter names for Michaelis-Menten clearance, then run the simulation.
The parameter names are confirmed: `Vm` (mcg/day/kg) and `Km` (mcg/mL). The default `Vm=0` means MM clearance is off — setting `Vm=200` turns it on. Now running the comparison:
Here's a clear picture of saturable (nonlinear) clearance in action. Results from **sim_ca09cda8d8.png**:

| Run | Cmax (mcg/mL) | AUC₀₋₂₁ (mcg/mL·day) | Conc at Day 21 (mcg/mL) |
|---|---|---|---|
| **1 mg/kg IV** | 25.0 | 47.9 | 0.045 |
| **20 mg/kg IV** | 500.0 | 2,526 | 33.1 |

---

### Yes — strongly consistent with saturable clearance

Three lines of evidence:

1. **Disproportionate AUC:** The dose increased 20×, but AUC increased **~53×** (2526 / 47.9). Under purely linear clearance, AUC would scale exactly 20×. The high-dose AUC is 2.6× larger on a dose-normalized basis, reflecting reduced effective clearance at high concentrations.

2. **Residual drug at Day 21:** The 20 mg/kg arm still has **33.1 mcg/mL** remaining (>> Km = 5 mcg/mL, so still deep in the saturated regime). The 1 mg/kg arm is nearly gone at **0.045 mcg/mL** — a 735-fold difference in terminal concentration vs. the expected 20-fold for linear kinetics.

3. **Mechanistic explanation:** Both doses start above Km (Cmax = 25 and 500 mcg/mL vs. Km = 5 mcg/mL), so both are initially saturated. However, the 1 mg/kg dose quickly falls *below* Km into the linear (faster, first-order-like) regime and clears rapidly. The 20 mg/kg dose stays well above Km for the entire 21-day window, where MM clearance is nearly constant (zero-order at ≈Vm = 200 mcg/day/kg), causing drug to persist far longer than proportionality would predict.

**Bottom line:** The low dose clears proportionally *much* faster — exactly the hallmark of Michaelis-Menten saturable clearance.

**Figures:** sim_ca09cda8d8.png

**Tool calls:** 2
  - `mcp__pkpd__get_model_defaults` args: `{"model": "two_compartment"}`
  - `mcp__pkpd__simulate` args: `{"model": "two_compartment", "runs": [{"label": "1 mg/kg IV", "doses": [{"amount": 1, "amount_units": "mg/kg", "species": "CentralAmt", "kind": "bolus", "time": 0}], "params": {"Vm": 200, "Km": 5}}, {"label": "20 mg/kg IV", "doses": [{"amount": 20, "amount_units": "mg/kg", "species": "CentralAmt", "kind": "bolus", "time": 0}], "params": {"Vm": 200, "Km": 5}}], "t_end": 21, "species_to_report": ["C`

---

## 2CPT-05 — Cyno vs human (species) comparison (two_compartment)  [PASS]
*1 simulate call(s), 2 run(s) total, 1 figure(s)* — cost $0.0689  time 50.9s

**Prompt:** Using the 2-compartment model, give me an illustrative comparison of a 3 mg/kg IV dose in a cynomolgus monkey versus a human, scaling clearance and volume allometrically by body weight. Plot both concentration-time profiles together.

**Response:**

Let me first check the model's default parameters so I can scale them correctly.
The model is parameterized in **per-kg units** (mL/day/kg, mL/kg), so allometric scaling works as follows:

- **Volumes (exponent = 1.0):** V/kg is constant across species → V1, V2 unchanged
- **Clearances (exponent = 0.75):** CL/kg ∝ BW^(−0.25) → larger animals have *lower* per-kg CL

Using **cynomolgus monkey ≈ 3 kg** and **human ≈ 70 kg**, with the model defaults treated as the human baseline:

> CL_cyno/kg = CL_human/kg × (3/70)^(−0.25) = 5.0 × (70/3)^0.25 ≈ **11.0 mL/day/kg**
> CLd_cyno/kg ≈ 10.0 × 2.20 ≈ **22.0 mL/day/kg**

Running the simulation now:
Here are the results (figure: **sim_aedd3043e2.png**):

---

### Key PK Summary — 3 mg/kg IV, 2-Compartment Model

| Parameter | Human (70 kg) | Cyno (~3 kg) |
|---|---|---|
| CL (mL/day/kg) | 5.0 | 11.0 |
| CLd (mL/day/kg) | 10.0 | 22.0 |
| V1, V2 (mL/kg) | 40, 40 | 40, 40 (unchanged) |
| **C₀ / Cmax (mcg/mL)** | **75.0** | **75.0** |
| **AUC₀₋₂₈ (mcg/mL·day)** | **488** | **265** |
| **Conc at Day 28 (mcg/mL)** | **6.12** | **0.97** |

---

### Interpretation

- **Cmax is identical** for both species (as expected for an IV bolus with the same V1/kg).
- The **cyno clears the drug ~2× faster on a per-kg basis** (CL 11 vs 5 mL/day/kg), yielding roughly half the AUC over 28 days and a terminal concentration ~6× lower than the human.
- This is the hallmark of allometric scaling with a 0.75 exponent: **smaller animals have higher mass-normalized clearance**, so drug exposures at the same mg/kg dose are lower and half-lives are shorter.

> ⚠️ **Illustrative only:** These are scaled from generic model defaults, not validated species-specific fitted parameters. Treat the cyno/human comparison as a qualitative PK shape demonstration, not a clinical or preclinical prediction.

**Figures:** sim_aedd3043e2.png

**Tool calls:** 2
  - `mcp__pkpd__get_model_defaults` args: `{"model": "two_compartment"}`
  - `mcp__pkpd__simulate` args: `{"model": "two_compartment", "runs": [{"label": "Human (70 kg)", "doses": [{"amount": 3, "amount_units": "mg/kg", "species": "CentralAmt", "time": 0}], "params": {"CL": 5, "CLd": 10, "V1": 40, "V2": 40}}, {"label": "Cyno (~3 kg)", "doses": [{"amount": 3, "amount_units": "mg/kg", "species": "CentralAmt", "time": 0}], "params": {"CL": 11, "CLd": 22, "V1": 40, "V2": 40}}], "t_end": 28, "species_to_re`

---

## TMDD-01 — High vs low affinity (two_compartment_tmdd)  [PASS]
*1 simulate call(s), 2 run(s) total, 1 figure(s)* — cost $0.0356  time 21.0s

**Prompt:** In the #tmdd model, compare a high-affinity antibody (KD=0.1 nM) to a low-affinity antibody (KD=10 nM) at the same 1000 mcg/kg IV dose, with a target baseline of 10 nM and target half-life of 3 days. Plot free antibody concentration and target fraction bound over 28 days.

**Response:**

Good — I have all the parameter names. Now I'll run both scenarios simultaneously with the shared overrides (`target_init=10`, `target_thalf=3`) and only `KD` differing.
Here's the TMDD comparison for **1000 mcg/kg IV**, `target_init = 10 nM`, `target_thalf = 3 days` — figure saved as **sim_03e50b9bf3.png**.

---

### 📊 Key Summary

| Metric | High Affinity (KD = 0.1 nM) | Low Affinity (KD = 10 nM) |
|---|---|---|
| **UnboundAbConc Cmax** | 25.0 mcg/mL | 25.0 mcg/mL |
| **UnboundAbConc at Day 28** | 0.075 mcg/mL | 1.15 mcg/mL |
| **UnboundAbConc AUC (0→28d)** | 111.8 mcg·day/mL | 132.0 mcg·day/mL |
| **TargetFracBound Cmax** | ~99.9% | ~93.7% |
| **TargetFracBound at Day 28** | 70.9% | 25.0% |
| **TargetFracBound AUC (0→28d)** | 27.0 | 15.4 |

---

### 🔍 Interpretation

Both antibodies start with the same Cmax (as expected for identical IV doses), but the **high-affinity antibody (KD = 0.1 nM)** shows markedly **faster free drug clearance** — its free antibody concentration at Day 28 is ~15× lower than the low-affinity variant. This is the hallmark of TMDD: tight binding sequesters the drug into drug–target complex, accelerating its apparent elimination. In return, the high-affinity antibody achieves **near-complete target suppression (~99.9% peak, 70.9% at Day 28)**, while the low-affinity antibody drops to only **25% target occupancy** by Day 28. The AUC for TargetFracBound is ~75% higher for the high-affinity compound, demonstrating a substantially more sustained pharmacodynamic effect despite the lower free drug exposure.

**Figures:** sim_03e50b9bf3.png

**Tool calls:** 2
  - `mcp__pkpd__get_model_defaults` args: `{"model": "tmdd"}`
  - `mcp__pkpd__simulate` args: `{"model": "tmdd", "runs": [{"label": "High Affinity (KD = 0.1 nM)", "doses": [{"amount": 1000, "amount_units": "mcg/kg", "species": "UnboundAbAmt"}], "params": {"KD": 0.1, "target_init": 10, "target_thalf": 3}}, {"label": "Low Affinity (KD = 10 nM)", "doses": [{"amount": 1000, "amount_units": "mcg/kg", "species": "UnboundAbAmt"}], "params": {"KD": 10, "target_init": 10, "target_thalf": 3}}], "t_en`

---

## TMDD-02 — Dose escalation and target suppression duration (two_compartment_tmdd)  [PASS]
*1 simulate call(s), 3 run(s) total, 1 figure(s)* — cost $0.0414  time 30.9s

**Prompt:** For the TMDD model with KD=0.5 nM, target_init=10 nM, target_thalf=2 days, compare IV doses of 100, 1000, and 5000 mcg/kg over 28 days. At each dose, how many days does target fraction bound stay above 90%?

**Response:**

Let me first confirm the exact parameter names, then run all three doses simultaneously with the 90% threshold.
Parameter names confirmed. Now running all three doses with the 90% threshold:
Here are the results (figure: **sim_e288e5cd69.png**). Parameters: KD = 0.5 nM, target_init = 10 nM, target_thalf = 2 days, single IV bolus.

---

### Days TargetFracBound ≥ 90%

| Dose | Interval above 90% | **Total duration** |
|---|---|---|
| **100 mcg/kg** | Day 0.05 → 0.50 | **~0.45 days (~10.8 hr)** |
| **1000 mcg/kg** | Day 0.05 → 14.36 | **~14.3 days** |
| **5000 mcg/kg** | Day 0.05 → 28.0 | **≥27.96 days (still above 90% at t = 28 d)** |

---

### Key observations

- **100 mcg/kg** barely clears 90% — peak TargetFracBound is only ~93.3% — and drops back within **half a day**. The dose is near-stoichiometric with the 10 nM target pool; drug is rapidly consumed by target binding and cleared.
- **1000 mcg/kg** provides robust target engagement, maintaining ≥90% suppression for **~14.3 days**, but drug concentrations eventually fall below the KD-determined threshold in the second half of the 28-day window.
- **5000 mcg/kg** sustains ≥90% target occupancy for the **entire 28-day observation window** (TargetFracBound = 97% at day 28), indicating drug concentrations remain well above the KD throughout, even after distribution and clearance.

The non-linear jump from 100 → 1000 → 5000 mcg/kg in duration (0.45 → 14.3 → >28 days) is a hallmark of TMDD: once the target is saturated the drug behaves more linearly, dramatically extending the duration of effective coverage.

**Figures:** sim_e288e5cd69.png

**Tool calls:** 2
  - `mcp__pkpd__get_model_defaults` args: `{"model": "tmdd"}`
  - `mcp__pkpd__simulate` args: `{"model": "tmdd", "runs": [{"label": "100 mcg/kg IV", "doses": [{"amount": 100, "amount_units": "mcg/kg", "species": "UnboundAbAmt"}], "params": {"KD": 0.5, "target_init": 10, "target_thalf": 2}}, {"label": "1000 mcg/kg IV", "doses": [{"amount": 1000, "amount_units": "mcg/kg", "species": "UnboundAbAmt"}], "params": {"KD": 0.5, "target_init": 10, "target_thalf": 2}}, {"label": "5000 mcg/kg IV", "do`

---

## TMDD-03 — Infusion vs bolus (two_compartment_tmdd)  [PASS]
*1 simulate call(s), 2 run(s) total, 1 figure(s)* — cost $0.0449  time 35.4s

**Prompt:** Compare giving 2000 mcg/kg of the TMDD-model antibody as an instant IV bolus versus as a 4-hour infusion (target_init=5 nM, KD=1 nM). Does the route change peak free antibody concentration much?

**Response:**

Let me first grab the TMDD model defaults to confirm parameter names and units, then run both simulations in parallel.
Time unit is **days**, so a 4-hour infusion = 4/24 ≈ 0.1667 days. Now running both scenarios together:
Here's the comparison (figure: **sim_8ac35a61a5.png**):

| Metric | IV Bolus | IV Infusion (4 hr) | Difference |
|---|---|---|---|
| **UnboundAbConc Cmax** | **50.0 mcg/mL** | **47.7 mcg/mL** | −4.6% |
| Tmax (UnboundAbConc) | 0 days | 0.17 days (= 4 hr) | — |
| AUC₀₋₂₈ (UnboundAbConc) | 263.7 mcg·day/mL | 263.3 mcg·day/mL | ~0% |
| TargetFracBound Cmax | 0.997 | 0.997 | negligible |
| **Time >90% target bound** | **13.54 days** | **13.60 days** | +0.06 days |
| Conc at day 28 | 1.45 mcg/mL | 1.47 mcg/mL | ~1% |

**Bottom line: No, the route barely matters here.** At 2000 mcg/kg with this high a dose relative to target capacity (target_init = 5 nM, KD = 1 nM), the system is far into saturation regardless of whether the drug arrives instantaneously or over 4 hours. The bolus Cmax is only ~5% higher, AUC is essentially identical, and both routes maintain >90% target occupancy for the same ~13.5–13.6 days. The 4-hour infusion "smears out" the peak slightly but has no meaningful pharmacodynamic consequence at this dose level.

**Figures:** sim_8ac35a61a5.png

**Tool calls:** 2
  - `mcp__pkpd__get_model_defaults` args: `{"model": "tmdd"}`
  - `mcp__pkpd__simulate` args: `{"model": "tmdd", "t_end": 28, "dt_eval": 0.05, "species_to_report": ["UnboundAbConc", "TargetFracBound"], "ylog": true, "runs": [{"label": "IV bolus (instant)", "doses": [{"amount": 2000, "amount_units": "mcg/kg", "species": "UnboundAbAmt", "kind": "bolus", "time": 0}], "params": {"target_init": 5, "KD": 1}}, {"label": "IV infusion (4 hr)", "doses": [{"amount": 2000, "amount_units": "mcg/kg", "sp`

---

## TMDD-04 — Repeated Q4W dosing (two_compartment_tmdd)  [PASS]
*1 simulate call(s), 1 run(s) total, 1 figure(s)* — cost $0.0505  time 41.0s

**Prompt:** Simulate 1000 mcg/kg of the TMDD model dosed once every 4 weeks for 3 doses (target_init=8 nM, target_thalf=4 days, KD=0.2 nM). Track target fraction bound over 84 days -- does target suppression fully recover between doses?

**Response:**

Let me grab the TMDD model defaults first to confirm parameter names, then run the simulation.
All parameter names match. Now running the full simulation with thresholds to precisely answer the recovery question.
**Short answer: No — target suppression does not recover between doses.** It is sustained essentially throughout the entire 84-day period.

---

### Key numbers (run: 1000 mcg/kg Q4W × 3, IV)

| Metric | Value |
|---|---|
| Peak TargetFracBound (Cmax) | **99.9%** at day ~0.1 (near-instant saturation after dose 1) |
| TargetFracBound at day 84 | **95.9%** (still deeply suppressed at end of sim) |
| Time above 90% suppression | **~83.9 days** out of 84 (i.e., from day 0.09 → 84) |
| Time above 50% suppression | **~83.95 days** out of 84 |
| Time below 10% suppression | **Only 0.01 days** (essentially the instant before drug arrives) |
| FreeTarget at day 84 | 0.33 nM (vs. 8 nM baseline — ~96% depleted) |
| UnboundAbConc Cmax | 25.9 mcg/mL at day 56 (accumulation visible after dose 3) |

---

### Interpretation

With **KD = 0.2 nM** (high affinity), **target_init = 8 nM**, and **target_thalf = 4 days**, the drug binds target so tightly and the drug's PK is long enough that trough concentrations before each Q4W re-dose still vastly exceed the KD. The target is essentially fully occupied from ~2 hours post-dose 1 and **never meaningfully recovers** — TargetFracBound stays above 90% for all but the first ~2 hours of the 84-day simulation. Drug accumulation across the 3 doses (note Cmax increases to 25.9 mcg/mL by dose 3) further entrenches this sustained suppression.

See figure **`sim_df53940326.png`** for the concentration + TargetFracBound + FreeTarget traces over 84 days.

**Figures:** sim_df53940326.png

**Tool calls:** 2
  - `mcp__pkpd__get_model_defaults` args: `{"model": "tmdd"}`
  - `mcp__pkpd__simulate` args: `{"model": "tmdd", "t_end": 84, "dt_eval": 0.1, "runs": [{"label": "1000 mcg/kg Q4W \u00d7 3", "doses": [{"amount": 1000, "amount_units": "mcg/kg", "species": "UnboundAbAmt", "time": 0, "n": 3, "interval": 28}], "params": {"target_init": 8, "target_thalf": 4, "KD": 0.2}}], "species_to_report": ["UnboundAbConc", "TargetFracBound", "FreeTarget"], "thresholds": [{"species": "TargetFracBound", "compara`

---

## TMDD-05 — Complex clearance factor sensitivity (two_compartment_tmdd)  [PASS]
*2 simulate call(s), 4 run(s) total, 1 figure(s)* — cost $0.0727  time 55.5s

**Prompt:** Using the TMDD model at a fixed 1000 mcg/kg dose (target_init=10 nM), compare complCLfactor=1 (complex cleared same as free drug) vs complCLfactor=10 (complex cleared 10x faster). How does this change total antibody concentration over time?

**Response:**

Let me first check the TMDD model defaults to confirm parameter names and units before running.
Good — `complCLfactor` and `target_init` are confirmed. Now I'll run both scenarios, reporting unbound Ab, complex, and total Ab concentrations over 28 days.
Here are the results (figure: **sim_d18dcd8bb4.png**).

---

### Key Numbers — 1000 mcg/kg IV, target_init = 10 nM

| Metric | complCLfactor = 1 | complCLfactor = 10 | Change |
|---|---|---|---|
| **TotalAbConc Cmax** | 25.0 mcg/mL | 25.0 mcg/mL | — |
| **TotalAbConc AUC₀₋₂₈** | 187.4 mcg·day/mL | 82.5 mcg·day/mL | **−56%** |
| **TotalAbConc at day 28** | 1.505 mcg/mL | 0.011 mcg/mL | **~135× lower** |
| **UnboundAbConc AUC₀₋₂₈** | 71.2 mcg·day/mL | 69.5 mcg·day/mL | −2% (similar) |
| **UnboundAbConc at day 28** | 0.0152 mcg/mL | 0.000115 mcg/mL | ~132× lower |
| **TargetFracBound Cmax** | ~99.9% | ~99.9% | — |
| **TargetFracBound at day 28** | 2.1% | 1.7% | Similar |

---

### Interpretation

**Cmax is identical** — since this is a single IV bolus, the drug is in plasma before any target binding occurs, so the initial distribution is unaffected.

**The divergence happens entirely through the complex.** Notice that:
- *Unbound* Ab AUC is nearly the same in both scenarios (~71 vs ~70 mcg·day/mL) — free drug behaves almost identically while it's free.
- *Total* Ab AUC drops by 56% because the drug-target complex is cleared 10× faster in the second scenario. The complex acts as an accelerated drug sink.

**Terminal phase is dramatically different:** at day 28, total Ab is ~135-fold lower with fast complex clearance. This is the hallmark of TMDD: when the complex is rapidly degraded, the target pool acts as a high-capacity elimination pathway, shortening the effective PK terminal half-life.

**Target engagement is virtually unchanged** (~99.9% bound at Cmax, ~2% at day 28 in both cases) — the kinetics of initial binding are fast relative to clearance, so both scenarios suppress target equally early; the faster drug elimination just means the drug leaves the system sooner.

**Figures:** sim_d18dcd8bb4.png

**Tool calls:** 3
  - `mcp__pkpd__get_model_defaults` args: `{"model": "tmdd"}`
  - `mcp__pkpd__simulate` args: `{"model": "tmdd", "t_end": 28, "dt_eval": 0.1, "ylog": true, "species_to_report": ["UnboundAbConc", "ComplexConc", "TotalAbConc"], "runs": [{"label": "complCLfactor=1 (baseline)", "doses": [{"amount": 1000, "amount_units": "mcg/kg", "species": "UnboundAbAmt", "kind": "bolus", "time": 0}], "params": {"target_init": 10, "complCLfactor": 1}}, {"label": "complCLfactor=10 (fast complex CL)", "doses": [`
  - `mcp__pkpd__simulate` args: `{"model": "tmdd", "t_end": 28, "dt_eval": 0.1, "ylog": true, "species_to_report": ["UnboundAbConc", "TotalAbConc", "FreeTarget", "TargetFracBound"], "runs": [{"label": "complCLfactor=1 (baseline)", "doses": [{"amount": 1000, "amount_units": "mcg/kg", "species": "UnboundAbAmt", "kind": "bolus", "time": 0}], "params": {"target_init": 10, "complCLfactor": 1}}, {"label": "complCLfactor=10 (fast comple`

---

## IDR-01 — Compare all four IDR turnover model variants (indirect_response)  [PASS]
*1 simulate call(s), 4 run(s) total, 1 figure(s)* — cost $0.0985  time 79.3s

**Prompt:** Using the #indirect-response model, give a 5 mg/kg IV dose and compare the response curve for all four turnover model variants (SimNo 1 through 4) with IC50=EC50=20 mcg/mL and Emax=1.5. Which ones rise and which fall relative to baseline?

**Response:**

Let me first check the model defaults to get the exact parameter names and units before running the simulations.
Good — I have all the parameter names. Now I'll run all four SimNo variants simultaneously with the specified settings. Each run uses SimNo 1–4, and R1–R4 are the corresponding response state variables for each turnover model.
The simulation reveals something elegant: the model integrates **all four R ODEs simultaneously** regardless of which SimNo is set — so all four runs are identical (same PK, same parameters), and the four response variables each independently demonstrate their own turnover mechanism. Here's the full picture from figure **`sim_41442bcb4d.png`**:

---

### PK (shared across all runs)
- **C₀** = 125 mcg/mL (5,000 mcg/kg ÷ V1=40 mL/kg), well above IC50/EC50=20 mcg/mL → near-maximal effect from the outset
- **CentralConc at day 14** = 22 mcg/mL — still slightly above threshold, so responses haven't fully recovered by the end of the window

---

### Response directions (baseline = 1.0 for all)

| Species | SimNo | Mechanism | Direction | Peak / Nadir | Time of extremum |
|---------|-------|-----------|-----------|-------------|------------------|
| **R1** | 1 | **Inhibit Rᵢₙ** (production) | ⬇️ **FALLS** | nadir ~0.46 | still declining at day 14 |
| **R2** | 2 | **Inhibit Rₒᵤₜ** (elimination) | ⬆️ **RISES** | peak ~2.97 | Tmax = day 5.25 |
| **R3** | 3 | **Stimulate Rᵢₙ** (production) | ⬆️ **RISES** | peak ~2.09 | Tmax = day 3.1 |
| **R4** | 4 | **Stimulate Rₒᵤₜ** (elimination) | ⬇️ **FALLS** | nadir ~0.56 | still declining at day 14 |

---

### Mechanistic interpretation

The pattern follows classical IDR pharmacology perfectly:
- **Inhibit production (R1)** or **stimulate elimination (R4)** → the response pool is *depleted* → both **fall** below baseline. R4 falls less steeply than R1 because stimulating elimination is rate-limited by how fast the response degrades, while inhibiting production cuts off the source entirely.
- **Inhibit elimination (R2)** or **stimulate production (R3)** → the response pool *accumulates* → both **rise** above baseline. R2 peaks later (day 5.25) and higher (×2.97) than R3 (day 3.1, ×2.09) because blocking degradation causes progressive accumulation until drug wanes, while stimulating production adds on top of ongoing turnover.

Notably, responses for R1 and R4 are still suppressed at day 14 because CentralConc (~22 mcg/mL) remains near the IC50/EC50 (20 mcg/mL), sustaining residual drug effect — you'd need to extend the simulation to ~21+ days to see full recovery.

**Figures:** sim_41442bcb4d.png

**Tool calls:** 2
  - `mcp__pkpd__get_model_defaults` args: `{"model": "indirect response"}`
  - `mcp__pkpd__simulate` args: `{"model": "indirect response", "t_end": 14, "dt_eval": 0.05, "runs": [{"label": "SimNo 1 \u2013 Inhibit Rin", "doses": [{"amount": 5, "amount_units": "mg/kg", "species": "CentralAmt"}], "params": {"SimNo": 1, "IC50": 20, "EC50": 20, "Emax": 1.5}}, {"label": "SimNo 2 \u2013 Inhibit Rout", "doses": [{"amount": 5, "amount_units": "mg/kg", "species": "CentralAmt"}], "params": {"SimNo": 2, "IC50": 20, `

---

## IDR-02 — Pyridostigmine-like inhibition-of-loss example (indirect_response)  [PASS]
*1 simulate call(s), 1 run(s) total, 1 figure(s)* — cost $0.0515  time 40.1s

**Prompt:** Model a 5 mg IV dose of a cholinesterase inhibitor in a 70 kg patient using the indirect response model, model variant 2 (inhibition of loss), with IC50=0.05 mcg/mL. Plot drug concentration and response over 10 hours (use days as your time unit, so 10 hours = 0.4167 days).

**Response:**

Let me first check the indirect response model's default parameters to make sure I use the right names and units.
Got all the details. Now I'll run the simulation:
- **Dose:** 5 mg ÷ 70 kg = **0.07143 mg/kg** IV
- **SimNo = 2** (inhibition of loss: drug inhibits the `kout` degradation term)
- **IC50 = 0.05 mcg/mL**
- **t_end = 0.4167 days** (10 hours)
- Reporting `CentralConc` (drug concentration) and `R2` (the response for model 2)
Here are the results, plotted in **`sim_957f0d3a08.png`**:

---

### Key Numbers

| Observable | Value | Notes |
|---|---|---|
| **CentralConc Cmax** | **1.786 mcg/mL** | At t = 0 (instantaneous IV bolus) |
| **CentralConc at 10 h** | **1.536 mcg/mL** | Still declining slowly |
| **CentralConc AUC₀₋₁₀ₕ** | **0.690 mcg/mL·day** | |
| **R2 at t = 0** | ~1.000 (baseline) | kin/kout = 1.0 at equilibrium |
| **R2 at 10 h (Cmax)** | **1.402** | Still rising at end of window |
| **R2 AUC₀₋₁₀ₕ** | **0.501 (unitless·day)** | |

---

### Interpretation

- **Drug (CentralConc):** After an IV bolus of 5 mg (71.4 mcg/kg), the drug concentration peaks immediately at **~1.79 mcg/mL** — **35× above the IC50 of 0.05 mcg/mL** — and decays slowly to ~1.54 mcg/mL by 10 hours. Because CL = 5 mL/day/kg, the half-life is long relative to the 10-hour window, so most of the dose is still on board.

- **Response R2 (Inhibition of Loss, SimNo = 2):** In this turnover model variant, the drug *inhibits the kout (degradation) term*, so the response biomarker **accumulates above baseline**. Starting at its natural equilibrium of 1.0, R2 climbs to **~1.40 by 10 hours** and is still ascending — reflecting that with drug concentrations far exceeding IC50, loss of the response is nearly fully suppressed and the response continues to build. A longer simulation window would be needed to see R2 reach its new plateau or return to baseline after drug clearance.

**Figures:** sim_957f0d3a08.png

**Tool calls:** 2
  - `mcp__pkpd__get_model_defaults` args: `{"model": "indirect_response"}`
  - `mcp__pkpd__simulate` args: `{"model": "indirect_response", "runs": [{"label": "5 mg IV (70 kg), SimNo=2, IC50=0.05", "doses": [{"amount": 0.071429, "amount_units": "mg/kg", "species": "CentralAmt", "kind": "bolus", "time": 0}], "params": {"SimNo": 2, "IC50": 0.05}}], "t_end": 0.4167, "species_to_report": ["CentralConc", "R2"], "dt_eval": 0.001, "make_plot": true, "ylog": false}`

---

## IDR-03 — Dose-response of inhibition potency (indirect_response)  [PASS]
*1 simulate call(s), 3 run(s) total, 1 figure(s)* — cost $0.1978  time 171.1s

**Prompt:** For the indirect response model (SimNo=1, inhibition of production), compare 1, 5, and 20 mg/kg IV doses with IC50=10 mcg/mL over 10 days. How does the maximum percent suppression of response change with dose?

**Response:**

Let me first check the indirect response model defaults so I have correct parameter names and units before running the simulation.
Good — now I have the parameter names. For SimNo=1 the relevant response is **R1** (baseline = kin/kout = 1.0). I'll run all three doses simultaneously, report R1 (the response) and CentralConc (the drug), and use thresholds to bracket the **minimum R1** (= maximum suppression) for each dose.
Here are the results for SimNo=1 (inhibition of production), IC50=10 mcg/mL, over 10 days. See figure **sim_f898625ab2.png**.

---

## Key Numbers

| Run | PK Cmax (mcg/mL) | Conc at Day 10 (mcg/mL) | R1 at Day 10 | Suppression at Day 10 |
|---|---|---|---|---|
| **1 mg/kg** | 25.0 | 5.5 | 0.629 | 37% |
| **5 mg/kg** | 125.0 | 27.6 | 0.254 | 75% |
| **20 mg/kg** | 500.0 | 110.5 | 0.078 | 92% |

---

## Maximum Suppression (bracketed by threshold crossings)

The threshold analysis pinpoints how deep R1 is driven during the simulation (baseline R1 = 1.0, so % suppression = (1 − R1) × 100%):

| Run | Goes below 0.5? | Goes below 0.3? | Goes below 0.1? | Max Suppression |
|---|---|---|---|---|
| **1 mg/kg** | ✅ Days 1.49–4.35 | ❌ Never | ❌ Never | **50–70%** |
| **5 mg/kg** | ✅ Day 0.79 → Day 10 | ✅ Day 1.50 → Day 10 | ❌ Never | **70–90%** |
| **20 mg/kg** | ✅ Day 0.72 → Day 10 | ✅ Day 1.27 → Day 10 | ✅ Day 2.70 → Day 10 | **>90%** |

---

## Interpretation

Three dose-dependent dynamics stand out:

1. **Increasing maximum suppression with dose:** The 1 mg/kg dose drives R1 down by ~50–70%; 5 mg/kg pushes it to ~70–90%; and 20 mg/kg (Cmax = 500 mcg/mL, 50× IC50) achieves >90% suppression — classic saturable inhibition (Emax = 1) where each 5-fold dose increment squeezes proportionally less additional suppression as the curve flattens.

2. **Slow PK → prolonged suppression:** Drug terminal half-life in this 2-compartment system is ~5–6 days, so concentrations remain *above* IC50 at day 10 for all three doses (5.5, 27.6, and 110 mcg/mL vs. IC50 = 10 mcg/mL). This is why R1 has **not recovered to baseline by day 10** for any dose — suppression is still ongoing.

3. **1 mg/kg shows a transient nadir then recovery** (R1 dips below 0.5 only from day 1.5 to 4.4, then climbs back), while the 5 and 20 mg/kg doses sustain R1 below 0.3 and 0.1, respectively, through the entire 10-day window. Extending the simulation to 21+ days would be needed to see full recovery for the higher doses.

**Figures:** sim_f898625ab2.png

**Tool calls:** 2
  - `mcp__pkpd__get_model_defaults` args: `{"model": "indirect_response"}`
  - `mcp__pkpd__simulate` args: `{"model": "indirect_response", "runs": [{"label": "1 mg/kg", "doses": [{"amount": 1, "amount_units": "mg/kg", "species": "CentralAmt"}], "params": {"SimNo": 1, "IC50": 10, "Emax": 1}}, {"label": "5 mg/kg", "doses": [{"amount": 5, "amount_units": "mg/kg", "species": "CentralAmt"}], "params": {"SimNo": 1, "IC50": 10, "Emax": 1}}, {"label": "20 mg/kg", "doses": [{"amount": 20, "amount_units": "mg/kg"`

---

## IDR-04 — Emax/EC50 sensitivity for stimulation model (indirect_response)  [PASS]
*1 simulate call(s), 2 run(s) total, 1 figure(s)* — cost $0.0351  time 26.2s

**Prompt:** Using indirect response model variant 3 (stimulation of production) at a fixed 5 mg/kg IV dose, compare Emax=1 vs Emax=4 (EC50=5 mcg/mL both). How much higher does the peak response get with the larger Emax?

**Response:**

Let me grab the model defaults first to confirm exact parameter names, then run both variants.
Good — parameter names confirmed. Now running both variants simultaneously:
Here are the results (figure: **sim_2d0eb66166.png**), both runs at 5 mg/kg IV, SimNo=3 (stimulation of production), EC50=5 mcg/mL:

| Run | R3 Peak (Cmax) | Tmax | R3 at t=28 d |
|---|---|---|---|
| Emax = 1 | **1.90** (unitless) | 4.3 days | 1.68 |
| Emax = 4 | **4.59** (unitless) | 4.3 days | 3.73 |

**Key takeaways:**

- The **absolute peak rises by +2.70 units** (4.59 vs. 1.90), a **~2.4× higher Cmax** in raw terms.
- Relative to the R3 baseline of 1.0 (kin/kout at steady state), the **above-baseline excursion** goes from **+0.90 → +3.59 units — exactly a 4× increase**, which matches the 4-fold difference in Emax. This is expected: in a stimulation-of-production IDR model, the maximum possible fold-stimulation of production is (1 + Emax), so the peak effect scales proportionally with Emax when drug concentrations are well above EC50.
- Tmax is identical at **4.3 days** in both cases — Emax shifts the magnitude of the peak but not its timing.

**Figures:** sim_2d0eb66166.png

**Tool calls:** 2
  - `mcp__pkpd__get_model_defaults` args: `{"model": "indirect_response"}`
  - `mcp__pkpd__simulate` args: `{"model": "indirect_response", "runs": [{"label": "Emax=1", "doses": [{"amount": 5, "amount_units": "mg/kg", "species": "CentralAmt"}], "params": {"SimNo": 3, "Emax": 1, "EC50": 5}}, {"label": "Emax=4", "doses": [{"amount": 5, "amount_units": "mg/kg", "species": "CentralAmt"}], "params": {"SimNo": 3, "Emax": 4, "EC50": 5}}], "t_end": 28, "species_to_report": ["CentralConc", "R3"], "ylog": false}`

---

## IDR-05 — Fast vs slow turnover (kout) comparison (indirect_response)  [PASS]
*1 simulate call(s), 2 run(s) total, 1 figure(s)* — cost $0.0692  time 64.3s

**Prompt:** For the indirect response model, compare a fast-turnover response system (kin=2, kout=2) to a slow-turnover one (kin=0.2, kout=0.2) using model variant 2 at a 5 mg/kg IV dose. Which one shows a more delayed, blunted response?

**Response:**

Let me first check the indirect response model defaults to confirm parameter names, then run both variants simultaneously.
Parameter names confirmed. Now running both variants at once:
Here are the results for both variants at 5 mg/kg IV using IDR Model 2 (SimNo=2, which stimulates production of the response). See figure **sim_0aee015346.png**.

---

### PK (CentralConc) — identical for both runs ✓
Both receive the same dose so PK is the same:
- **Cmax:** 125.0 mcg/mL at t = 0 (IV bolus)
- **AUC₀₋₂₈:** 813.8 mcg/mL·day

---

### PD Response (R2)

| Scenario | Peak R2 (Cmax) | Time of Peak (Tmax) | R2 at Day 28 | AUC₀₋₂₈ |
|---|---|---|---|---|
| **Fast turnover** (kin=2, kout=2) | 19.17 | Day 17.5 | 14.88 | 415.2 |
| **Slow turnover** (kin=0.2, kout=0.2) | 5.55 | >Day 28 (still rising!) | 5.55 | 97.8 |

---

### Answer: The **slow-turnover system** is more delayed AND more blunted

Two clear signatures explain why:

1. **More blunted peak:** Slow-turnover R2 Cmax is only **5.55**, vs **19.17** for fast-turnover — a ~3.5× lower peak response despite identical drug exposure.

2. **More delayed:** The fast-turnover system peaks at **Day 17.5** and is already declining by Day 28. The slow-turnover system **hasn't even peaked yet at Day 28** (Tmax > 28 days), meaning the response is still accumulating long after the drug begins to clear.

This is a hallmark of slow-turnover (small kin, kout) systems: the natural production and elimination rates are so low that the response variable simply cannot move quickly, no matter how much the drug drives it. The fast-turnover system tracks the drug concentration more faithfully — rising and falling more rapidly — while the slow-turnover system acts like a heavy flywheel that barely gets moving, and takes much longer to respond.

**Figures:** sim_0aee015346.png

**Tool calls:** 2
  - `mcp__pkpd__get_model_defaults` args: `{"model": "indirect_response"}`
  - `mcp__pkpd__simulate` args: `{"model": "indirect_response", "runs": [{"label": "Fast turnover (kin=2, kout=2)", "doses": [{"amount": 5, "amount_units": "mg/kg", "species": "CentralAmt"}], "params": {"SimNo": 2, "kin": 2, "kout": 2}}, {"label": "Slow turnover (kin=0.2, kout=0.2)", "doses": [{"amount": 5, "amount_units": "mg/kg", "species": "CentralAmt"}], "params": {"SimNo": 2, "kin": 0.2, "kout": 0.2}}], "t_end": 28, "species`

---

## PBPK-01 — Dose escalation, nonlinear plasma PK (minpbpk)  [PASS]
*1 simulate call(s), 3 run(s) total, 1 figure(s)* — cost $0.0373  time 32.7s

**Prompt:** Using #minpbpk, simulate IV doses of 2.6, 130, and 1300 nmol over 28 days (672 hours). Plot plasma concentration on a log scale. Does the lowest dose clear disproportionately fast, consistent with target-mediated clearance?

**Response:**

Here are the results from **sim_fed377c051.png** — three IV dose levels of the minimal PBPK + tissue TMDD model simulated over 672 h.

---

**Summary (ConcCentral, plasma concentration):**

| Dose | Cmax (mcg/L) | AUC₀₋₆₇₂ (mcg·h/L) | Dose-normalized AUC | C at 672 h |
|------|-------------|---------------------|---------------------|------------|
| 2.6 nmol | 150 | 171 | **65.8** | ~5 × 10⁻⁵ (essentially zero) |
| 130 nmol | 7,500 | 143,704 | **1,105** | 0.052 |
| 1,300 nmol | 75,000 | 2,459,173 | **1,892** | 1.73 |

---

**Yes — disproportionately fast clearance at the lowest dose is unmistakable, and it's a textbook TMDD signature:**

- **Dose-normalized AUC** jumps ~17× going from 2.6 → 130 nmol (a 50× dose increase), and another ~1.7× from 130 → 1,300 nmol. If clearance were purely linear, all three values would be identical.
- At **2.6 nmol**, the drug is essentially fully eliminated by day 28 (C₆₇₂ ≈ 5 × 10⁻⁵), whereas at **1,300 nmol** a substantial fraction remains (~1.73 mcg/L).
- The **Cmax is perfectly dose-proportional** (all three normalize to the same value, 57.7 per nmol) — confirming the nonlinearity is entirely in clearance, not distribution volume.

**Mechanistic interpretation:** At 2.6 nmol the dose is sub-saturating for the tissue targets (tight and leaky compartment TMDD). The saturable target-mediated route dominates clearance, burning through drug quickly. At 1,300 nmol, targets are overwhelmed and the slower, linear (non-specific) clearance pathway takes over — AUC scales much closer to linearly with dose. This is the classic "concave upward" dose-exposure nonlinearity driven by TMDD.

**Figures:** sim_fed377c051.png

**Tool calls:** 1
  - `mcp__pkpd__simulate` args: `{"model": "minpbpk", "runs": [{"label": "2.6 nmol", "doses": [{"amount": 2.6, "amount_units": "nmol", "species": "AmtCentral"}]}, {"label": "130 nmol", "doses": [{"amount": 130, "amount_units": "nmol", "species": "AmtCentral"}]}, {"label": "1300 nmol", "doses": [{"amount": 1300, "amount_units": "nmol", "species": "AmtCentral"}]}], "t_end": 672, "dt_eval": 1, "species_to_report": ["ConcCentral"], "`

---

## PBPK-02 — Tissue target expression comparison (minpbpk)  [PASS]
*1 simulate call(s), 2 run(s) total, 1 figure(s)* — cost $0.0689  time 59.6s

**Prompt:** In the minPBPK model at a fixed 130 nmol IV dose, compare low tight-tissue target synthesis (ksyn_tight=0) to high tight-tissue target synthesis (ksyn_tight=0.05 nM/hour, with TargetTight starting at 5 nM instead of 0). How does tissue antibody concentration differ?

**Response:**

Let me first check the minPBPK model defaults to confirm exact parameter names and units before running the comparison.
Good — I have everything I need. Key confirmed details:
- `ksyn_tight` defaults to `0.0 nM/hour`, `TightTarget0` (initial TargetTight) defaults to `0.0 nM`
- Time units are **hours**; dose is **absolute mcg** (130 nmol × MWab 150 mcg/nmol = 19,500 mcg, handled automatically via `amount_units: "nmol"`)

Running the two-scenario comparison now:
Here are the results from `sim_7f81a2e36c.png`. The contrast is striking — the tight-tissue target dramatically reshapes local antibody PK.

---

## Key Numbers: Tight-Tissue Antibody Concentration (ConcTight)

| Metric | Low ksyn_tight (=0, T₀=0 nM) | High ksyn_tight (=0.05, T₀=5 nM) | Ratio |
|---|---|---|---|
| **Cmax** | 30.5 mcg/L @ t=60 h | 12.5 mcg/L @ t=15 h | **2.4× lower** |
| **Tmax** | 60 h | 15 h | peaks 45 h earlier |
| **Terminal (t=672 h)** | 3.04 mcg/L | ~0.000003 mcg/L | **~1,000,000× lower** |
| **AUC₀₋₆₇₂** | 9,077 mcg·h/L | 397 mcg·h/L | **~23× lower** |

## Other Compartments

- **ConcCentral (plasma):** Nearly identical across both scenarios — Cmax 7,500 mcg/L in both; AUC ~143,700 vs ~143,270 (<0.3% difference). The tight-tissue sink barely affects systemic PK.
- **ConcLeaky:** Also essentially identical (~476 mcg/L Cmax, ~56,000 mcg·h/L AUC in both), as expected since ksyn_leaky=0 in both runs.
- **TargetTight (high scenario):** Recovers to ~5.0 nM steady state (= ksyn_tight/kdeg_tight = 0.05/0.01) by t=672 h, confirming sustained target regeneration.
- **ComplexTight (high scenario):** Peaks transiently at 0.113 nM at t=42 h, then collapses — the antibody that entered was bound and internalized (kint=0.03/h), eliminating it from the compartment.

---

## Mechanistic Interpretation

The tight tissue has an extremely high vascular reflection coefficient (`sig_tight = 0.945`), so antibody penetration is already highly restricted by convection. When you add a **sustained target pool** (ksyn_tight=0.05, T₀=5 nM → SS target ≈ 5 nM ≫ KD=0.01 nM), the small fraction of antibody that does enter is immediately sequestered by high-affinity binding and then internalized. This **TMDD sink effect** collapses the free ConcTight by >6 orders of magnitude at terminal time and cuts AUC ~23-fold — without meaningfully altering plasma or leaky-tissue exposure. This is a classic "peripheral antigen sink" scenario where tissue-level TMDD is nearly invisible systemically but profoundly local in impact.

**Figures:** sim_7f81a2e36c.png

**Tool calls:** 2
  - `mcp__pkpd__get_model_defaults` args: `{"model": "minpbpk"}`
  - `mcp__pkpd__simulate` args: `{"model": "minpbpk", "t_end": 672, "dt_eval": 1, "runs": [{"label": "Low ksyn_tight (ksyn_tight=0, TightTarget0=0 nM)", "doses": [{"amount": 130, "amount_units": "nmol", "species": "AmtCentral", "time": 0}], "params": {"ksyn_tight": 0, "TightTarget0": 0}}, {"label": "High ksyn_tight (ksyn_tight=0.05, TightTarget0=5 nM)", "doses": [{"amount": 130, "amount_units": "nmol", "species": "AmtCentral", "t`

---

## PBPK-03 — Affinity (KD) comparison (minpbpk)  [PASS]
*1 simulate call(s), 2 run(s) total, 1 figure(s)* — cost $0.0634  time 55.3s

**Prompt:** For the minPBPK model at 130 nmol IV, compare KD=0.01 nM (high affinity, the default) to KD=1 nM (lower affinity). Plot plasma concentration over 28 days and explain which one clears faster and why.

**Response:**

Let me grab the model defaults first to confirm parameter names and units, then run both simulations.
Good. Time unit is hours (CLp is L/hour), so 28 days = 672 hours. Now running both variants:
Here are the results for **sim_7b980f36f4.png**.

---

## Key Numbers (130 nmol IV, over 672 hours / 28 days)

| Metric | KD = 0.01 nM (high affinity) | KD = 1 nM (lower affinity) |
|---|---|---|
| **Cmax (ConcCentral)** | 7,500 mcg/L | 7,500 mcg/L |
| **Terminal conc. at day 28** | **0.052 mcg/L** | **0.300 mcg/L** |
| **AUC₀₋₂₈d** | 143,704 mcg·h/L | 157,274 mcg·h/L |
| **ComplexCentral AUC** | 804 nM·h | 722 nM·h |

Both runs share the same Cmax (same IV dose, same plasma volume), but diverge significantly in terminal concentration and AUC.

---

## Which Clears Faster, and Why?

**The high-affinity drug (KD = 0.01 nM) clears faster** — its terminal plasma concentration at day 28 is ~6× lower (0.052 vs. 0.300 mcg/L) and its AUC is ~9% smaller.

This is the classic **TMDD sink effect**:

1. **Tighter binding → more complex formed.** With KD = 0.01 nM, the antibody binds the central target much more avidly, driving higher drug–target complex levels (ComplexCentral AUC: 804 vs. 722 nM·h).
2. **Complex is internalized and degraded.** The complex is consumed at rate `kint = 0.03 /hr`. This receptor-mediated internalization acts as a **second elimination pathway** on top of plasma clearance (CLp = 0.07 L/hr).
3. **Lower affinity = less sink.** At KD = 1 nM (100× weaker), less complex forms, the TMDD-mediated pathway contributes less, and drug elimination relies more on the slower plasma clearance alone — so the drug lingers longer.

In short, **high target affinity is a double-edged sword in TMDD**: it improves pharmacological potency but also accelerates drug loss through target-mediated internalization. This is why antibody engineers sometimes deliberately tune affinity to avoid over-rapid TMDD clearance.

**Figures:** sim_7b980f36f4.png

**Tool calls:** 2
  - `mcp__pkpd__get_model_defaults` args: `{"model": "minpbpk"}`
  - `mcp__pkpd__simulate` args: `{"model": "minpbpk", "t_end": 672, "dt_eval": 1, "runs": [{"label": "KD = 0.01 nM (high affinity, default)", "doses": [{"amount": 130, "amount_units": "nmol", "species": "AmtCentral"}], "params": {"KD": 0.01}}, {"label": "KD = 1 nM (lower affinity)", "doses": [{"amount": 130, "amount_units": "nmol", "species": "AmtCentral"}], "params": {"KD": 1}}], "species_to_report": ["ConcCentral", "ComplexCent`

---

## PBPK-04 — Repeated dosing, trough tracking (minpbpk)  [PASS]
*4 simulate call(s), 4 run(s) total, 1 figure(s)* — cost $0.1240  time 99.9s

**Prompt:** Simulate the minPBPK model with 130 nmol IV dosed once weekly for 4 doses (672 hours total). Plot plasma concentration and tell me the trough (pre-dose) concentration just before each subsequent dose.

**Response:**

I'll kick off the full profile simulation and three trough-specific runs (ending just before each subsequent dose) all at once — the trough runs' terminal values give me the pre-dose concentrations exactly.
Here are the results for **130 nmol IV Q1W ×4 (minPBPK model)**. See the plot in **`sim_7bcd88ee36.png`**.

---

### Pre-dose Trough Concentrations (ConcCentral, mcg/L)

| Event | Time (h) | ConcCentral Trough |
|---|---|---|
| Before Dose 2 | ~168 h | **14.1 mcg/L** |
| Before Dose 3 | ~336 h | **28.0 mcg/L** |
| Before Dose 4 | ~504 h | **34.5 mcg/L** |

*(Each terminal value is read at t ≈ 167.9, 335.9, and 503.9 h — i.e., the instant before the next bolus.)*

---

### Overall Profile Summary

| Metric | Value |
|---|---|
| Cmax (peak, after dose 4) | **7,534 mcg/L** at t = 504 h |
| Final concentration (t = 672 h) | **37.0 mcg/L** |
| AUC₀₋₆₇₂ | **707,896 mcg·h/L** |

---

### Interpretation

The troughs rise substantially with each dose (14 → 28 → 35 mcg/L), but the rate of increase is slowing — trough accumulation is ~2× from dose 2→3, but only ~1.2× from dose 3→4. This indicates the system is approaching pseudo-steady-state by week 4, with the final trough (~37 mcg/L at t = 672 h) very close to the pre-dose 4 level (~35 mcg/L), consistent with near-plateau accumulation by the 4th dosing interval.

**Figures:** sim_7bcd88ee36.png

**Tool calls:** 4
  - `mcp__pkpd__simulate` args: `{"model": "minpbpk", "runs": [{"label": "130 nmol Q1W x4", "doses": [{"species": "AmtCentral", "amount": 130, "amount_units": "nmol", "time": 0, "n": 4, "interval": 168}]}], "t_end": 672, "species_to_report": ["ConcCentral"], "dt_eval": 1, "ylog": true}`
  - `mcp__pkpd__simulate` args: `{"model": "minpbpk", "runs": [{"label": "Trough before dose 2", "doses": [{"species": "AmtCentral", "amount": 130, "amount_units": "nmol", "time": 0, "n": 1}]}], "t_end": 167.9, "species_to_report": ["ConcCentral"], "dt_eval": 1, "make_plot": false}`
  - `mcp__pkpd__simulate` args: `{"model": "minpbpk", "runs": [{"label": "Trough before dose 3", "doses": [{"species": "AmtCentral", "amount": 130, "amount_units": "nmol", "time": 0, "n": 2, "interval": 168}]}], "t_end": 335.9, "species_to_report": ["ConcCentral"], "dt_eval": 1, "make_plot": false}`
  - `mcp__pkpd__simulate` args: `{"model": "minpbpk", "runs": [{"label": "Trough before dose 4", "doses": [{"species": "AmtCentral", "amount": 130, "amount_units": "nmol", "time": 0, "n": 3, "interval": 168}]}], "t_end": 503.9, "species_to_report": ["ConcCentral"], "dt_eval": 1, "make_plot": false}`

---

## PBPK-05 — Species/allometric-style clearance comparison (minpbpk)  [PASS]
*1 simulate call(s), 2 run(s) total, 1 figure(s)* — cost $0.0895  time 71.1s

**Prompt:** Using the minPBPK model, give an illustrative comparison of a small-animal-like scenario (scale CLp and plasma volume down for a ~3 kg body size) versus the default human-like parameterization, both dosed at 130 nmol IV. Plot plasma concentration for both and note this is an illustrative scaling, not validated species data.

**Response:**

Let me first pull the minPBPK defaults so I know the exact parameter names and units before scaling.
Now I have everything I need. I'll apply standard allometric scaling (body weight ~70 kg → ~3 kg, ratio ≈ 0.0429): **volumes scale as BW¹·⁰**, **clearance and flows scale as BW⁰·⁷⁵** (factor ≈ 0.094). Molecular rate constants (kon, KD, kdeg, kint, ksyn) are body-size–independent and left unchanged.
Here are the key results from **sim_9bf42628ed.png** — both runs used 130 nmol IV (absolute, not per-kg), simulated over 672 hours (28 days).

---

### Allometric scaling applied (BW 70 kg → 3 kg, ratio = 0.0429)

| Parameter | Human-like (default) | Small-animal-like (~3 kg) | Exponent |
|---|---|---|---|
| `CLp` | 0.070 L/h | 0.00659 L/h | BW^0.75 |
| `Vplasma` | 2.600 L | 0.1114 L | BW^1.0 |
| `Vleaky` | 4.368 L | 0.1872 L | BW^1.0 |
| `Vtight` | 8.112 L | 0.3477 L | BW^1.0 |
| `Vlymph` | 5.200 L | 0.2229 L | BW^1.0 |
| `L / L_leaky / L_tight` | 0.121 / 0.081 / 0.040 L/h | 0.01139 / 0.00763 / 0.00377 L/h | BW^0.75 |
| `kon, KD, kdeg, kint, ksyn` | *unchanged* | *unchanged* | — |

---

### Simulation summary (ConcCentral, mcg/L)

| Run | C₀ / Cmax | Terminal conc. (672 h) | AUC₀₋₆₇₂ (mcg·h/L) |
|---|---|---|---|
| Human-like (~70 kg) | **7,500 mcg/L** | 0.052 mcg/L | 143,700 |
| Small-animal-like (~3 kg) | **175,000 mcg/L** | 0.27 mcg/L | 2,847,700 |

---

### Interpretation

The **~23× higher Cmax** in the small-animal scenario is purely geometric — the same absolute 130 nmol dose distributes into ~23× less plasma volume (0.11 L vs. 2.6 L). Because volumes scale linearly (BW¹·⁰) while clearance scales more slowly (BW⁰·⁷⁵), the small-animal's apparent elimination rate constant (`CLp/Vplasma` ≈ 0.059 h⁻¹ vs. 0.027 h⁻¹) is about 2× faster — producing steeper terminal decay — yet the AUC remains ~20× higher throughout due to the compressed distribution space.

---

> ⚠️ **Illustrative scaling only.** These small-animal parameters are derived from simple allometric rules applied to the published human-like defaults. They are **not validated species-specific data** and should not be used in place of fitted PK parameters from actual animal studies.

**Figures:** sim_9bf42628ed.png

**Tool calls:** 2
  - `mcp__pkpd__get_model_defaults` args: `{"model": "minpbpk"}`
  - `mcp__pkpd__simulate` args: `{"model": "minpbpk", "t_end": 672, "dt_eval": 1, "species_to_report": ["ConcCentral"], "ylog": true, "runs": [{"label": "Human-like (~70 kg, default)", "doses": [{"amount": 130, "amount_units": "nmol", "species": "AmtCentral", "time": 0}]}, {"label": "Small-animal-like (~3 kg, allometric)", "doses": [{"amount": 130, "amount_units": "nmol", "species": "AmtCentral", "time": 0}], "params": {"CLp": 0.`

---
