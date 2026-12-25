# GRIPEN EDF — MASTER NUMBERS

**This file is the single source of truth for every numerical value in the
programme. If a number is not in this file, it is not a number yet.**

Generated from the source artefacts listed beside each block. A value here that
disagrees with any other document means *this file* is right and the other
document is stale — but only after `verify_master.py` passes, which re-derives
each row from its source and fails on any drift.

---

## 0. How to read this file

Every block carries a **PROVENANCE** tag, because this programme has produced
five different kinds of number and they do not have equal standing:

| tag | meaning | may be quoted as |
|---|---|---|
| **MEASURED** | read off a built solid (STL), a file on disk, or a datasheet | a fact |
| **NATIVE** | output of a solver run in this repo (BEMT, pyCycle, VLM, buckling) | a prediction |
| **ANALYTICAL** | closed-form arithmetic on MEASURED/NATIVE values | a consequence |
| **OPEN TO CHANGE** | a stated input with no measurement behind it, kept deliberately provisional | a working value that we intend to move, never a result |
| **SURROGATE** | a scaled/correlated model standing in for missing data | indicative only |

A number with no tag is a **defect**; `verify_master.py` fails on it.

---

## 1. The scale, and why 0.85 m

**PROVENANCE: MEASURED (STL geometry) + ANALYTICAL**

| quantity | value | unit | source |
|---|---|---|---|
| full-scale span | 7.5037 | m | `scale/scale.json` measured_full_scale |
| full-scale length | 14.0927 | m | same |
| full-scale height | 3.4517 | m | same |
| full-scale planform S_plan | 37.66 | m² | same |
| full-scale wetted S_wet | 121.6725 | m² | same |
| full-scale enclosed volume | 18.35 | m³ | same |
| **model scale** | **0.113277** | — | 0.85 / 7.5037 |
| model span | 0.85 | m | chosen |
| model length | 1.596 | m | `scale.json` rows[1] |
| model height | 0.391 | m | same |
| model S_plan | 0.4832 | m² | same |
| model S_wet | 1.561 | m² | same |
| model duct width (shipped, unexpanded) | 40.6 | mm | same |
| model duct width (expanded) | 84.9 | mm | same |
| model duct height | 95.9 | mm | same |
| model mass estimate | 2.0 | kg | same |
| model thrust estimate | 4.97 | kgf | same |
| model T/W | 2.49 | — | same |
| model wing loading | 4.14 | kg/m² | same |
| model top speed estimate | 267 | km/h | same |
| model Re at cruise | 2.247e6 | — | same |

The 0.85 m span is the chosen build because it is the smallest scale whose
expanded duct still fits a commercially available EDF of usable size, and
because top speed is very weak in scale: **every scale from 0.6 m to 3.0 m
lands between 251 and 294 km/h** (see §7). Making the model larger buys Reynolds
number and mass budget, not speed, and T/W *falls* with scale.

---

## 2. PROPULSION ARCHITECTURE — single-valued, by owner ruling

**PROVENANCE: OWNER DECISION (architecture) + MEASURED (geometry)**

The architecture is **not** open for reinterpretation. It is:

| item | value | note |
|---|---|---|
| duct count | **2, side-by-side** | the Gripen is a twin-engine aircraft; dual EDF is required |
| rotor rows per duct | **3, staged** | each row is its own motor and its own rotor |
| motors | **6 total** (3 per duct) | 2 ducts × 3 stages |
| pack | **12S** | built from **two 6S packs in series** — 12S packs are not purchasable |
| throttle reference | **50 A per motor = 100 %** | above 50 A is a *temporary operating regime only*, never a design point |
| ESC | **bespoke, custom-made** | not a COTS part; do not size against vendor ESCs |
| control board | **bespoke, custom-made** | not a COTS flight controller |
| drive | **direct drive, no gearbox** | tuned-Kv rewind, 2 pole pairs mandatory |

Six motors at 50 A on 12S is **15,000 W** of electrical input — that is the
number the pack, the ESC and the thermal network are sized against.

### 2.1 One rotor per revision — do not carry a lettered family

Earlier versions of this file listed rotors A/B/C. **That is withdrawn.** One
development revision carries **one** rotor, and its numbers are the only ones
that may be quoted for that revision. A lettered family is how two different
aircraft ended up sharing one report.

**The rotor of record is the built one** — `edf3/rotor_assembly.stl`, tip
R 46.000 mm, hub R 18.4 mm, 9 blades, annulus **5584.0 mm²**. Its measured
spanwise sections (cut from the STL, not from a schedule) are the geometry any
solver must use:

| r (mm) | chord (mm) | thickness (mm) | stagger (°) | section area (mm²) |
|---|---|---|---|---|
| 19.46 | 7.98 | 14.15 | 61.56 | 27.80 |
| 21.58 | 7.80 | 15.33 | 63.97 | 27.90 |
| 23.71 | 7.59 | 16.35 | 66.02 | 27.61 |
| 25.83 | 7.33 | 17.20 | 67.79 | 26.94 |
| 27.95 | 7.04 | 17.85 | 69.33 | 25.90 |
| 30.08 | 6.71 | 18.30 | 70.67 | 24.52 |
| 32.20 | 6.35 | 18.53 | — | 22.85 |
| 34.32 | 5.96 | 18.53 | 72.92 | 20.97 |
| 36.45 | 5.55 | 18.32 | 73.86 | 18.90 |
| 38.57 | 5.12 | 17.91 | 74.70 | 16.71 |
| 40.69 | 4.68 | 17.32 | 75.46 | 14.47 |
| 42.82 | 4.25 | 16.56 | 76.15 | 12.23 |
| 44.94 | 3.81 | 15.66 | 76.74 | 10.06 |

Chord peaks at 18.53 mm around 55–65 % span; the section is thickest inboard.
The r = 32.20 mm stagger of 108.13° is a section-fit outlier and must not be
fed to a solver as-is.

**Structural verdict on the built rotor (MEASURED geometry, ANALYTICAL stress):**
blade mass 0.727 g, r_cg 29.96 mm, centrifugal 423.5 N, root area 27.622 mm²,
σ_centrifugal 15.33 MPa, σ_bending 11.33 MPa, combined **26.66 MPa**.
Print **flat in PLA**: SF 2.55 — viable. Upright PLA 1.54 — marginal.
**PA-CF upright 0.75 — it fails.** Carbon-filled filament is the wrong choice
for a rotor whose failure mode is interlayer.


### 2.1 The rotor of record — solved (PROVENANCE: NATIVE, BEMT on MEASURED sections)

`edf2/code/rotor_of_record.py` cuts the built blade into 40 spanwise sections,
measures chord / thickness / stagger on each, resamples that measured law onto
the solver's annulus grid, and solves the torque equilibrium between the motor
and the rotor. 15/15 checks pass. Output: `edf2/code/rotor_of_record.json`.

**The measured blade law** (this is what replaced the scheduled chord/twist
guess; peak chord is at 32.5 mm, i.e. 70 % span):

| quantity | value | unit |
|---|---|---|
| span | 18.4 → 46.0 | mm |
| peak chord | 19.48 | mm |
| peak chord at r | 32.5 | mm |
| stagger at root | 29.35 | ° |
| stagger at tip | 13.00 | ° |
| measured sections | 40 | — |

The root-to-tip stagger drop of 16.4° is the helix angle of the design point
(183 m/s tip speed against ~50 m/s axial), which is the physical check that the
section measurement is right. A wrong span axis produced "peak chord at
r = −1.7 mm" on the first attempt and is recorded in the script.

