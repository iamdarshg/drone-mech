# Round 60 — thermal + electrical closure at 2.7 kW/motor

**Question.** The owner's design point is **2700 W electrical per motor** (16.2 kW total) on
12S, six stages. Round 59 showed that point fails the ESC rating, the ESC thermal limit and
the winding/stator thermal limits. What single, physically buildable change closes the
thermal and electrical gates at 2.7 kW, and what honestly still fails?

Artifacts: `round60_thermal_electrical.py` → `round60_thermal_electrical.json`;
`test_round60_thermal_electrical.py` (76 checks, 20/20 mutants caught). **Read-only** on
every input; hashes in `provenance`.

**Headline.** The closure package **closes the hardware gates** — winding 141.6 °C,
stator 96.8 °C, ESC 91.6 °C, 70 A/phase ESC, 90.4 A copper — but **two things still fail and
neither is a hardware fix**:

1. **R-12 / R-13** (locked 50 A nominal / 60 A burst per stage): 2.7 kW on 12S draws
   **60.81 A nominal / 61.69 A at sag**, over R-12 by 10.81 A and R-13 by 1.69 A. This is a
   requirements conflict, not an ESC problem — the owner must revise the ceilings or accept
   2.7 kW as a dash exception.
2. **The pack is now the transient limit**: 60 °C at **35.4 s** (8.1 Ah) / **45.3 s**
   (9.16 Ah). 2.7 kW is a **burst**, not a cruise point.

---

## 1. The closure package

| gate | round-59 state (FAIL) | design change | round-60 result |
|---|---|---|---|
| ESC rating | 60 A/phase design/burst; 66.10 A nominal / 67.06 A sag | **re-gate to 70 A continuous/phase** (420 A channel-sum): same 6 × IPTC014N10NM5 TOLT FETs per channel, top-side TOLT spreader + **0.037 m² finned Al sink per ESC** (0.22 m² total) in the duct airstream | **PASS** — 67.06 A sag vs 70 A, 4.4 % margin |
| ESC copper | 65.1 A worst phase at 18 µm; short 1.0 A nom / 2.0 A sag | **plating 18 → 25 µm** (or −10 % current per via / +10 % joining vias) | **PASS** — 90.4 A worst phase, 34.8 % margin |
| ESC thermal | 157.2 °C vs 100 °C; r_esc 1.70 K/W | 0.037 m² sink/ESC, h_eff 300 W/m²K, TIM+spreader 0.04 K/W → **r_esc 0.7805 K/W** | **PASS** — 91.6 °C, Tj 96.4 °C vs 150 °C |
| winding | 181.6 °C vs 155 °C; r_sa 0.3152 K/W | **14-fin aluminium collar** on the 36 mm can (6 mm fins, 60 mm long, 1 mm thick) exposed in the duct airstream → **r_sa 0.1889 K/W** | **PASS** — 141.6 °C |
| stator | 137.0 °C vs 120 °C | same collar | **PASS** — 96.8 °C |
| hub / blade / airframe | 36.5 / 36.4 / 34.1 °C | unchanged (shaft-drive pod) | **PASS** — 36.1 / 36.0 / 34.0 °C |
| pack C-rate | 45.7 C at 8.1 Ah, over 45 C continuous | **9.16 Ah** (or keep 8.1 Ah for burst only) | 8.1 Ah **FAIL** continuous (45.7 C); 9.16 Ah **PASS** (39.8 C) |
| transient | stator 32.0 s, pack 36.5 s | collar + sink + larger pack | **pack 35.4 s (8.1 Ah) / 45.3 s (9.16 Ah)** — first limit |

**The package in one sentence.** Keep the 36 mm motor can and the rev_b TOLT FETs; add a
finned aluminium collar to the can, add a top-side spreader with a real 0.037 m² finned sink
per ESC in the duct airstream, plate the power copper to 25 µm, re-gate the ESC to 70 A
continuous/phase, and (if 2.7 kW must be continuous) upsize the pack to 9.16 Ah.

### ESC thermal model (explicit, not invented)

```
r_esc = 6 x (1/(h_eff x A_sink) + theta_TIM+spreader)
      = 6 x (1/(300 x 0.037) + 0.04) = 6 x 0.1301 = 0.7805 K/W
T_esc = T_duct + q_esc x r_esc = 35.95 + 71.28 x 0.7805 = 91.6 C
T_j   = T_esc + R_thJC x P_fet = 91.6 + 0.4 x 12.0 = 96.4 C  (limit 150 C)
```
`h_eff = 300 W/m²K` is conservative against the flat-plate correlation at 164 m/s
(~450 W/m²K); the `drone-arm` ESC ceiling doc independently requires `θ_sink ≤ 0.205 K/W`
for 425 A at Tj 150 °C, i.e. **0.20 m² finned sink + forced air h ≥ 40** — this design's
0.22 m² total is in the same class and exceeds that basis.

### Motor collar model

