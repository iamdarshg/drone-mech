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
| closure / thrust requirement | `round59_direction_trade.json` | **MET on the adjudicated basis**: need 67.57 N (1.20 x 56.31); max fitting pair 2 x 85.97 mm makes 80.96 N at eta 0.90 (+43.8 %) and 76.92 N at the measured eta 0.85 (+13.8 % over the 1.20x need). 2 x 87.6 mm does NOT fit the 171.95 mm fuselage. Needs a NEW duct station (compliant solid has no cavity; existing exhaust caps at 77.3 mm). |
| rotor thrust | `rotor_trade.json, repitch_powered.json` | built 11.644 N/fan; best geometry 13.290; +tip gap 13.56-13.94. Froude limit 17.055. |
| strength | `fea_final.json` | PASS -- SF 2.09 (worst 167 MPa vs 350 allowable), reaction reconciled. |
| rigidity / modal | `modal_fea.json (BLADE), beam_model_test.json (wing)` | PASS for the blade. WING modes are beam-model only (96.3 Hz), unmeasured. |
| thermal | `round59_hardware_gates.json` | **FAIL at 2.7 kW**: ESC 157.2 C vs 100 C (1.57x); winding 181.6 C vs 155 C (1.17x). Needs r_esc <= 0.898 K/W AND r_sa <= 0.2315 K/W (or cooling/relocation). First transient limit stator 32.0 s; pack 60 C at 36.5 s. |
| electrical | `round59_hardware_gates.json` | **FAIL at 2.7 kW on 12S**: 60 A/phase is the design/burst rating; 2700 W draws 60.8 A bus / 66.1 A phase nominal and 67.1 A at sag -> over by 6.1 / 7.1 A. Needs a 70 A continuous/phase ESC + top-side spreader; 60 A caps motor power near 2.45 kW. |
| control authority | `control_solver.json` | FAIL at 480/25 deg: servo margin 0.83; throw <= 13.9 deg or 2:1 lever. |
| CAM | `--` | Correctly NOT STARTED. Gated on the envelope. |

## SUPERSEDED -- do not cite these numbers

| file | why superseded |
|---|---|
| `CFD-STATUS.md` | 89.39: airframe drag at y+ 5847, mesh artefact (CFD-STATUS, r25); 127.16: airframe drag after refinement, mesh artefact (CFD-STATUS); 103.07: airframe drag coarse, mesh artefact (CFD-STATUS); 81.99: drag from a case whose tip gap snapped through the casing |
| `aeroelastic_final.json` | 2085.935: rotor BLADE frequency used as the WING's (r14, r32) |

**`aeroelastic_status.json` was corrected in place by round 32** and is not listed above; it now reads PASS-by-calculation and carries SUPERSEDED_BY.

## The rule this round exists to enforce

When a status artifact and a result artifact disagree, **check the timestamps before re-deriving anything**, and prefer the directory over the summary file. Round 32 lost 19 minutes to exactly this.
