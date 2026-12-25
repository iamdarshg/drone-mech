# STATUS AUTHORITY -- which artifact currently owns each number
Written 2026-12-10 by round 33 after a staleness audit found 3 of 9 status files citing retracted values.

**Read this before any other status file.** Several older status artifacts are retained as an audit trail and cite numbers that have since been retracted; they are listed at the bottom as SUPERSEDED.


## Current authority by discipline

| discipline | owner artifact | status |
|---|---|---|
| aeroelastic (flutter) | `aeroelastic_corrected_r14.json` | PASS by calculation -- wing 1.44x, canard 2.95x, fin 1.11x. NOT evidence: fin margin 1.11x is inside a 10 % error bar. Tap test OPEN. |
| CFD wall treatment | `flatplate_validation.json, flatplate_design.json` | VALIDATED -- Cf -7.9 % at Re 6.7e5 and -4.7 % at design Re 1.47e7, y+ 0.49. |
| skin friction Cf | `flatplate_design.json` | VALIDATED at design Re. Assumed Cf 0.002728 sound to 1.2 %. |
| wetted area | `wetted_area.json` | BOUNDED -- outer skin 0.90-0.94 m2. Handoff 1.5868 m2 cannot be external. |
| airframe drag | `round59_drag_basis.json` | **ADJUDICATED 56.31 N (band 55.34-56.88 N)** for the buildable R-01-compliant 1.35 m body. 79.35 N is the 1.596 m body's drag (CD0 on S_wet 1.5868 m2, 1.31x the compliant closed solid) and is INADMISSIBLE; 44.64 N omits the measured 20.36 N duct and is inadmissible; 67.67 N is the closed-solid stress ceiling only. Drag is build-up + measured duct, NOT CFD. |
| form drag | `round30_correction.json` | INVALID -- artefact of an 11-cell boundary layer; near-wall forebody separation, not duct flow. |
| closure / thrust requirement | `round60_duct_station.json` | **MET on the walled fit**: need 67.57 N (1.20 x 56.31); the largest 3-stage duct that fits the compliant body with a 2 mm wall + 2 mm web is **2 x 81.0 mm** (85.97 mm was a zero-wall width bound), making **79.81 N at eta 0.90 (+41.7 %)** and **75.86 N at eta 0.85 (+12.3 % over the 1.20x need)**. Needs a NEW duct station; the 3-stage stack (108.7 mm + gaps) overlaps the canard root in the x -0.12..0.02 corridor; the canard root needs a shortened forward edge or the web split. |
| rotor thrust | `rotor_trade.json, repitch_powered.json` | built 11.644 N/fan; best geometry 13.290; +tip gap 13.56-13.94. Froude limit 17.055. |
| strength | `round60_strength.json` | **RUN-WITH-CAVEAT, not signed off**: p99 PASS (SF 1.68 at 46,304 rpm design / 1.75 at 45,500 baseline); 91 elements (0.45 %) exceed 350 MPa at the root transition -> local root **OPEN**, 1.5-2.0 mm fillet required and **UNVERIFIED**; hand model 203.5 MPa RETRACTED, corrected to 136-146 MPa (SF 2.40-2.58); if 49,209 rpm governs, SF 1.48 FAIL. |
| rigidity / modal | `modal_fea.json (BLADE), beam_model_test.json (wing), round60_fsi_result.json` | PASS for the blade. WING modes are beam-model only, unmeasured. Round 60: divergence 2.94-4.07x design speed, tip deflection 0.28-0.39 mm; flutter OPEN (k-method candidates ~80x over residual bar). |
| thermal | `round60_thermal_electrical.json` | **closure design PASSES motor/ESC**: ESC 91.6 C vs 100, winding 141.6 C vs 155, stator 96.8 C vs 120 (r_esc 0.7805, r_sa 0.1889). **FAIL is the pack**: 60 C at 35.4 s (8.1 Ah) / 45.3 s (9.16 Ah) -> 2.7 kW is a BURST. Sustained 2.7 kW needs r_pack <= 0.0143 K/W (liquid cold plate); passive pack sustains only ~180 W/motor. |
| electrical | `round60_thermal_electrical.json` | **hardware closes, requirement does not**: as-built 60 A ESC FAILS (66.1 A/phase nominal / 67.1 A sag); closure = 70 A/phase ESC + 25 um plating (67.06 A sag, 4.4 % margin). R-12 50 A (60.81 A nominal) and R-13 60 A (61.69 A sag) are over -> owner must revise R-12/R-13 or accept 2637 W/motor. |
| sustained point / pack cooling | `round60_sustained_point.json` | **2.7 kW is a BURST**: passive r_pack 4.20 K/W sustains ~180 W/motor; forced air r_pack 0.10 K/W sustains ~1115; liquid cold plate r_pack <= 0.0143 K/W (h ~ 700 W/m2K on 0.10 m2) holds 2700 W. Locked R-12/R-13 caps -> 2251 / 2637 W/motor. Pack energy at 2700 W ~80 s (8.1 Ah) / 90 s (9.16 Ah). |
| active cooling hardware | `round60_cold_plate.json` | **air-side rejection binds, not the cold plate**: plate 0.205 m2 channel area, 3.53 L/min, 5.0 W pump; but the loop must reject 2461 W to 32.5 C ram air and at the drag-basis h (281 W/m2K, 17.5 K dT) that is **0.50 m2 = 54 % of the 0.92 m2 wetted airframe** (~0.05 m2 core at 10 m2/m2). An external radiator is impossible (0.02 m2 face = 218 N drag vs 56.3 N budget). Loop adds 1.17 kg -> actuator-disk static T/W 2.05 -> 1.77, below R-04's 2.0. A 16.2 Ah pack cuts the area to 0.27 m2 (29 %). On a 40 C day the area exceeds the wetted airframe (127 %). |
| control authority | `round60_control.json` | **CLOSES with a design change**: as-built 8.0/7.5 mm lever margin 0.83 at 480/25 FAILS; printed 2:1 lever (6/12 mm) + flap limited to 10 deg at 480 km/h -> aileron 25 deg margin 1.56, flap 10 deg margin 1.54; roll unchanged (41.02 N.m, 2219.6 deg/s). **Yaw SIZED, not built -> UNVERIFIED** (needs >= 12 kg.cm servo at 20 deg, plus hinge/horn/pushrod parts that do not exist). |
| aeroelastic (C2/C3) | `round60_fsi_result.json` | **C2 UNKNOWN, C3 UNKNOWN**: one-way CFD (RANS 388k cells, 480 km/h) -> flexible beam FE (21 stations) only; no mesh motion, no second CFD pass, no 3-D solid/shell FEA. CFD drag 82.50 N vs 56.31 N adjudicated (+46.5 %), y+ mean 734, run stopped at 953/2000 iterations. |
| CAM | `--` | Correctly NOT STARTED. Gated on the envelope. |

## SUPERSEDED -- do not cite these numbers

| file | why superseded |
|---|---|
| `CFD-STATUS.md` | 89.39: airframe drag at y+ 5847, mesh artefact (CFD-STATUS, r25); 127.16: airframe drag after refinement, mesh artefact (CFD-STATUS); 103.07: airframe drag coarse, mesh artefact (CFD-STATUS); 81.99: drag from a case whose tip gap snapped through the casing |
| `aeroelastic_final.json` | 2085.935: rotor BLADE frequency used as the WING's (r14, r32) |

**`aeroelastic_status.json` was corrected in place by round 32** and is not listed above; it now reads PASS-by-calculation and carries SUPERSEDED_BY.

## The rule this round exists to enforce

When a status artifact and a result artifact disagree, **check the timestamps before re-deriving anything**, and prefer the directory over the summary file. Round 32 lost 19 minutes to exactly this.
