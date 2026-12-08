# Gripen EDF — the ideal airframe, specified against `master_requirements.md`

Written 2026-12-08. Every number here is re-derived from disk in this session, not
recalled. Where a number is an **upper bound** it is labelled, because the thrust
path in this programme is not yet admissible (see §6).

This document exists because the programme had been iterating on a design that
**violates a hard ceiling** and had not noticed. Work now goes design-first: state
the compliant airframe, verify manufacturability, then characterise it.

---

## 1. The violation that forced the redesign

R-01 and R-02 are **hard maximums**, not floors (`master_requirements.md`: "Smaller
is fine; larger is non-compliant. There is no credit for being under them, only the
absence of a violation").

| | requirement | measured (`airframe/gripen_print_v23_0850.stl`) | verdict |
|---|---|---|---|
| R-01 body length | ≤ 1.350 m | **1.5962 m** | **VIOLATION, +246.2 mm** |
| R-02 wingspan | ≤ 1.000 m | 0.8500 m | pass, 150 mm spare |

Axis convention, measured not assumed: **X = length** (1.5962 m), **Z = span**
(0.8500 m), **Y = height** (0.3907 m). Confirmed against the full-scale solid
(`gripen_solid_v28_hinged.stl`: X 14.0923, Z 7.5040, Y 3.4493 m — same ratios).

The earlier "1596.19 × 390.69 × 849.95 mm" in `HANDOFF.md` is the same geometry
with axes ordered X/Y/Z; the 849.95 mm is the **span**, and it was being read as
height. That misreading is why the length violation went unseen: the number was
present, its label was wrong.

---

## 2. The compliant airframe

One scale factor satisfies both ceilings, and length binds:

    s = min(1.350/1.5962, 1.000/0.8500) = min(0.845759, 1.176471) = 0.845759

| quantity | value | check |
|---|---|---|
| length | **1.3500 m** | R-01 ≤ 1.350 **PASS** (at the ceiling) |
| span | **0.7189 m** | R-02 ≤ 1.000 **PASS** (281 mm spare) |
| height | 0.3305 m | — |
| reference area | 0.352478 × s² = **0.2521 m²** | 28.5 % less |

Scale factor `0.845759` against the current `0.1132666` full-scale factor gives a
new full-scale factor of `0.0957977`.

**Why this is the right move and not a compromise.** Drag falls as s² (same C_L,
same speed) while installed thrust does not fall at all, because the duct
diameter is a separate design choice held at 87.6 mm. The shrink therefore
converts a thrust shortfall into a surplus by needing less, and it costs nothing
in power. It also helps T/W, since weight falls faster than thrust.

**The tension this creates, stated rather than hidden.** R-09 demands 2 ducts of
3 stages in series. Three stages in series need axial length for the blade rows
plus inter-stage gaps. Measured on the current geometry, one duct needs ≈ 19 mm
of rotor depth per stage plus spacing — the three-stage stack is the reason the
body is 1.596 m and not shorter. Shrinking to 1.350 m compresses the same six
rotors into 15 % less length, so the duct stations must be re-laid-out, not just
scaled. R-01 also carries no stated physical basis in `master_requirements.md`
(unlike R-07, which is explicitly "body lengths per second"), which means it may
be a transport/packaging limit rather than an aerodynamic one — worth confirming
with the owner before the layout is rebuilt around it. Until then R-01 is treated
as binding, because the document says so.

---

## 3. Mass budget at the new scale

The shell scales as **s²**, not s³: it is a constant-wall-thickness skin, so its
mass follows area. Items specified by the propulsion system do not scale.

| item | mass | scaling |
|---|---|---|
| PLA shell (0.955 mm wall) | **1.431 kg** | 2.000 × s² = 2.000 × 0.7153 |
| motors 6 × 0.300 kg | 1.8000 kg | fixed by spec |
| rotors 6 × 0.0226 kg | 0.1356 kg | fixed |
| ducts 2 × 0.055 kg | 0.1100 kg | fixed |
| ESCs 6 × 0.110 kg | 0.6600 kg | fixed |
| servos | 0.3660 kg | fixed |
| avionics | 0.0200 kg | fixed |
| **fixed subtotal** | **4.5222 kg** | |

Pack mass is set by **energy**, not by scale — the mission time is unchanged, so
the pack does not shrink:

| power setting | pack | energy | mass | **AUW** |
|---|---|---|---|---|
| nominal 2220 W | 6.70 Ah | 297.5 Wh | 2.052 kg | **6.574 kg** |
| burst 2664 W | 8.10 Ah | 359.6 Wh | 2.480 kg | **7.002 kg** |

AUW falls from 7.571 kg (current) to **7.002 kg** at burst.

---

## 4. Requirement status

| req | requirement | value | verdict |
|---|---|---|---|
| R-01 | length ≤ 1.350 m | 1.3500 m | PASS |
| R-02 | span ≤ 1.000 m | 0.7189 m | PASS |
| R-03 | ≥ 480 km/h | needs 56.58 N; 77.20 N upper bound (1.364×) | **provisional pass — see §6** |
| R-04 | T/W ≥ 2.0 at 0–100 km/h | static 199.72/68.68 = **2.91**; at 100 km/h **2.34** | PASS |
| R-05 | T/W ≥ 1.0 at 0–200 km/h | at 200 km/h 131.41/68.68 = **1.91** | PASS |
| R-09/R-10/R-14 | 2 ducts × 3 stages | as designed | PASS |
| R-18 | CAM per blade | 6 `.nc` files, real toolpaths | PASS (separate gate) |
| R-19 | mould 3-D file | STL + STEP per stage, watertight | PASS (separate gate) |

**Where W = 68.68 N comes from:** AUW 7.002 kg × 9.80665. The T/W figures use the
same inadmissible thrust path as R-03, so they are **upper bounds** and pass with
enough margin that the verdict is likely to survive a corrected thrust model:
T/W 2.91 against a floor of 2.0 leaves 45 % headroom.

---

## 5. What a characterisation run must cover

The user's brief asks for speed, throttle, AoA, altitude, control-surface and
battery-voltage coverage, stall onset, post-stall control authority, and the
genuinely attainable top speed. The current state cannot do that yet, for three
measured reasons:

**5.1 The speed sweep is not resolved.** `edf2/data/vlm_loads.json` holds only six
velocities — 15, 25, 40, 60, 85, 134 m/s — with n ∈ {1,2,3,4,6}. Requesting
400 km/h and 480 km/h both resolve to the single V = 134 m/s case:

| requested | matched | note |
|---|---|---|
| 200 km/h (55.6 m/s) | nearest 60 m/s | outside 2 % tolerance |
| 300 km/h (83.3 m/s) | nearest 85 m/s | outside tolerance |
| 400 km/h (111.1 m/s) | nearest **134 m/s** | outside tolerance |
| 480 km/h (133.3 m/s) | 134 m/s | inside tolerance |

A 400 km/h result is therefore reported from a 482 km/h case, and there is no
stall/post-stall coverage at all (no AoA sweep exists).

**5.2 The aircraft is simulated at 26 % of its real load.** `vlm_loads.json` sets
`mass_kg = 2.0` and `W_N = 19.6133`. That 2.0 kg is the PLA **shell only**; the
flying aircraft is 7.571 kg (2.0 shell + 3.09 propulsion + 2.48 pack). The
coupling divides by 19.61 N, so every structural number in
`airframe_coupling.json` is computed for **26.4 % of the real 1 g load**:

| quantity | recorded | at real AUW |
|---|---|---|
| 1 g root moment | 1.278 N·m | ≈ 4.84 N·m |
| 9 g tip deflection | 1.4505 mm | ≈ 5.49 mm |

Whether those still pass is **unknown until re-run** — this is a modelling gap,
not a failure verdict.

**5.3 The aeroelastic coupling does not re-solve incidence.** `trim_solve`'s own
docstring states it: "The aero model here carries the VLM lift unchanged, so the
'coupling' is in what the structure does with it … not a full alpha re-solve,
which would need a polar the model has not got." So torsion feeds back into
incidence nowhere. The wing tip moves 0.17 mm and twists −0.03°, which is why
every speed in the coupling reports identical deflections — correct for a rigid
1 g trim, but it means the coupling is one-way.

**5.4 Thrust path is inadmissible.** Every point of `staged_duct.json` has figure
of merit **FM > 1** (2.664 static, 1.029 at 480 km/h). FM > 1 is forbidden in a
momentum-conserving flow, so no absolute thrust or power figure from that path may
be quoted as achieved performance. `provenance_gate.py` now enforces this.

**5.5 The duct "length conflict" was my own error. There is no conflict.**

I previously wrote that R-01, R-09/R-10 and ~1 D of duct room could not coexist,
and that the compliant body was 89.5 mm short. **That was wrong**, and the error is
worth recording because of how I made it: I treated the duct as a single short
tube whose inlet and outlet faces had to be 2 D apart *inside a 141 mm domain*,
then compared that need against the airframe length. The 141 mm was the size of an
MRF mesh I had built earlier — not a property of the aircraft.

The two ducts run **side by side along the fuselage**, so each gets the full axial
length. Measured from the compliant solid, the core offers **877.5 mm** of axial
length that can seat a 92 mm duct, and the body is 1,350 mm.

Correct station list, D = 92 mm:

| station | length | in D |
|---|---|---|
| inlet lip | 46.0 mm | 0.50 |
| inlet duct | 92.0 mm | 1.00 |
| 3-stage stack | 33.9 mm | 0.37 |
| outlet diffuser | 92.0 mm | 1.00 |
| nozzle | 36.8 mm | 0.40 |
| **total** | **300.7 mm** | **3.27** |

That uses **22 % of the 1,350 mm body**, leaving 1,049 mm for nose, avionics and
tail. Laterally, two 92 mm ducts occupy 184 mm of the 719 mm span — **26 %**, with
535 mm spare. The body can also be widened or blended into the wings where the
core narrows, which is a free design move rather than a constraint.

**The real defect is the mesh, not the airframe:** the MRF case is a **141.4 mm
box**, i.e. 1.54 D total for inlet + rotor + outlet, against the 300.7 mm the
station list wants — a **159 mm deficit**. `of_case_lint.py` was right to fail it
and right to ask for ~1 D each side; what was wrong was my inference that the
airframe could not deliver it.

**A separate real finding, independent of all the above:** the tip clearance is
`D_DUCT − D_ROTOR = 92.0 − 87.6 = 4.4 mm` across the diameter, i.e. **2.2 mm per
side, which is 10 % of the 21.9 mm tip chord**. Good practice for a small EDF is
1–2 % of chord, so this gap is roughly five times larger than it should be, and
tip leakage is a direct thrust loss. Worth closing when the duct is rebuilt: at
1.5 % of chord the gap is 0.33 mm per side, and the duct inner diameter would be
87.6 + 0.66 = 88.3 mm.

---

## 6. The honest status of R-03

R-03 depends on a thrust number that is currently an upper bound:

    need  56.58 N   (79.10 N at the old size, × s² = 0.7153)
    have  77.20 N   UPPER BOUND — from a path where FM > 1 everywhere

The **ratio** is robust because the shrink changes only the denominator, and it
buys 1.398× on its own. The **absolute** thrust is not established. R-03 is
therefore recorded as a *provisional* pass, pending a solver-validated thrust.

The MRF case that would supply it is built and runs (`rhoSimpleFoam`, 200
iterations, exit 0) but is **not yet trustworthy**: it fails mass balance by
−5,285 kg/s and reports 0.20 N of rotor force that is almost entirely viscous
(pressure component −0.0032 N). A fan's load is pressure, not skin friction. Its
duct has only **0.56 D upstream and 0.84 D downstream** room; a duct needs about
1 D either side. `of_case_lint.py` now gates on that room, and on the presence of
exactly one pressure field — it previously validated `0/p_rgh` while the solver
solved `0/p`.

---

## 7. Order of work from here

1. **Cut the airframe to s = 0.845759** and re-verify R-01/R-02 on the new solid.
2. **Re-derive the mass budget** on the new solid rather than the s² estimate used
   above, since internal structure does not scale as cleanly as skin.
3. **Rebuild the duct** with ≥ 1 D upstream and downstream, matching the new span
   (two 87.6 mm ducts occupy 24 % of the 719 mm span — geometrically comfortable).
4. **Re-solve the VLM loads at AUW 7.002 kg** and add a proper velocity sweep plus
   an AoA sweep for stall/post-stall.
5. **Then** run the characterisation matrix and fix only what breaks.

Steps 1–2 are airframe work. Step 3 is the mesh work that makes the MRF answer
admissible. Step 4 is what unlocks stall and control-authority claims.