**The operating point is a torque balance, not a current.** The first version
of this file took "50 A" as an input and derived rpm from the voltage equation;
that gives 38,212 rpm where the rotor absorbs only 587 W while the motor
delivers 0.50 N·m — 3.4× more torque than the rotor takes, so the motor would
keep accelerating. The solved equilibrium:

| quantity | 12S nominal (44.4 V) | 12S loaded (41.4 V) | unit |
|---|---|---|---|
| rpm | **40115** | 37455 | rpm |
| no-load rpm | 41070 | 38295 | rpm |
| phase current | **17.20** | 15.14 | A |
| electrical input | 764 | 627 | W |
| shaft power | **681.1** | 552.2 | W |
| rotor torque | 0.1621 | 0.1408 | N·m |
| rotor thrust (isolated) | 14.218 | 12.356 | N |
| installed thrust (duct_K 1.0) | **10.292** | 8.945 | N |
| mass flow | 0.2318 | 0.2160 | kg/s |
| tip Mach | 0.5678 | 0.5302 | — |

**One rotor draws 17.2 A, not 50 A.** The 50 A reference is an upper bound the
solved current sits well under; it is not the operating point.

### 2.2 The staged duct — three rows share one mass flow

`edf2/code/ducted_propulsion.py`, 36/36 checks. Output:
`edf2/code/ducted_propulsion.json`.

**Multiplying one rotor's thrust by six is wrong and produces an encouraging
number.** Inside a duct the three stages see the *same* mass flow, and thrust is
`mdot·(Vj − V0)` once for the duct, not three times.

| quantity | value | unit |
|---|---|---|
| naive 6 × isolated rotor thrust | 61.75 | N | ← **wrong, retired** |
| staged static thrust (2 ducts) | **56.75** | N | |
| staged / naive | 0.919 | — | |
| static exit velocity | 122.42 | m/s | |
| per-duct shaft power | 2043.3 | W | |
| total shaft (6 stages) | 4086 | W | |
| total electrical (6 × 17.2 A × 44.4 V) | 4583 | W | |

Speed sweep, with mass flow **held at its static value** — the optimistic
choice, because at speed the fixed-pitch fan loses incidence and the real mdot
and pressure rise fall. A real map is required to do better:

| km/h | V0 (m/s) | Vj (m/s) | total thrust (N) | propulsive η |
|---|---|---|---|---|
| 0 | 0.00 | 122.42 | **56.75** | — |
| 100 | 27.78 | 125.53 | 45.31 | 0.362 |
| 200 | 55.56 | 134.44 | 36.56 | 0.585 |
| 300 | 83.33 | 148.09 | 30.02 | 0.720 |
| 400 | 111.11 | 165.33 | 25.13 | 0.804 |
| 480 | 133.33 | 181.01 | ~~22.10~~ | 0.848 |

**RETIRED: the 22.10 N row above.** It held mass flow fixed at its static value
instead of solving the duct closure, and the fast blade-element path it used
breaches momentum theory (FM 1.0533 / 1.0702 / 1.0622 after correcting my own
mass-flow error in `fm_recheck.py`). Read §2.2.3 for the number that replaces
it. The 77.20 N / 0.976× figure quoted from `staged_duct.json` is a different
case: it was right to two decimals *for the wrong reason*. Its stage model is
inadmissible, but its nozzle is correct, and the correct momentum closure gives
77.195 N (§2.2.3) — so a defect in the stages and a defect in the older
closure cancelled. It is superseded by §2.2.3 rather than refuted.

### 2.2.2 The 480 km/h closure that survives momentum theory (PROVENANCE: NATIVE)

`REPORT_480_CLOSURE.md`. Scripts `edf2/code/momentum_path.py`, `cap_sweep.py`,
`duct_closure.py`, `fm_recheck.py`; receipts `edf2/cap_sweep.json`,
`edf2/duct_closure.json`.

Each stage's rpm is trimmed, re-solving the momentum equilibrium at every trial
rpm, to the 2,274 W per-motor **shaft** cap; then the duct is closed on ONE mass
flow (`dp = ΣTᵢ/A_fan`, `Vj = √(V0² + 2dp/ρ)`, `mdot = ρA_noz·Vj`,
`Va_face = A_noz·Vj/A_fan` as a fixed point, rpm re-trimmed at each trial).

| km/h | Va_face (m/s) | dp (Pa) | Vj (m/s) | T per duct (N) | T 2 ducts (N) | residual |
|---|---|---|---|---|---|---|
| 0 | 119.304 | 9,077.5 | 121.739 | 97.785 | 195.570 | 5.21e-07 |
| 100 | 121.452 | 8,934.7 | 123.931 | 78.624 | 157.248 | 7.45e-07 |
| 200 | 127.811 | 8,527.7 | 130.419 | 64.420 | 128.840 | 4.87e-07 |
| 300 | 138.121 | 7,913.2 | 140.939 | 53.569 | 107.138 | −2.84e-08 |
| 350 | 144.634 | 7,551.8 | 147.586 | 49.043 | 98.086 | 6.78e-07 |
| 400 | 151.969 | 7,167.0 | 155.070 | 44.977 | 89.954 | 2.26e-07 |
| 450 | 160.052 | 6,766.9 | 163.319 | 41.291 | 82.582 | −2.18e-07 |
| 480 | 165.231 | 6,522.6 | 168.603 | 39.235 | **78.471** | −9.54e-07 |

**At 480 km/h: 78.471 N against 79.10 N drag = 0.992×** — but this
table is RETIRED, see §2.2.3. `duct_closure.py` computes the nozzle exit with
`vj = sqrt(V0^2 + 2*dp/rho)` applied to TOTAL pressure, which converts every
pascal of total pressure into dynamic head and removes no temperature. That is
the same incompressible form already removed from `staged_blades.march`; it is
an over-estimate and it is why this row reads 78.471 where the correct
compressible nozzle reads 77.195. All eight points in this table converge
(residual ≤ 9.5e-07); they just converge on the wrong exit model. Electrical 7,992 W **per duct** (three motors)
= 2,664 W per motor, exactly on the 2,664 W burst cap with zero margin; both
ducts 15,984 W.

**CORRECTION (goal round 9).** This read "1,332 W per motor, well inside the
2,664 W burst cap — the machine is thrust-limited at this speed, not
power-limited". Both halves were wrong. The 1,332 figure divided one duct's
electrical power by all six motors instead of that duct's three. And the machine
is **power-limited**, not thrust-limited: every stage reports `capped=True` here,
and raising the cap raises thrust monotonically — 77.20 N at 2,274 W/motor,
87.72 N at 2,600 W, 100.36 N at 3,000 W, 130.89 N at 4,000 W. The 77.20 N is
what the cap buys, not a ceiling.

Per-stage at 480 km/h: 39,829 rpm / 14.704 N / FM 0.9122; 38,272 rpm / 15.053 N /
FM 0.9350; 37,682 rpm / 15.266 N / FM 0.9490.

### 2.2.3 The closure with both halves correct (PROVENANCE: NATIVE)

`edf2/code/closure_momentum.py`, receipt `edf2/code/closure_momentum.json`.
Neither earlier script had valid physics on both halves at once:

| script | stage model | nozzle model | 480 km/h |
|---|---|---|---|
| `duct_point` (in `staged_blades.py`) | fast path, no induced velocity (FM 1.05, inadmissible) | compressible, correct | 77.202 N |
| `duct_closure.py` | momentum/BEMT, correct | incompressible on total pressure, wrong | 78.471 N |
| `closure_momentum.py` | momentum/BEMT, correct | compressible, correct | **77.195 N** |

Corrected sweep (all eight points converge, residual ≤ 1.7e-13):