Churchill–Bernstein crossflow at the measured duct velocity `Va = 164.34 m/s` gives
`h_can = 360 W/m²K`, `A_can = 0.00882 m²` → base `R = 0.3152 K/W` (reproduces round 59).
Adding 14 fins: `h_fin = 0.6 × h_can = 216 W/m²K`, fin efficiency
`η = tanh(mL)/(mL) = 0.975` with `m = sqrt(2h/(k t))`, `A_fin = 0.0101 m²`:

```
G = h_can A_can + h_fin A_fin η = 360 x 0.00882 + 216 x 0.0101 x 0.975 = 5.29 W/K
r_sa = 1/G = 0.1889 K/W   (threshold 0.2308 K/W for winding 155 C)
```

Note this is a **collar**, not a bigger can: the 36 mm can and 60 mm length stay, so the
pod stays 36 mm and the fan annulus is not further blocked. The fins add ~12 mm to the pod
OD (48 mm total) and sit in the duct airstream — the 81 mm pair still has room.

---

## 2. Numbers at 2700 W/motor

Loss per motor **395.28 W** (q_cu 81.45, q_iron 242.55, q_esc 71.28, q_pack 2456 W at
8.1 Ah sag). `T_duct = 35.95 °C`.

| node | baseline (round 59) | design (8.1 Ah) | design (9.16 Ah) | limit |
|---|---|---|---|---|
| winding | 181.85 | **141.6** | 140.2 | 155 |
| stator | 137.05 | **96.8** | 96.8 | 120 |
| ESC | 157.16 | **91.6** | 91.6 | 100 |
| hub | 36.55 | 36.1 | 36.1 | 120 |
| blade | 36.37 | 36.0 | 36.0 | 120 |
| airframe | 34.13 | 34.0 | 34.0 | 60 |
| **first transient limit** | stator 32.0 s | **pack 35.4 s** | **pack 45.3 s** | — |

Baseline reproduces round 59 exactly (ESC 157.16, stator 137.05, winding 181.85 at the loaded
8.1 Ah sag point; round 59 pinned 181.64 at its fixed 43.866 V — same physics).

**Thresholds at 2700 W** (bisection, `thermal_solver.find_threshold`):
`r_sa ≤ 0.2308 K/W` (winding 155 °C), `r_sa ≤ 0.2616 K/W` (stator 120 °C),
`r_esc ≤ 0.8981 K/W` (ESC 100 °C). The design sits at 0.1889 / 0.7805 — **18 % and 13 %
margin**, not a knife-edge.

### Electrical chain

| quantity | 8.1 Ah | 9.16 Ah |
|---|---|---|
| I_pack at 16.2 kW | 370.17 A | 364.52 A |
| V_term | 43.764 V | 44.442 V |
| bus/motor | 61.69 A | 60.75 A |
| phase/motor (÷0.92) | **67.06 A** | 66.04 A |
| C-rate | 45.7 C | 39.8 C |

At 44.4 V nominal: **60.81 A/stage**; ESC phase **66.10 A** vs 60 A rating (over 6.10 A,
+10.2 %) / **67.06 A** at sag (over 7.06 A, +11.8 %).

**R-12 / R-13 conflict.** Locked requirements cap **50 A nominal / 60 A burst per stage**.
2.7 kW on 12S is over R-12 by **10.81 A (21.6 %)** and over R-13 by **1.69 A (2.8 %)** at sag.
No ESC or cooling change can fix this — the current is set by 2700 W / 12S. Two honest exits,
both owner decisions:

1. **Revise R-12/R-13** via `tools/requirements-lock/accept.ps1` (e.g. 65 A nominal /
   70 A burst).
2. **Size the sustained point inside R-13**: 60 A/stage on the loaded model is
   **2636.7 W/motor** (2664 W at the 44.4 V convention). At that point the design gives
   winding **137.7 °C**, stator 95.3 °C, ESC 90.3 °C, phase 65.2 A (fits 70 A with 3.1 A
   margin), pack 60 °C at 37.4 s (8.1 Ah) / 47.8 s (9.16 Ah). R-12 (50 A) is still over by
   10.0 A. C1 at 81 mm/eta 0.90 still clears at 2636.7 W.

---

## 3. What still fails, and what a prototype must verify

**Still fails (honest):**
- **R-12 and R-13** at 2.7 kW — requirements conflict, not hardware.
- **Pack continuous at 2.7 kW**: 8.1 Ah 45.7 C > 45 C; even 9.16 Ah reaches 60 °C at 45.3 s.
  2.7 kW is a burst, not a cruise point. If the mission needs > 45 s at 2.7 kW, the pack needs
  more than 9.16 Ah or active pack cooling (not modelled).
