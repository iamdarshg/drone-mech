# Round 60 — control closure: servo / lever / deflection fix + yaw requirement

Status: **control authority CLOSES with a design change**; **yaw is SIZED, not built
→ UNVERIFIED**. Baseline (`control_solver.json`) fails at 480 km/h / 25°.

Files:
- `edf2/code/round60_control.py` — solver (imports `control_solver.py`, does not fork it)
- `edf2/code/round60_control.json` — computed output
- `edf2/code/test_round60_control.py` — 41 checks, all pass (4/4 injected
  mutations turn it red: flap limit 12, an excluded row claiming `passes_SF`,
  yaw claiming D145SW closes 20°, a forged aileron margin)
- `edf2/code/round60_control.node.test.mjs` — `node --test` entry point: runs the
  solver, then every round-60 check script, failing closed on non-zero exit or a
  missing pass summary (6/6 pass; source mutation `LEVER_2TO1 = 1.0` turns it red)
- this report

Run: `python round60_control.py && python test_round60_control.py`
or the whole round-60 control suite: `node --test round60_control.node.test.mjs`

---

## 1. Baseline: what actually fails

Condition: 480 km/h, q = 10 888.9 Pa, servo Hitec D145SW 7.0 kg·cm = 0.6865 N·m at
the shaft, as-built lever 8.0 mm horn / 7.5 mm servo arm = 1.0667. Surface torque
available = 0.7322 N·m. Requirement SF = 1.5.

| case | M_hinge (N·m) | margin (as built) | SF 1.5? |
|---|---:|---:|---|
| aileron 480/25 | 0.8811 | 0.83 | **FAIL** |
| aileron 480/15 | 0.5303 | 1.38 | **FAIL** |
| aileron 480/12 | 0.4250 | 1.72 | pass |
| aileron 360/15 | 0.3000 | 2.44 | pass |
| aileron 90/25 | 0.0349 | 21.01 | pass |
| flap 90/18.75 | 0.0697 | 10.51 | pass |
| flap 480/25 | 2.2155 | 0.33 | **FAIL** |

So the aileron fails SF 1.5 at 15° and 25° at 480 km/h, and the flap (wing trailing-edge
surface) fails badly at 25° — 3× over the as-built torque. Baseline gate:
`control authority FAIL at 480/25; yaw REFUSED`. (Matches `control_solver.json`
`failures`: "servo torque below hinge moment at 480 km/h / 25 deg (margin 0.83)".)

Note what the flap is: `controls/surfaces.json` has a spanwise `flap_stbd` from
z = 0.83 to 2.33 m (inboard of the aileron, 2.33–3.74 m). Pitch trim uses the wing TE
at only −0.33° (`control_solver.json` pitch_authority), so the 25° flap case is a
**high-lift/brake case, not a trim case** — which is why a deflection limit on the
flap channel is an acceptable primary fix.

## 2. Fix A (PRIMARY): 2:1 lever + flap deflection limit

**Lever 2:1** — printed parts already exist: `controls/linkage_parts/servo_arm_r6.stl`
(r = 6.0 mm) and `horn_arm_r12.stl` (r = 12.0 mm), ratio 2.00, 14.0 kg·cm at the
surface, 30° surface travel at ±60° servo, pushrod 116.073 mm, within the wall
(`linkage_parts_r6_r12.json`; `linkage_solution.json` `best`). The 4/8 mm variant is
the same ratio but puts the pin inside the 5.1 mm spline bore, which is why the
printed pair is 6/12.

Surface torque available = 2 × 0.6865 = **1.3729 N·m**.

| case | M_hinge (N·m) | margin | SF 1.5 |
|---|---:|---:|---|
| aileron 480/25 | 0.8811 | **1.56** | pass |
| aileron 480/15 | 0.5303 | 2.59 | pass |
| aileron 480/12 | 0.4250 | 3.23 | pass |
| aileron 360/15 | 0.3000 | 4.58 | pass |
| aileron 90/25 | 0.0349 | 39.39 | pass |
| flap 90/18.75 | 0.0697 | 19.71 | pass |
| flap 480/25 | 2.2155 | 0.62 | **fail** |
| flap 480/15 | 1.3339 | 1.03 | **fail** |
| flap 480/12 | 1.0694 | 1.28 | **fail** |
| flap 480/10 | 0.8931 | **1.54** | **pass** |

**Flap at 480 km/h is limited to 10°** (largest integer degree with SF ≥ 1.5; 12° is
1.28, so the limit is sharp). Every aileron case and the low-speed flap case pass;
all cases in the allowed envelope pass at SF ≥ 1.5.
`all_cases_pass_with_flap_limit = true`; the three excluded rows are the 480 km/h
flap cases above the limit and each is genuinely < 1.5 (checked by the test).

**Roll authority is unaffected.** The aileron is a separate channel from the flap.
At 15° the aileron gives roll moment 41.02 N·m, p = 2219.6 deg/s, 45° in 0.020 s —
the same as the baseline 25° figure, because the section Cl is capped at 0.90 in
both (`cl_cases` all `capped: true`, `control_solver.json`). Limiting the flap throw
does not touch this. The aileron torque headroom actually improves: 15° now needs
0.5303 N·m against 1.3729 available (2.59).

## 3. Fix B (OPTION): keep 25° flap with a bigger servo

If the 25° flap case is required at 480 km/h:

- flap M = 2.2155 N·m → with SF 1.5: 3.323 N·m at the surface → at 2:1: 1.662 N·m at
  the shaft = **16.95 kg·cm**.