| km/h | Va\_face | Vj | T\_duct | FM |
|---|---|---|---|---|
| 0 | 120.390 | 123.197 | 99.857 | 0.9017 |
| 100 | 122.436 | 125.285 | 80.376 | 0.9017 |
| 200 | 128.516 | 131.491 | 65.703 | 0.9008 |
| 300 | 138.424 | 141.620 | 54.320 | 0.8957 |
| 350 | 144.686 | 148.031 | 49.493 | 0.8897 |
| 400 | 151.717 | 155.241 | 45.076 | 0.8800 |
| 450 | 159.429 | 163.163 | 40.963 | 0.8652 |
| 480 | 164.341 | 168.218 | **38.598** | 0.8531 |

**At 480 km/h: 77.195 N for two ducts against 79.10 N of drag = 0.976×.**
Short by 1.905 N. The 0.992× in §2.2.2 was the incompressible nozzle's
error and is retired.

> **Round 59 update — the drag basis, and the verdict it changes.** The 79.10 /
> 79.35 N drag this paragraph balances against is the **1.596 m body's** drag, not
> the buildable R-01-compliant airframe's. Its CD0 was built on S_wet 1.5868 m²,
> which is 1.31× the 1.35 m compliant closed solid's 1.2129 m² (and the 1.596 m
> body is what R-01 forbids). `round59_drag_basis.json` adjudicates the compliant
> 480 km/h drag at **56.31 N (band 55.34–56.88 N)**; 44.64 N omits the measured
> 20.36 N duct and is also inadmissible. At 2.7 kW/motor the +20 % requirement is
> therefore **67.57 N**, not 95.22 N. The largest 3-stage duct that fits the
> 171.95 mm fuselage **with a 2 mm wall + 2 mm web** is **2 × 81.0 mm** (85.97 mm
> was a zero-wall width bound; `round60_duct_station.json`): it makes **79.81 N at
> η 0.90** (+41.7 % over the requirement) and 75.86 N at the measured η 0.85
> (+12.3 % over it). The 0.976× shortfall above is retained as the history of the
> 1.596 m body; it is not the buildable aircraft's closure. The 2.7 kW design
> closes C1 on paper — but see §9 item 8 for the gates that still fail (pack
> thermal, R-12/R-13 current caps, and the C2/C3 aeroelastic evidence), and the
> one real RANS run measured 82.5 N drag (+46.5 % over the 56.31 N basis).

**The decisive finding: the answer is set by power and area, not by the blades.**
Two stage models that disagree by 1.33–1.82× at the same rpm (measured:
`T_fast/T_momentum` = 1.8171, 1.5197, 1.3317 at 480 km/h) close to thrusts that
differ by 0.01 % (38.601 vs 38.598 N). The reason is that continuity dominates
the fixed point: `T = mdot(Vj − V0)` with `mdot = rho*A_noz*Vj` gives
`T ∝ sqrt(dp)`, so a 2.5× change in stage thrust moves the closed thrust by
only √2.5 = 1.58× (verified by scaling the stage thrusts directly). An ideal
actuator disk driven by the same 6,822 W through the same exit area, with no
blade model at all, predicts 44.045 N/duct (88.089 N) — within 14 % of the
bladed answer, and it brackets it from above at high speed (+3.96 % at 480,
+2.28 % at 450, −20.63 % at static).

So the 480 km/h verdict is a POWER-AND-GEOMETRY verdict: 6,822 W of shaft per
duct, 2,274 W per motor at the cap, through a 0.98-area-ratio nozzle on a
92 mm duct, buys 77.195 N. Refining the blade aerodynamics does not move it.
Raising the cap or opening the nozzle does.

### 2.2.4 The coupled thermal network, and which node actually binds

`edf2/code/thermal_network.py`, receipt `edf2/code/thermal_network.json`.
PROVENANCE: **ASSUMED** resistances, **NATIVE** arithmetic. This replaces
`motor.thermal`, which was one lumped node with no ESC, no pack and no shared
current.

Network: winding → stator → duct airstream; ESC plate → airstream; pack →
ambient. Nodes carry their own limits: copper 155 °C, stator 120 °C, ESC
100 °C, LiPo 60 °C.