- **Mass / R-04**: the package adds **~0.82 kg** (0.19 kg collars + 0.30 kg ESC sinks +
  0.325 kg pack → AUW 7.571 → 8.386 kg). On `power_closure.py`'s own static basis (201.5 N
  at 16.2 kW) T/W is **2.45**, still above R-04 2.0. On the conservative **actuator-disk
  bound at the 81 mm pair** (151.9 N at eta 0.90) T/W goes 2.046 → **1.847** and is already
  marginal at baseline (2.046); the closure accelerates that risk. The mass needs to be
  recovered elsewhere, or R-04 is at risk on the conservative basis.
- **BEC 15 A rail** is still a FAIL as built (3.7 A worst / 8.4 A median) — separate fix, a
  /5V trunk + stitching vias.
- **Duct/pod interference**: a 48 mm pod (36 mm can + 2 × 6 mm fins) blocks **~28 %** of the
  81 mm fan annulus at the pod station (a bare 36 mm pod blocks ~10.5 %, a 45 mm pod ~23 %);
  the thermal network does not model this, and the duct CFD must.

**Not verified here (assumptions a prototype must measure):**
- `eta_motor = 0.88` / `eta_esc = 0.97` are assumed (round-59 convention). At eta_motor 0.90
  winding drops to 131.2 °C; at 0.86 it rises to 152.0 °C (still < 155). T_amb 35 °C gives
  winding 151.6 °C, ESC 101.6 °C (ESC fails by 1.6 °C) and pack 60 °C at 25.3 s.
- `h_eff = 300 W/m²K` on the ESC sink and `h_fin = 0.6 × h_can` on the collar are correlations
  / conservative choices, not measurements; r_sa +20 % gives winding 153.7 °C (still passes),
  r_esc +20 % gives ESC 102.8 °C (fails) — the ESC sink margin is the thinnest.
- Fin efficiency, TIM contact resistance and the actual airflow over the sink are bench-test
  items: measure ESC case temperature in a 164 m/s duct at 71 W per board; measure winding
  rise vs current on a static can (locked rotor at 61.5 A for 30 s) and on a spinning can.
- Pack 60 °C time is a lumped model with no pack cooling; measure on a 16.2 kW discharge.
- The 70 A continuous/phase rating is a re-gate, not a bench soak: run the rev_b board at
  70 A/phase (420 A channel-sum) with the sink and spreader until Tj stabilises.
- R-13 states no burst duration; this closure assumes **≤ 30 s** at 2.7 kW.

---

## 4. Sensitivity (design point, 8.1 Ah)

| change | winding °C | stator °C | ESC °C | first limit |
|---|---|---|---|---|
| design (r_sa 0.1889, r_esc 0.7805) | 141.6 | 96.8 | 91.6 | pack 35.4 s |
| eta_motor 0.90 | 131.2 | 86.4 | 92.6 | pack 35.4 s |
| eta_motor 0.86 | 152.0 | 107.2 | 90.6 | pack 35.4 s |
| T_amb 35 °C | 151.6 | 106.8 | 101.6 | pack 25.3 s |
| r_sa +20 % | 153.7 | 108.9 | 91.6 | pack 35.4 s |
| r_esc +20 % | 141.6 | 96.8 | 102.8 | pack 35.4 s |
| can 50×70 (no collar) | 145.6 | 100.8 | 91.6 | pack 35.4 s |
| can 45×70 (no collar) | 152.9 | 108.2 | 91.6 | pack 35.4 s |
| baseline r_sa 0.3152 | 181.9 | 137.1 | 91.6 | stator 32.0 s |
| baseline r_esc 1.70 | 141.6 | 96.8 | 157.2 | pack 35.4 s |

A 50 mm can alone (r_sa 0.2015) would pass but adds pod diameter; the finned collar reaches
0.1889 on the existing 36 mm can. A 45 mm can alone (r_sa 0.2244) also passes winding at
152.9 °C but with only ~3 °C margin, versus 141.6 °C for the collar — the collar is the
better choice.

---

## 5. Trajectory of the self-check

`test_round60_thermal_electrical.py` was run **red before** the generator was fixed
(missing JSON → red; then baseline-winding and mutant-coverage failures → red) and **green
after** (`74 checks, 0 failed; mutants 19/19 caught`). Re-run:

```
cd D:\ep-audit-evidence\push\drone-mech\highspeed_edf\gripen_v20\gripen\edf2\code
python round60_thermal_electrical.py
python test_round60_thermal_electrical.py
```

Inputs hashed into provenance: `thermal_solver.py/.json`, `electrical_solver.json`,
`round59_hardware_gates.json`, `round60_duct_station.json`, `power_closure.json`,
`master_requirements.md`, `esc-current-place/REPORT.md` + `04_current.json`,
`esc-motor-demand/REPORT.md`, `ESC_CURRENT_CEILING.md`, `DEFECTS.md`.

**Limits.** 1-D/2-D thermal network, not CFD; pod blockage and ESC sink drag are not modelled.
Collar and sink masses are geometric estimates, not weighed parts. The pack 60 °C time is a
lumped model. Nothing here certifies 2.7 kW as continuous: it is a **burst closure** with a
requirements conflict recorded against R-12/R-13.