- Use a ~20 kg·cm class servo on the two flap channels (e.g. Hitec D845WP, 25 kg·cm
  class); per-servo mass delta assumed +30 g, total **+0.060 kg** (0.86 % of
  7.003 kg), CG shift < 1 mm (flap servos sit near the CG station).
- Not chosen as primary: it needs a new part, while the lever + 10° limit uses
  printed parts already on disk and only removes a non-trim high-lift case.

## 4. Mass / CG / power impact

| item | delta |
|---|---|
| servo | none — same D145SW on both channels for Fix A |
| printed horn 8→12 mm + arm 7.5→6.0 mm (PLA, 1.376 g/face) | ≈ +2 g total; CG shift < 0.1 mm |
| Fix B instead (2 flap servos, +30 g each) | +0.060 kg, CG shift < 1 mm |
| power / 5 V rail | no change from the lever — same servo, same load class |

Servo current is not a new line: the D145SW datasheet in `controls/SERVO_SELECTION.md`
gives stall 1200–2500 mA and standing 30 mA per servo, but the baseline power budget
has no servo-current line, so no new current is claimed or added. The 5 V rail
closure is unchanged and still **FAIL as built** (`round60_thermal_electrical.json`:
BEC 3.7 A worst / 8.4 A median, needs 5 V trunk + stitching vias). The lever does not
affect that.

## 5. Yaw: requirement sized, NOT built → UNVERIFIED

The baseline is `yaw: {available: false, note: "no rudder surface geometry; yaw
authority not computed"}`. The fin itself already exists (compliant airframe STL:
area 0.0401 m², span 0.22 m, chord 0.3682→0.0538 m); what does not exist is a
**rudder**: no hinge line, horn, or pushrod geometry.

VLM check (this round): the fin's side force `Fy` is **identically zero** for
rudder deflection — the fin panels give 0.0 N at δ = 5/10/20° and even at β = 1° the
only dFy comes from sideslip (1491 N full-scale / 13.7 N compliant, consistent with
the fin area), not from rudder incidence. So **no VLM yaw derivative is claimed**
(the VLM applies incidence in the x–z plane while the fin normal is y; it cannot
see a rudder). Everything below is the plain-flap strip model, same Glauert
machinery as the aileron (`ch_slopes(0.75)`), on the measured fin chord table —
**analytical estimate, not VLM**.

| rudder | hinge M (N·m) | SF 1.5 needs (surface) | shaft at 2:1 | servo class | D145SW @2:1 margin |
|---|---:|---:|---:|---:|---:|
| 15° | 1.103 | 1.655 N·m | 0.827 N·m = **8.4 kg·cm** | 9–10 kg·cm | 1.24 **FAIL** |
| 20° | 1.470 | 2.205 N·m | 1.103 N·m = **11.2 kg·cm** | ~12 kg·cm | 0.93 **FAIL** |
| 25° | 1.838 | 2.756 N·m | 1.378 N·m = **14.1 kg·cm** | ~15 kg·cm | 0.75 **FAIL** |

Side force from the strip model is 98.2 N (Cl capped at 0.90), lever arm about the
budget CG (0.6346 m from nose) = 0.21 m → **21.1 N·m yaw moment** (same cap for all
three deflections; `yaw_moment_Nm` in the JSON).

So the rudder **cannot** be driven by the same D145SW even at 2:1; it needs a
≥ 12 kg·cm servo for 20° (or the D845WP used in Fix B for 25°), plus the hinge/horn
parts (not printed, not designed) and a pushrod run to the fin. That is why yaw is
**SIZED, not built → UNVERIFIED** for the aircraft. The yaw requirement is now
quantified instead of REFUSED, which is the honest upgrade.

## 6. Honest gate state

| gate | state after this round |
|---|---|
| aileron authority, 480 km/h, SF 1.5 | **PASS** with 2:1 lever — 25° margin 1.56, 15° 2.59 (baseline FAIL at 15° and 25°) |
| flap authority, 480 km/h, SF 1.5 | **PASS at ≤10°** (margin 1.54, 10° is the limit); **FAIL at 15/25°** until Fix B servo fitted |
| every surface/case in the allowed envelope | **PASS** (41/41 self-checks on the JSON) |
| roll authority | unchanged — 41.02 N·m at 15°, p 2219.6 deg/s; aileron channel independent of flap |
| yaw | **SIZED, not built → UNVERIFIED** (needs rudder hinge/horn/pushrod + ≥12 kg·cm servo at 2:1) |
| mass / CG | lever: ≈ +2 g, CG shift < 0.1 mm; Fix B: +60 g, CG shift < 1 mm |
| 5 V rail / power | **FAIL as built, unchanged** — not caused or fixed by this change |
| other round60 gates (strength, thermal, FEA) | not re-run or changed by this workstream |

What is NOT claimed: yaw authority of the flying aircraft (no rudder), a VLM yaw
derivative (VLM fin dFy = 0), a 25° flap at 480 km/h on the D145SW, or any servo
current budget change. The hinge-moment numbers are the Glauert plain-flap strip
model at the compliant-body scale — the same model as `control_solver.json`, with
the one known limit that it is 2-D strip theory, not CFD.

## Provenance

`control_solver.json`, `controls/surfaces.json`, `controls/linkage_solution.json`,
`controls/linkage_parts/linkage_parts_r6_r12.json`,
`airframe/gripen_print_v24_r01compliant.stl` (fin table), `round60_thermal_electrical.json`
(BEC state). All numbers re-derived by `round60_control.py` from those files; the
self-check recomputes every margin from the JSON's own fields and re-applies the
SF 1.5 rule rather than trusting the solver's `passes_SF` flags.