**Two loss routes exist and they disagree by 3.9×. Both are reported.**
A constant `ETA_MOTOR` of 0.88 says the machine loses 390.0 W/motor at 60.7 A
(elec − shaft). Its own `Rm` of 21.4 mΩ at 60.7 A produces only 78.9 W of
copper, which is 20 % of that loss and cannot be the whole of it unless
almost everything else is iron. No argument settles which is right, so both
are integrated: route A splits the full loss 78/22 copper/iron (from
`motor.py`'s own MAGNET numbers), route B takes copper from I²R and
attributes the unavoidable remainder to iron.

| route | first limit | at |
|---|---|---|
| A (constant-efficiency split) | winding | 11.6 s |
| B (I²Rm copper, rest to iron) | stator | 12.9 s |

**What the network establishes does NOT depend on any assumed resistance.**
The pack's time to its 60 °C limit has a hard floor set by its own thermal
mass and its own I²R: 2.479 kg × 1000 J/(kg·K) × 35 K / 2,381 W = **36.4 s**, and
that floor assumes NO cooling at all. Both routes limit at 11.6–12.9 s, far
below it, so **the motor binds, not the pack** — a conclusion that survives
every resistance in the model. This is the opposite of what the single-node
estimate implied, and it is the reason the burst is an 8–13 s number rather
than a pack number.

Gates (all passing): integration stable; both duty points load the network
identically because both sit at the per-motor cap; collapsing the network
(r_wc → 0) reproduces the closed form `T_ss = Tamb + q·R_th` to 2.6e-08
relative error, which is the check that this is an extension of the old model
rather than a different model wearing its name; and the binding-limit gate
above, RED-TESTED by forcing `t_pack_floor = 1.0` (mutant exits 1, real file
exits 0).

Absolute times are bounding estimates: every R in the network is ASSUMED, not
measured. The value is the ordering and which node binds. One thermocouple
per node falsifies both in minutes.

**Steady states above twice their limit are refused, not printed.** The first
run printed a pack steady state of 10,025 °C, which is not a temperature —
it is a statement that 2,381 W cannot be shed passively by a 2.5 kg brick.
`UNSURVIVABLE_FACTOR = 2.0` now reports `UNSURVIVABLE` with the wattage
instead, because a printed number gets quoted.

**Not validated at static.** Root incidence there is 20.92 / 25.09 / 28.79°,
past these sections' 11.2–12.5° stall angles, and FM falls monotonically
0.7953 → 0.7365 → 0.6835 as incidence rises — three blades pushed past stall,
not three healthy points. Only the forward-speed column is usable.

**What the ratio does not mean.** It is the thrust/drag balance *given* the
79.10 N drag, and that drag is ANALYTICAL (§9 item 6: no 3-D CL/CD exists in this
programme). A 10 % drag error moves the verdict either way, and the 1.905 N gap
in §2.2.3 is only 2.4 % of drag, so the verdict is inside the drag uncertainty
already. The closure also assumes uniform `Va_face`, an isentropic nozzle, no
duct loss, no lip separation and no swirl recovery. Because §2.2.3 shows the
answer is set by power and exit area rather than by the blades, the drag
uncertainty is now the ONLY open question at 480 km/h: the thrust side is
settled to 0.01 % across two independent blade models.

### 2.2.1 Three models, one point, and a defect found by running a solver

`REPORT_MRF_STAGE1.md`. The first real OpenFOAM MRF run on the staged blade
converged on a verified mesh (162,756 cells, `checkMesh` "Mesh OK", solved rotor
patch 10,203.5 mm² against the STL's 10,968.4 mm² = 0.9303×), and it disagreed
with the strip model by 5.06× on torque. Running both paths against momentum
theory found the reason.

| stage | T_fast (N) | T_bemt (N) | ratio | FM_fast | FM_bemt |
|---|---|---|---|---|---|
| 1 | 38.5430 | 9.9665 | 0.259 | **1.0600** | 0.7738 |
| 2 | 42.0668 | 13.9480 | 0.332 | **1.0795** | 0.8067 |
| 3 | 38.1177 | 15.8297 | 0.415 | **1.0708** | 0.8111 |

**The fast path breaches momentum theory (FM > 1) on every stage.** The cause is
one line, `staged_blades.evaluate_stage`:

```python
phi = math.atan2(Va, vt)      # Va is the FREESTREAM; vi is never solved
```

The blade is evaluated at the freestream inflow angle, so it sees more incidence
than it will in operation, makes more lift, and the induced power that would pay
for that lift is never charged. `bemt.solve_rotor` does solve the axial momentum
equation for `vi`; its results are the admissible ones, and they sit inside the
2,274 W per-motor shaft cap on stage 1 (1,986.33 W) but not on stages 2 and 3
(2,697.03 / 3,060.46 W).

At the same point stage 1 gives three answers — 38.5430 N (fast, invalid),
9.9665 N (BEMT, FM 0.7738) and 81.9945 N (MRF, FM 0.4974). **The true thrust at
that isolated point is not yet known to be nearer either end.** What is
established is that any absolute thrust quoted from the fast path is not
trustworthy in general. The 77.20 N "0.976× drag" figure once reported for
480 km/h happens to sit within 0.01 % of the independent correct closure
(§2.2.3, 77.195 N), so it is superseded rather than refuted — but only because
two independent errors cancelled at that speed, which cannot be relied on
anywhere else. At static the same fast path overstates by 10–17 % per stage.

The 22.10 N figure in §2.2 is now retired too, but for the *other* reason: it
held mass flow fixed at its static value instead of solving the duct closure.
Neither of those retirements is undone by §2.2.2; that section replaces them with
an 8-point sweep that satisfies momentum theory and passes one mass flow per duct.

The MRF's own numbers are not yet a rotor-load measurement either: it absorbs
30,710 W while `mdot·dp/rho` is only 10,327 W, so 66 % of the shaft work is
dissipated before it appears as pressure rise, with y⁺ spanning 11.6–925.0 and no
mesh-refinement study.

#### Correction (both MRF cases are withdrawn): neither was a fan

Two MRF runs have now been retracted. They failed on opposite ends, and the second
one is the more instructive failure because it *looked* clean.

**Run 1 (this section's numbers, 81.9945 N):** tip gap 0.3 mm — inside
`snappyHexMesh`'s snapping tolerance for its own base mesh. The measured radial
overlap was **−0.01561 mm**: the tip went through the casing and the rotor ground
the wall.

**Run 2 (`mrf1_v4`, 9.60 N, which briefly replaced it):** the tip gap was fixed to
a resolvable 1.2 mm and the case converged to 2.4e-09 — and it is still not a
propulsor. Four independent checks, all computed from its own recorded data:

| check | measured | a fan requires |
|---|---|---|
| FOM on forward-flight ideal power `T(Va+vi)` | **2.4343** | ≤ 1 (2.43 is impossible) |
| `Q·ω` (aero moment on rotor) | **+608 W** | < 0, i.e. rotor spends power |
| static pressure change inlet→outlet | **−1681.9 Pa** | > 0, duct adds pressure |
| rotor-plane Mach | **0.481** | ≲ 0.30 for an incompressible solver |

The FOM result is the part that indicts the *check* rather than the case. The
figure of merit had been computed with the **static** ideal power
`T^1.5/√(2ρA)`, which is only valid at `Va = 0`. On a 149.77 m/s case it reads
0.4168 (passes) where the correct forward-flight form reads 2.4343 (impossible).
A gate that is wrong in the permissive direction will always pass.

**Root cause, from the boundary conditions in `aero3/of-mrf.sh`:** the inlet is
`fixedValue U` and the outlet is `fixedValue p = 0`. Both the flow rate and the
pressure drop are therefore imposed independently of what the rotor does, so the
solver converges because there is nothing left to balance. `mdot` compounds it —
it came from the inlet-patch flux over the **inlet** area and was then divided by
the **annulus** area, so the mass-flow ratio (0.94, the one number that looked
like agreement) is confounded too.

**What this means for every downstream claim.** The "mirror, but the loading
differs by 2.28×" conclusion, and the coupled-model band derived from it
(`edf2/code/mrf_coupling_band.json`: 480 km/h margin −1.86 N → −46.61 N), both
rest on a turbine. They are withdrawn. The strip/momentum path is unaffected —
it is an independent model — but it is now, again, **unvalidated by any solver**.

The gate `edf2/code/mrf_reconcile.py` fails 4 of 10 checks on this case and exits
1, which is the correct behaviour and is now proven to be reachable.

**What a valid run needs**, none of which exists yet: a compressible solver
(`rhoPimpleFoam`/`rhoSimpleFoam`), an inlet total-pressure/total-temperature
condition, and an outlet static pressure set by the flight condition instead of
zero. Until then no MRF number from this project may be quoted.

### 2.3 The superseded 78.1 mm article — retained only for the aero3 reports

`aero3/REPORT_INLET_TWR.md` and the inlet study were computed on a 78.1 mm,
9-blade rotor with a *scheduled* chord/twist law (`edf2/code/blade.py`
`DESIGN`, ctip 0.56, btip 34.0°, root twist 61.0°). Those numbers are kept so
the inlet report stays reproducible, but **that rotor is not the one that is
built** and its thrust must not be quoted for the flight article:

| quantity | bench (46 000 rpm) | 6S (40 857 rpm) | unit |
|---|---|---|---|
| rotor thrust | 30.1360 | 23.7199 | N |
| installed (duct_K 1.0) | 20.6884 | 16.2875 | N |
| shaft power | 2824.444 | 1968.71 | W |
| mass flow | 0.30306 | 0.26880 | kg/s |
| figure of merit | 0.5734 | — | — |
| FM with OGV | 0.8013 | — | — |

`edf/rotor_design.json` records T 30.13596 / P 2824.44414 / mdot 0.30306 for the
bench point — 5 significant figures, which confirms the canonical call is
`n=140, ctip=0.56, btip=34, beta_root=61, duct_K=1.0`. The 6S spread across
n = 60…200 is T 23.72–23.74, T_inst 16.29–16.32, P 1968.7–1970.5 — below 0.1 %.


## 3. The electric machine and duct (PROVENANCE: NATIVE + MEASURED)

### 3.1 Motor — FMS 3270 2000KV, 80 mm class

Source: `edf/motor_results.json` `ops_3_4_6`.

| cells | rpm | V_term (V) | I (A) | P_el (W) | P_shaft (W) | T (N) | η_motor | η_pack | thrust/kW |
|---|---|---|---|---|---|---|---|---|---|
| 3S | 22637.0 | 12.0824 | 35.696 | 431.295 | 330.457 | 7.2383 | 0.7662 | 0.9589 | 16.783 |
| 4S | 29236.0 | 15.8031 | 55.381 | 875.197 | 714.545 | 12.0933 | 0.8164 | 0.9407 | 13.818 |
| **6S** | **40856.55** | **22.6290** | **102.8389** | **2327.144** | **1968.057** | **23.7121** | **0.8457** | **0.8980** | **10.189** |

Motor constants: Kv 925, Kt 0.0103236 N·m/A, R_motor 0.03 Ω, R_pack 0.03 Ω,
I₀ 1.5 A (`coupling/sizing_summary.json`).

**ESC:** I_max 102.839 A at 6S → minimum rating **128.549 A**.

**THERMAL — this is a hard limit, not a preference** (`motor_results.json`
`thermal_6s`):

| quantity | value | unit |
|---|---|---|
| copper loss at 6S | 226.3229 | W |
| **steady-state winding temp** | **251.32** | °C |
| ambient | 25.0 | °C |
| **time to 100 °C** | **8.5** | s |
| **continuous current** | **52.950** | A |

At 6S the motor draws 102.84 A against a 52.95 A continuous rating. **Full
power is an 8.5-second burst.** Every T/W claim must be quoted as an 8.5 s
number, which is what `REPORT_INLET_TWR.md` does.

### 3.2 Duct (rotor C era — retained for the area ratios only)

Source: `edf2/fan_design.json`, `edf2/thrust_curve.csv`. **Note: computed on the
87.61 mm / 13-blade rotor C, so its thrust column must NOT be quoted for rotor
A or B.** The area ratios are what survives.

| quantity | value | unit |
|---|---|---|
| duct exit as-drawn | 67.9 | mm |
| duct exit chosen | 56.26 | mm |
| exit area chosen | 2486.0 | mm² |
| exit/annulus retention | 0.521 | — |

### 3.3 Thrust curve, rotor C, 12S (PROVENANCE: NATIVE, superseded geometry)

Retained **only** as the source of the speed-dependence shape. Columns
`T_inst_exit56_N` are for rotor C.

| v (km/h) | rpm | T_bare (N) | T_inst as-drawn (N) | T_inst exit56 (N) | P_shaft (W) | I (A) |
|---|---|---|---|---|---|---|
| 0 | 43243.3 | 40.20 | 20.66 | 30.07 | 3743.0 | 81.2 |
| 100 | 43387.4 | 34.67 | 17.82 | 25.93 | 3590.0 | 77.7 |
| 200 | 43771.8 | 27.48 | 14.13 | 20.56 | 3183.0 | 68.5 |
| 300 | 44446.0 | 18.39 | 9.45 | 13.76 | 2451.0 | 52.3 |
| 400 | 45560.4 | 6.40 | 3.29 | 4.79 | 1184.0 | 25.5 |

---

## 4. THE INLET / THRUST-TO-WEIGHT FINDINGS (PROVENANCE: NATIVE + ANALYTICAL)

Source: `aero3/REPORT_INLET_TWR.md`, all values at rotor A's 6S point.

### 4.1 Duct loss

| K_duct | loss (N) | share of rotor thrust |
|---|---|---|
| 1.00 | **7.421** | **31.3 %** |

### 4.2 The lip is worth 2.04× the whole area change

| change | thrust gain (N) | mechanisms needed |
|---|---|---|
| throat K 1.00 → 0.55 | +3.340 | vanes |
| K 1.00 → 0.30 | +5.195 | vanes |
| K 1.00 → 0.122 | +6.516 | full area match |
| **lip recovery** | **+6.827** | **none — geometry only** |

Per 0.1 of K is worth 0.742 N = 4.5 % of installed thrust. **Ratio of lip gain
to area gain = 2.04×.**

### 4.3 The T/W gap is in the power, not the duct

Power required for T/W = 1.0 (independent of CD₀):

| speed (km/h) | power (W) | vs 6S P (1968 W) | vs 12S P (3444 W) |
|---|---|---|---|
| 0 | 2662.9 | 1.35× | 0.64× |
| 100 | 3455.3 | 1.76× | 0.83× |
| 200 | 4413.0 | 2.24× | 1.06× |
| **250** | **4942.4** | **2.51×** | **1.19×** |
| 350 | 6077.4 | 3.09× | 1.46× |

6S power deficit at 250 km/h = **2974 W**. The duct loss that a perfect inlet
could recover is 7.421 N × 53.37 m/s ≈ 396 W — **under a third of the gap.**

### 4.4 The 8.5 s thermal bound

| configuration | T_inst (N) | a (m/s²) | ΔV in 8.5 s (km/h) |
|---|---|---|---|
| vanes closed | 16.316 | 5.516 | **168.8** |
| vanes open | 19.655 | 6.645 | **203.3** |

### 4.5 Capture area is the real reason for a movable inlet

| speed (km/h) | capture A (mm²) | /A_fan | A_in/A_c | spillage (mm²) |
|---|---|---|---|---|
| 50 | 16357 | 3.840 | 0.26 | −12097 |
| 100 | 8179 | 1.920 | 0.52 | −3919 |
| 150 | 5452 | 1.280 | 0.78 | −1193 |
| 200 | 4089 | 0.960 | 1.04 | +170 |
| 250 | 3271 | 0.768 | 1.30 | +988 |
| 300 | 2726 | 0.640 | 1.56 | +1534 |
| **350** | **2337** | **0.549** | **1.82** | **+1923** |

One fixed 1.00 A_fan mouth is 1.82× oversized at 350 km/h and 3.84× too small at
50 km/h. That — not exhaust velocity — is why a movable inlet helps.

### 4.6 Mass cost of the mechanisms

| mechanism | mass (g) | thrust gain (N) | weight cost (N) | net (N) | T/W after |
|---|---|---|---|---|---|
| vanes | 45 | +3.34 | −0.441 | +2.90 | 0.667 |
| translating lip | 60 | +6.83 | −0.588 | +6.24 | 0.782 |
| sliding duct | 160 | +6.83 | −1.569 | +5.26 | 0.757 |

Baseline T/W at 6S = **0.562** (16.316 N / 29.04 N). **No mechanism reaches
T/W 1.0**, because even a lossless inlet at 6S gives only 0.805.

---

## 5. AIRFRAME GEOMETRY (PROVENANCE: MEASURED, from STL)

Source: `struct/geometry_measured.json`, `wing/v3_metrics.json`,
`struct/summary.json`. **All values at the 0.85 m model scale.**

| quantity | value | unit | source |
|---|---|---|---|
| measured extents | 1596.19 × 390.69 × 849.95 | mm | geometry_measured extents_mm |
| axis convention | x = longitudinal (aft +), y = vertical (up +), z = lateral (span) | — | geometry_measured axis_notes |
| wing root chord | 506.448 | mm | summary.json |
| wing tip chord | 234.985 | mm | summary.json |
| wing root t/c | 0.055097 | — | summary.json |
| wing tip t/c | 0.040011 | — | summary.json |
| wing exposed area | 0.118815 | m² | summary.json |
| canard exposed area | 0.016838 | m² | summary.json |
| fin exposed area | 0.054335 | m² | summary.json |
| wing semi-span exposed | 0.3205 | m | summary.json |
| LE sweep | 39.72 | ° | v3_metrics |
| LE slope | 1.2038 | — | v3_metrics |
| hinge fraction | 0.25 | — | v3_metrics |

### 5.1 Hinge lines (MEASURED by fit)

| surface | x = slope·z + intercept | max residual (mm, full scale) |
|---|---|---|
| aileron stbd | x = 0.068937 z + 3.81675 | 0.000238 |
| flap stbd | x = 0.063156 z + 3.72147 | 0.000115 |

**The quoted single line in `REPORT_V20` (slope 0.06879, intercept 3.91001) is
an approximation, not a measured fit**: the aileron slope agrees to 0.2 % but
its intercept is 93.26 mm forward of the quoted value, and the flap slope
differs by 8.19 %. Use the two fitted lines above.

---

## 6. STRUCTURAL MARGINS (PROVENANCE: NATIVE)

### 6.1 Static margins at 9 g ultimate

Source: `struct/margins_final.json`, `struct/loadcases.csv`.

| case | σ_vm (MPa) | MS PLA | MS PLA z-knock | MS PA-CF | MS PA-CF z-knock |
|---|---|---|---|---|---|
| wing +9 g, VLM basis A | 1.3309 | 36.568 | 21.541 | 51.596 | 30.557 |
| wing +9 g, conservative basis B | 3.3446 | 13.949 | 7.970 | 19.929 | 11.558 |
| canard +9 g | 1.6059 | 30.136 | 17.681 | 42.590 | 25.154 |
| fin lateral CN 1.0 @ 75 m/s | 13.4569 | 2.716 | 1.229 | 4.202 | 2.121 |

**Quote the conservative basis B** for the wing: MS 13.95 (PLA) / 19.93 (PA-CF).

### 6.2 Spar

| quantity | value | unit |
|---|---|---|
| OD | 12.0 | mm |
| ID | 10.0 | mm |
| Z | 87.834 | mm³ |
| σ | 271.620 | MPa |
| MS | 1.209 | — |
| mass | 34.335 | g |
| EI | 36.890 | N·m² |
| GJ | 28.377 | N·m² |

### 6.3 Flutter and divergence — FLUTTER WITHDRAWN (PROVENANCE: NATIVE)

**The flutter clearance that used to stand here is WITHDRAWN.** The speeds
previously tabulated in this section — wing 192.638, canard 393.089, fin
147.424 m/s, with fin margin 1.106 against 480 km/h and a 39.16 °C crossing —
were computed with a negative heave added-mass coefficient in
`beam_model.generalised_aero` (`Lh = -pi*k^2 + ...`). Added mass must increase
effective mass, so the sign was wrong. It was fixed at its owner in round 40
(`Lh = +pi*k^2`), and with the corrected sign the module no longer reproduces
those speeds. None of the old flutter margins may be quoted.

Three findings, recorded in `ROUND39-STATUS.md`, `ROUND40-STATUS.md` and
`round40_resonance_check.json`:

1. The old speeds were never roots of the flutter determinant by the module's own
   criterion. `beam_model.flutter_residual` documents a bar of 1e-3; at the old
   speeds the residual is 1.0e-1 to 1.1e-1, about 100x over.
2. The round-40c "pass" after the sign fix was hollow too: the crossing sat
   0.0000 % from a structural natural frequency, did not move under a 10-1000x
   rho sweep, and had an aero term 5.1e-7 of w^2 M. That is structural resonance,
   not flutter, and it was withdrawn before publication.
3. With the corrected sign the candidate g-crossings are wing 152.432, canard
   342.233, fin 115.338 m/s. Their residuals are 8.7e-2, 9.6e-2 and 1.1e-1 —
   still 87-108x over the 1e-3 bar. They are unqualified candidate crossings,
   not clearance speeds, and the fin candidate is below the 480 km/h design speed
   (ratio 0.865). Do not read any of them as a margin.

What survives is divergence, which is steady (k = 0), independent of the
added-mass sign, and evaluated at the 25 °C reference temperature:

| surface | modes (Hz) | V_flutter (m/s) | V_divergence (m/s) | divergence ratio vs 480 km/h |
|---|---|---|---|---|
| wing | 96.253, 161.277 | WITHDRAWN | 360.785 | 2.706 |
| canard | 261.975, 532.920 | WITHDRAWN | 670.043 | 5.025 |
| fin | 85.933, 141.385 | WITHDRAWN | 266.907 | 2.002 |

**No flutter clearance exists for this airframe.** The aeroelastic discipline is
OPEN, not cleared. A qualified number needs a measured first-torsion mode (tap
test) and a flutter model whose aero term is not 5e-7 of structural inertia.
Full history: `ROUND39-STATUS.md`, `ROUND40-STATUS.md`,
`round40_resonance_check.json`. Gates: `beam_model_test.py`,
`airframe_coupling_test.py`, `verify_coupled_report.py`.

### 6.4 Buckling

| quantity | value | unit |
|---|---|---|
| σ at 9 g | 3.10988 | MPa |
| b_req | 64.3077 | mm |

### 6.5 Rotor structural (rotor C era, `edf2/struct_fan.json`)

| material | blade mass (g) | σ_total (MPa) | FOS |
|---|---|---|---|
| PA-CF (block bound) | 0.805 | 40.84 | **3.43** |
| PA-CF (as-built section) | 0.5447 | 40.84 | 3.54 |
| PLA | 0.846 | 42.49 | **1.18 — fails** |
| 6061-T6 | 1.842 | 82.65 | 3.75 |

**Quote FOS 3.43 (PA-CF block bound) — it is the conservative number.**

Rotor B's own stress block (`edf3/rotor_design.json`) gives blade mass 0.727 g,
centrifugal 423.5 N, root area 27.622 mm², σ_centrifugal 15.33 MPa, σ_bending
11.33, combined 26.66, SF_PLA_flat 2.55, SF_PLA_upright 1.54,
**SF_PACF_upright 0.75 (FAIL)**. Verdict: **print the rotor flat, in PLA.**

---

## 7. PERFORMANCE AND MASS CLOSURE

### 7.1 Scale sweep (`scale/scale.json`, ANALYTICAL)

| span (m) | scale | length (m) | S_plan (m²) | mass (kg) | thrust (kgf) | T/W | v_top (km/h) |
|---|---|---|---|---|---|---|---|
| 0.6 | 0.07996 | 1.127 | 0.2408 | 0.704 | 2.2 | 3.12 | 251 |
| **0.85** | **0.11328** | **1.596** | **0.4832** | **2.0** | **4.97** | **2.49** | **267** |
| 1.2 | 0.15992 | 2.254 | 0.9631 | 5.629 | 10.75 | 1.91 | 278 |
| 1.6 | 0.21323 | 3.005 | 1.7123 | 13.342 | 20.04 | 1.50 | 285 |
| 3.0 | 0.39980 | 5.634 | 6.0197 | 87.95 | 75.17 | 0.85 | 294 |

**T/W falls monotonically with scale; top speed rises only 17 % from 0.6 m to
3.0 m** *at the thrust these rows assume*.

**The 480–497 km/h target is a design gap we intend to close, not a ceiling.**
The scale rows above are computed from a 4.97 kgf thrust estimate at 0.85 m; what
they show is that *that* thrust level is short by 4–8×, not that the airframe
cannot fly fast. Closing the gap is the work: raise thrust per unit drag area
(bigger annulus, higher rpm, more blades, better fan efficiency), cut CD₀ (the
aircraft currently has **no measured drag polar at all** — §9 item 6), or both.
Thrust required at each scale for 497 km/h: 8.6 / 17.3 / 34.4 / 61.1 / 215.0 kgf.
Those are the numbers to beat.

**Update (§2.2.3):** the staged six-motor duct closes at 0.976× drag at
480 km/h (77.195 N against 79.10 N) with both halves of the physics correct, so the
propulsion side of this gap is closed to within the drag uncertainty. The scale
rows above still describe a *single* 4.97 kgf fan, which is not the flight
article; they are retained for the scale argument only.

### 7.2 Mass and T/W closure (`edf/motor_results.json` `mass`)

| item | mass (kg) |
|---|---|
| printed airframe shell | 2.0 |
| motor FMS 3270 | 0.3 |
| rotor (solid PLA) | 0.0226 |
| duct + OGVs | 0.055 |
| ESC 120 A | 0.11 |
| 2 × servo + linkage | 0.045 |
| receiver + wiring | 0.02 |
| battery 6S 3300 45C | 0.405 |
| **total** | **2.9576** |

| gate | value |
|---|---|
| T (rotor A bench) | 23.7121 N |
| **T/W** | **0.8175** |
| T/W needed | 2.0 |
| **shortfall** | **2.446×** |

### 7.3 Battery options (MEASURED table from `motor_results.json`)

| pack | cells | mAh | C | Wh | mass (g) | max A | t_full (min) | t_cruise (min) |
|---|---|---|---|---|---|---|---|---|
| 6S 3300 45C | 6 | 3.3 | 45 | 73.26 | 407 | 148.5 | 1.889 | 5.766 |
| 6S 5000 30C | 6 | 5.0 | 30 | 111.0 | 616.7 | 150.0 | 2.862 | 8.736 |
| 6S 2200 60C | 6 | 2.2 | 60 | 48.84 | 271.3 | 132.0 | 1.259 | 3.844 |

### 7.4 Coupled sizing (`coupling/sizing_summary.json`, NATIVE)

| quantity | value | unit |
|---|---|---|
| safety factor | 1.5 | — |
| AUW | 4.217 | kg |
| servo mass used | 366 | g |
| servo mass allocation | 300 | g |
| **servo mass overrun** | **66** | g |
| sprint energy | 109.5 | Wh |
| cap needed | 3.42 | Ah |
| chosen pack | sprint LiPo 4.0 Ah | — |
| pack mass | 1.225 | kg |
| endurance | 3.5 | min |
| cruise CL | 0.307 | — |
| cruise CD | 0.0297 | — |
| cruise drag | 4.01 | N |
| LiPo specific energy | 145 | Wh/kg |
| **required for 0.75 kg pack** | **202.7** | Wh/kg |

---

## 8. FLIGHT CONTROLS (PROVENANCE: NATIVE)

Source: `controls/rollup.json`, `controls/servo_choice.json`.

### 8.1 Architecture

6 servos: 2 aileron/elevon, 2 flap, 2 canard. **The canard cannot be slaved to
the elevon mix** — `aero/trim.json` gives `elevon_deg` and `canard_deg` opposite
signs above 20 m/s, so it needs its own channel and servo pair. 8-channel
rx/TX is the practical minimum.

### 8.2 Hinge moments

**The 480 km/h design point** — the number the structure must be sized to, because
the goal is to fly there. Current thrust-limited V_max is ≈ 360 km/h, so this is
the target we are working towards, and the servo/pushrod/pin sizing below is
sized against **this** column, not against the lower envelope:

| surface | 15° (N·m) | 25° (N·m) | 25° (kg·cm) |
|---|---|---|---|
| aileron | 0.8719 | 1.4518 | 14.804 |
| flap | 2.1917 | 3.6489 | 37.208 |

Envelope reachable at today's thrust level (a **waypoint**, not a limit — the
mechanism sizing must survive the 480 km/h column above):

| surface | M (N·m) | M (kg·cm) | at (km/h) | δ (°) | req SF1.5 (kg·cm) |
|---|---|---|---|---|---|
| aileron | 0.49133 | 5.0101 | 360 | 15 | **7.5152** |
| flap | 0.09599 | 0.97884 | 90 | 18.75 | **1.4683** |

### 8.3 Leverage trade

| ratio | servo needed, aileron (kg·cm) | servo needed, flap (kg·cm) |
|---|---|---|
| 1.0 | 7.5152 | 1.4683 |
| 1.5 | 5.0101 | 0.9788 |
| 2.0 | 3.7576 | 0.7341 |
| 2.5 | 3.0061 | 0.5873 |
| 3.0 | 2.5051 | 0.4894 |

### 8.4 Roll rate — **roll rate limits, not hinge moment**

| case | roll rate (°/s) | time to 90° bank (s) |
|---|---|---|
| 360 km/h, 15° | 317.6 | 0.28 |
| 360 km/h, 25° | 529.3 | 0.17 |
| 288 km/h, 15° | 254.1 | 0.35 |

Cl_p = −0.45/rad is **ASSUMED**, not a VLM result; p scales as 1/Cl_p so a 20 %
error in Cl_p is a 20 % error in p. Section Cl capped at 0.90. The +20 %
planform raises aileron hinge moment 20.07 % (4.173 → 5.010 kg·cm), absorbed by
a 2:1 lever. **Aileron throw should be reduced or rate-limited in the TX, not
the servo upsized.**

### 8.5 Pushrod

Load 17.998 N (flap envelope, SF 1.5, through an 8 mm horn), 120 mm run.

| material | d (mm) | P_cr (N) | margin |
|---|---|---|---|
| steel piano wire | 1.0 | 6.73 | 0.37 — **BUCKLES** |
| steel piano wire | 1.5 | 34.06 | 1.89 |
| steel piano wire | 2.0 | 107.66 | 5.98 |
| carbon rod | 2.0 | 37.68 | 2.09 |
| carbon rod | 3.0 | 190.76 | 10.60 |

**1.5 mm steel piano wire or 2.0 mm carbon rod. 1.0 mm steel buckles.**

### 8.6 Hinge pins — the aileron is the binding surface

| surface | wall model (mm) | max printable bore (mm) | max pin (mm) |
|---|---|---|---|
| aileron stbd | 0.8772 | 0.7018 | **0.5518** |
| flap stbd | 1.6237 | 1.2989 | 1.1489 |

| pin (mm) | bore needed (mm) | fits aileron | fits flap |
|---|---|---|---|
| 0.5 | 0.65 | **yes** | yes |
| 0.8 | 0.95 | **no** | yes |
| 1.0 | 1.15 | **no** | yes |
| 1.2 | 1.35 | **no** | no |

**A 0.5 mm pin is the only size that fits the aileron.** The two surfaces
cannot share a pin size unless the aileron is thickened. Print the bore
UNDERSIZE (0.10–0.15 mm under nominal) and drill to size; never print a 0.5 mm
bore expecting a bearing fit.

### 8.7 Electrical

| quantity | value | unit |
|---|---|---|
| servos | 6 | — |
| I_stall ASSUMED | 1.2 | A each |
| peak | 7.2 | A |
| BEC recommended | 9.36 | A |
| rail | 6.0 | V |

### 8.8 Battery from the control side (conflicts with §7.3 — see §9)

| quantity | value | unit |
|---|---|---|
| η ASSUMED | 0.55 | — |
| drag_cruise ASSUMED | 8.0 | N |
| P_cruise | 1454.5 | W |
| P_climb | 2000 | W |
| energy | 113.64 | Wh |
| pack needed (20 % reserve) | 136.36 | Wh |
| pack mass at 200 Wh/kg | 681.8 | g |
| struct allocation | 405 | g |
| **overrun** | **276.8** | g |

---

## 9. OPEN CONTRADICTIONS AND UNKNOWNS

These are **not** resolved. Do not quote a number that depends on them as if it
were settled.

1. **Two rotor diameters (the big one).** Rotor A is 78.1 mm and is what every
   BEMT/thrust number was computed on. Rotor B is the 92 mm STL that actually
   exists and has **never been solved**. An 84.9 mm duct cannot hold a 92 mm fan.
   Resolve by either (a) solving rotor B and re-running every EDF number, or
   (b) declaring A the flight rotor and rebuilding the STL to 78.1 mm. **Until
   this is resolved, every thrust number in this file is rotor A's.**

2. **T/W three ways.** 0.8175 (`motor_results.json`, rotor A bench, 2.96 kg AUW)
   / 0.562 (`REPORT_INLET_TWR`, 6S, 29.04 N weight) / 2.49 (`scale.json`,
   analytical scale estimate). The first two differ by airspeed and duty; the
   third is an estimate that does not share an AUW. **Use 0.8175 for the bench
   article and 0.562 at 6S flight.**

3. **Three wetted areas.** 1.4496 / 1.5868 / 1.6719 m² are all in the programme.
   Unreconciled.

4. **Servo mass.** Allocation 45 g (`struct`), allocation 300 g and actual 366 g
   (`coupling`), per-servo budget 11.25 g (`servo_choice`). The 45 g figure
   assumes four 11.25 g servos; the coupling study used much larger ones.

5. **Battery.** `motor_results` has three measured-format packs (271–617 g);
   `coupling` assumes a 4.0 Ah sprint pack at 1225 g; `servo_choice` derives
   681.8 g from a 200 Wh/kg assumption. **Pack chemistry and cell count are an
   owner decision** and set stall speed, pack mass and the whole hinge-moment
   case.

6. **No 3-D CL/CD exists.** The aero mesh produces no usable lift/drag
   coefficient, so every drag number here is either ANALYTICAL or ASSUMED.

7. **Drag at cruise is quoted as 8.0 N (ASSUMED) in `servo_choice` and 4.01 N
   (NATIVE) in `sizing_summary`.** These cannot both be right.

8. **480 km/h is the design target. As of round 60 the drag basis is the
   buildable R-01-compliant airframe's 56.31 N (band 55.34–56.88 N), NOT the
   1.596 m body's 79.10/79.35 N** — so the +20 % requirement is 67.57 N and the
   2.7 kW / 2 × 81.0 mm walled-fit pair makes 79.81 N at η 0.90 (+41.7 %), or
   75.86 N at the measured η 0.85 (+12.3 %). C1 is MET on paper. The earlier
   "77.195 N against 79.10 N = 0.976×" statement belongs to the 1.596 m body and
   is retained only as that body's history. **C1 is not the envelope.** Round 60
   closed the steady-state motor/ESC thermal and the control/strength analyses
   but the envelope is still NOT met: C4.temperature FAILS on the **pack**
   (60 °C at 35.4 s on 8.1 Ah / 45.3 s on 9.16 Ah → 2.7 kW is a burst, not
   cruise; sustained 2.7 kW needs r_pack ≤ 0.0143 K/W, a liquid cold plate;
   `round60_sustained_point.json`), C4.electrical FAILS because R-12 50 A /
   R-13 60 A are exceeded (60.81 A nominal / 61.69 A sag at 2.7 kW; the 70 A
   closure ESC itself passes), C4.control_authority PASSES only with the 2:1
   lever + 10° flap limit and yaw is SIZED-not-built, C4.strength is RUN with
   the local root fillet UNVERIFIED, and C2/C3 are UNKNOWN (one-way CFD→beam
   only; `round60_fsi_result.json`). One real RANS run at 480 km/h measured
   82.50 N drag (+46.5 % over the 56.31 N basis) with y+ mean 734 and stopped at
   953/2000 iterations, so C1 is not safe until drag is reconciled. The earlier
   22.10 N / 3.58× shortfall is retired (it held mass flow fixed at its static
   value). The 78.471 N / 0.992× figure is retired too: it came from an
   incompressible nozzle model applied to total pressure (§2.2.3). Note also that
   §2.2.3 shows the answer is set by power and exit area — the blades move it by
   0.01 % — so blade work will not close this gap; power or nozzle area will.
   Nobody should write "unreachable" in this repo; write the shortfall and the
   lever. The levers that remain are CD₀ (needs a real solver polar) and, if a
   margin is wanted, higher per-motor power, which raises T/W rather than
   lowering it (§2.2.2 cap sweep).

9. **The canard has no hinge geometry** — the v20 cut contains 4 wing plates +
   4 horns and no hinged canard surface, so its hinge moment cannot be measured.

10. **The rotor geometry changed (§2) and the reports were not re-run.**

---

## 10. WHAT THIS FILE DOES NOT CONTAIN

Stated plainly so nobody assumes coverage:

- CAM output. **EXISTS** for all three blades: `edf2/cam/stage{1,2,3}_{A,B}.nc`,
  two setups per blade, 0 gouges on all six, contact 1.00, pair coverage
  0.9726 / 0.9699 / 0.9672. Gated on the PAIR because a single 3-axis setup
  can only reach the face it looks at (~0.50 alone by construction).
- Mould geometry. **EXISTS**: `edf2/molds/`, two-piece matched cavity plus
  male formers, 6 STEP + 6 STL + receipt. Enclosure 0.9980 / 0.9988 / 1.0000
  with disjoint holdout sets at 0.9968 / 0.9984 / 0.9996, control rejection
  0.032/0.027/0.027, closed-pair interference 0.000000 mm³, every half
  re-imported from the delivered STEP as exactly one valid solid.
- Thermal network for motor/ESC/pack. **NOW EXISTS** (`edf2/code/thermal_network.py`,
  receipt `edf2/code/thermal_network.json`): four coupled nodes
  (winding, stator, ESC plate, pack) integrated with Q_i(t) taken from the
  electrical solve, so copper, ESC and pack losses all share one current.
  See §2.2.4. The 8.5 s / 251.32 °C figure in §3.1 is a single lumped
  copper-loss estimate and is superseded by it for the ordering question.
- No qualified flutter clearance. An airframe-level coupled run exists
  (`edf2/code/airframe_coupling.py`, `REPORT_COUPLED_AIRFRAME.md`), but its
  flutter determinant fails the module's own 1e-3 residual bar on every surface
  and the model has no body-freedom mode. §6.3 withdraws the old flutter table;
  divergence is the only aeroelastic result that survives.
- No whole-airframe CFD result with CL/CD.
- No pyCycle result has been promoted into this file: the deck exists
  (`edf3/edf_cycle.py`, `edf3/edf_map.py`, self-test green) but its fan map is a
  **SURROGATE** and its only validated output is rotor A's 6S point, which must
  agree with BEMT 23.72 N before anything is quoted. See §11.

---

## 11. pyCycle CROSS-CHECK (PROVENANCE: NATIVE, surrogate map)

`edf3/edf_cycle.py` + `edf3/edf_map.py`, self-test 17/17.

| quantity | pyCycle | BEMT | agreement |
|---|---|---|---|
| net thrust (N) | 23.920 | 23.737 | **0.8 %** |
| mdot (kg/s) | 0.2783 | 0.2688 | 3.5 % |
| Vj (m/s) | 113.18 | — | — |
| PR | 1.0745 | — | — |
| Tt rise (K) | 7.0405 | — | — |
| throat area (mm²) | 2014.5 | — | — |
| energy check | 1969.2 W vs 1968.1 W imposed | — | 0.06 % |

The two models are independent (blade-element vs thermodynamic nodal), so 0.8 %
agreement on net thrust is genuine corroboration. **The fan map is a SURROGATE**
— pyCycle's high-bypass turbofan map rescaled affinely from 803.56 lbm/s to
0.6135 lbm/s — and must never be quoted as measured EDF performance.

**A units trap worth recording:** pyCycle works entirely in US customary
(degR, psi, ft/s, lbm/s, Btu/lbm) as its own metadata declares. Reading an
un-united variable returns `518.67` for ambient temperature — which looks like a
plausible hot day and is really 288.15 K. That error propagated into a 1.8×
"energy imbalance" before it was caught. **Every pyCycle read in this programme
must pass explicit units**, and the self-test asserts 288.15 K ± 1 K.

---

*End of master. Update this file in the same commit as the code that changes a
number.*
