# ITERATION 2 — the fix list

Written 2026-12-09 01:05 (Asia/Calcutta) after the owner's review. This is the
authoritative work list. **Mechanical comes first, then aero, then the rest** —
no aero number is worth refining while the blades cannot stay on the hub.

Ordering rule the owner set: *always include mechanical, aero and other basics
before moving to the next thing.* So each numbered item is done and verified
before the next begins, and every item ends with a **verified by** line naming
the evidence that closes it — not a claim.

Status key: `[ ]` open, `[~]` partial, `[x]` done and verified.

---

## PART A — MECHANICAL (blocks everything else)

### A1. Blade-to-hub attachment does not exist `[~] REQUIREMENT QUANTIFIED`

**Observed, not inferred.** In `edf2/geometry/staged_stack.png` the blades are
thin plates that simply touch a smooth conical spinner. Measured on
`stage1_rotor.stl`: **0 of 292 290 vertices lie within 0.1 mm of the hub radius.**
There is no root platform, no fillet, no dovetail, no bond line, no fastener —
no surface through which load can enter the hub.

Consequence: the only load path is incidental contact. At 45 500 rpm that is not
a joint, it is a fracture initiation site.

**Fix:** give every blade a real root — root platform (a stub that seats on a hub
disk), a fillet of at least 1.5 mm radius from blade to platform, and a defined
retention method (bonded + mechanical shoulder, or a dovetail slot). The hub gets
a disk with per-blade sockets, a bore, and a boss for the shaft.



**QUANTIFIED 2026-12-09** (`blade_root_stress.py`): the root fails on BENDING,
not tension -- 188.6 MPa bending vs 14.8 MPa tension, 12.7x. Combined peak fibre
203.46 MPa. No fillet in 0.3-3.0 mm clears SF 1.5 against CFRP woven (best is
3.0 mm -> 537 MPa -> 1.12x). **The fix is a root PLATFORM, not a bigger fillet:**
Z = c*t^2/6 is quadratic in t, so the requirement is root thickness >= 3.02 mm
(1.50x the current 2.01 mm) with a 1.0 mm fillet -> peak 360 MPa -> SF 1.67.
At 2.0 mm fillet the requirement eases to 2.62 mm thickness (1.30x).
Against PA-CF the margin is 0.29x and PLA 0.17x, so if the blade is printed
rather than laid up it fails outright -- and the mould receipt states no material
(A5), so this cannot yet be closed either way.

**Verified by:** vertex census showing a continuous attachment footprint on the
hub (not zero), the root thickness measured off the exported solid at >= 3.02 mm,
a fillet radius >= 1.0 mm measured on the solid, and a Section-1 render that
shows the root as a solid feature.

### A2. Hub is geometrically illogical `[ ] CRITICAL`

A conical spinner cannot carry blade bending or centrifugal load: it has no disk,
no radial stiffness, no attachment features. `stage1_rotor.stl` also has a
**units inconsistency** worth resolving first — it reports a radial extent of
2 500 .. 45 493 mm while the blade is 13 .. 43.8 mm, so it is very likely in
micrometres while `stage1_blade.stl` is in metres. Resolve before any FEA.

**Fix:** hub disk of adequate radial depth (inner bore to blade root), with the
spinner as a separate fairing that carries no structural load.

**Verified by:** a stated bore/disk/root radius triple, and a mass for the hub
consistent with its volume × density.

### A3. Stress vs allowable is never computed anywhere `[ ] CRITICAL`

Verified by grep: no `yield`, `allowable`, `MPa`, or `safety_factor` check exists
in `airframe_coupling.py`, `airframe_coupling_test.py` or `thermal_network.py`.
The programme has computed deflections and flutter margins but has never asked
whether a part survives.

First estimate (mine, this session): centrifugal root force **801.6 N** per blade
at 45 500 rpm (m = 1.243 g, r_cg = 28.4 mm), giving **18.6 MPa** average tensile
stress over a 43.2 mm² root section. That is 32× margin against CFRP quasi-iso
(600 MPa) — so *the average stress is not the problem*. The problem is (a) the
stress concentration at a plate-to-cone junction, which is singular and can be
10–50× the average, and (b) that no FEA exists to find it.

**Fix:** a mechanical FEA of one sector (blade + root + hub disk) under
centrifugal + bending + torsional load, run at the full 45 500 rpm, with material
allowables for CFRP and a stated safety factor. Grid-refine the fillet until the
peak stress converges.

**Verified by:** peak stress at the fillet vs allowable, with a convergence study
(showing the peak is resolved, not mesh-dependent), and a pass/fail against SF.

### A4. No blade vibration / Campbell check `[ ]`

The brief asks for 45 500 rpm operation; nothing checks blade natural frequencies
against the 7-per-rev (or 6-blade) excitation. Centrifugal stiffening raises the
first flap frequency, so this is a rotating-frame calculation.

**Fix:** first bending and torsion modes from the FEA, Campbell diagram vs rpm,
separation from harmonics.

**Verified by:** mode frequencies and their margin to the nearest engine order.

### A5. Root fastener / bond joint not defined `[ ]`

No adhesive, no bolt, no clamp is specified anywhere. The carbon moulds imply a
bonded CFRP part, so the joint is a bond line — which needs an overlap length and
a shear strength.

**Fix:** state the joint (adhesive type, overlap area, surface prep) and check the
bond in shear against a stated allowable with a knock-down for peel.

**Verified by:** bond shear stress vs allowable, with overlap length stated.

---

## PART B — AERO

### B1. Aeroelastic model omits the blades and duct entirely `[ ] CRITICAL`

`COMPONENTS` in `airframe_coupling.py:101` is exactly
`wing, canard, fin`. No blade, no hub, no duct. So the coupled run *could not*
have caught A1/A2/A3, and the owner's question had the answer "no, it structurally
cannot see them".

**Fix:** extend the coupled model to include the rotating assembly, or state
explicitly (and in the report) that it is a fixed-wing model only and the rotor
is a separate analysis. Either is defensible; silence was not.

**Verified by:** the component list in the output, and a report section naming
what is and is not coupled.

### B2. Coupled solve must return CL and CD of the deformed aircraft `[~] DONE AS d_alpha/d_CD`

Owner's requirement. Today the coupling reports lift *ratio* and tip
displacements; it never returns the CL and CD of the aircraft **as deformed**.
That is the number that matters: elastic twist changes the spanwise loading and
therefore both coefficients.

**Fix:** after the aeroelastic loop converges, evaluate CL and CD on the
**converged deflected shape** (twist + flap + lag applied to every panel), and
report them alongside the rigid values, with the delta.

**DONE 2026-12-09** (`deformed_coefficients.py`). First I PROVED the gap: the
shipped CL equals W/(qS) to 8 decimal places, so it is a lift REQUIREMENT and
deflection cannot appear in it by construction. Then I found the original
framing in this item was wrong: at fixed weight and speed the airplane's CL is
fixed by physics, so a dCL would be a modelling error, not a result. What
deflection actually changes is the alpha needed, the CD at that CL, and the
stall margin — and that is what is now reported.

RESULT on the real 7.003 kg aircraft: wing tip twists −0.097 to −0.100 deg
(nose-down washout), elastic trim costs **+0.083 to +0.086 deg of alpha**, and
CD rises by **0.01 % to 0.89 %** (largest at 200 km/h where CL is highest).
Stall margin stays above 18.4 deg everywhere, so washout is not stalling the
aircraft. The penalty is small, but it is now computed rather than assumed, and
it was invisible before.

**Verified by:** the CL=W/(qS) ratio check (1.00000000) proving the gap existed,
monotone nose-down twist at every cruise point, positive d_alpha, positive but
sub-2 % d_CD, and a positive stall margin. CAVEAT: the e_eff penalty
coefficient (0.5) is a modelling choice, not fitted, so read d_CD as an
order-of-magnitude rather than a certified increment — stated in the JSON
provenance, not hidden.

### B3. Post-stall CL was frozen at CLmax `[~] PARTIAL FIX IN PROGRESS`

Found and fixed in both copies of the post-stall law (`airfoil.py`, the vector
form near line 173 and the scalar form near line 254): the
`sin(2a)/sin(2·a_stall)` ratio exceeds 1 for a section stalling at 10.75°, so
`clip(...,0,1)` pinned CL at exactly 1.16906 from 11° to 79°. That made
post-stall control authority identically **zero** — a confident, false answer.

Still to do: confirm the fix applies on **both** paths, add a regression test
that CL decays monotonically after stall and that deflecting the surface changes
CL post-stall, then compute the actual post-stall control-authority envelope.

**Verified by:** a test that fails on the old formula and passes now; a
monotone-decay assertion; a non-zero post-stall authority number.

### B4. Drag build-up decomposed, and the ranking is the answer `[~] DONE`

Owner's point, and correct: at 400+ km/h CD dominates everything.

**CORRECTION TO THIS ITEM, 2026-12-09.** I wrote that no build-up exists and that
0.0206 had been "propagated, never decomposed". The first half was WRONG: a real
build-up IS documented at HANDOFF.md:39-42 (1.5868 m² wetted, fully turbulent
Cf = 0.074/Re^0.2 at Re 1.42e7, cross-checked against the 0.01237 skin-friction
floor at ratio 1.51, inside the 1.2–2.2 band a real build-up occupies). What was
genuinely missing is DECOMPOSITION — one lumped number cannot tell you what to
change.

**DONE** (`drag_buildup.py`). Hoerner/Raymer component build-up on the documented
wetted area. Independent validation: it lands at **CD0 0.02042 vs the documented
0.02060**, a 0.9 % agreement from form factors chosen without fitting.

RANKING — this is what to attack at 400+ km/h:

    fuselage                      31.2 % of CD0
    duct external                 20.7 %
    wing                          14.6 %
    nacelle/throat                13.5 %
    other (gears, gaps, aerials)  11.2 %
    canard 5.1 %, fin 3.7 %

So **52 % of parasite drag is fuselage plus duct exterior**, and the two are the
same kind of fix (fairings, junction sealing, form refinement). On the compliant
area at 480 km/h: parasitic CD 0.02853 + induced 0.00011 = CD 0.02865, drag
78.65 N. Each 5 % parasite reduction buys **3.92 N**; 10 % buys 7.83 N; 20 % buys
15.67 N — against a thrust margin that is currently negative, which is the whole
argument for caring about CD.

**A FINDING WORTH MORE THAN THE RANKING: the drag FORCE is right and the CD is
not.** The coupling's polar uses S_ref 0.3523 m² (aero/trim.json model scale)
while the compliant aircraft's exposed area is 0.2521 m² — a 40 % error. But
q·S·CD cancels: S is 1.397× too large and CD 1.390× too small, so the newton
figure agrees to 0.5 % (79.06 vs 78.66 N) while the coefficients differ by 39 %.
Consequence, now pinned by a check: **every CD in this repo is on the 0.3523 m²
basis and is not comparable to an outside CD without converting by 1.954.** Quote
newtons, not CD, across bases. The coupling was left numerically untouched so
existing outputs stay reproducible, with the discrepancy annotated at the constant.

**Verified by:** reconciliation to the documented CD0 within 0.9 %, the 10 %
allowance band, positive wetted fractions, the apportionment summing to the used
wetted area, and the cancellation invariant. LIMIT: the per-component wetted
fractions are an engineering apportionment, NOT measured — `geometry_measured.json`
has exposed areas for the lifting surfaces only. Measuring per-component wetted
area off the solid (or a CFD pressure integration) is still outstanding, and until
it is done the fractions should be quoted as an apportionment, not as facts. The
reduction scenarios above are arithmetic on that apportionment, NOT measured
before/after — no fix has been designed yet.

### B5. Duct accelerates into the fan `[ ] HIGH VALUE`

Freestream 133.3 m/s becomes **168.69 m/s** at the rotor plane by contraction.
Momentum theory (`T = 2ρA·Va·vi`, `P = T(Va+vi)`) says thrust at fixed power
**falls** as Va rises:

| Va m/s | 60 | 100 | 133.3 | 168.7 |
|---|---|---|---|---|
| T per duct, 6822 W | 53.32 | 49.49 | 43.16 | **36.80** |

**Fix:** diffuse into the rotor instead of contracting — target rotor-plane
Va ≈ 60–110 m/s at 480 km/h. Worth about **+34 %** thrust at the same power for
zero extra energy.

**Verified by:** the new station list, and a re-run duct CFD showing higher thrust
at the same shaft power.

### B6. Design point sits near thrust cutoff `[ ]`

Stage 1 at 480 km/h: Va 168.69 m/s against a cutoff near 185 m/s — **91 % of the
way there**, at advance ratio J = 2.495. Fixed pitch guarantees this at high
speed.

**Fix:** re-pitch for J ≈ 1.0–1.4 at the design point; rpm alone is not the answer
because tip Mach binds (J = 1.359 needs 85 000 rpm = tip Mach 1.137).

**Verified by:** the pitch schedule, resulting J, tip Mach, and thrust/power at
the design point.

### B7. Fast thrust path is 4.0× optimistic `[~]`

`staged_duct.json` gives 37.41 N/duct at the design point; momentum path 9.36 N;
the one admissible CFD point agrees with momentum (9.347 vs 9.989 N, 6.4 %). The
fast path must not be used for absolute thrust.

**Fix:** make the momentum path the default everywhere, mark the fast path
surrogate-only, and restate R-03 from the momentum basis.

**Verified by:** every thrust number in the outputs traceable to a path, and
`provenance_gate` failing any FM > 1 quote.

### B8. Tip clearance is 10 % of chord `[ ]`

`D_DUCT − D_ROTOR = 92.0 − 87.6 = 4.4 mm` across the diameter = **2.2 mm per
side = 10 % of the 21.9 mm tip chord**. A printed EDF should run 1–2 %.

**Fix:** close to ~1.5 % of chord (0.33 mm per side → duct ID 88.3 mm).

**Verified by:** measured gap on the rebuilt duct, and the leakage area as a
percentage of annulus.

---

## PART C — OTHER BASICS

### C1. Aircraft mass in the coupled run `[~]`

Was 2.0 kg (the PLA shell); the aircraft is **7.003 kg**. A rebuild exists
(`vlm_loads_auw.json`) that reproduces the mass ratio to 0.07 % at every load
factor. Still to do: make it the default and re-issue every structural verdict
against it.

**Verified by:** the default path using AUW, and the 9 g root moment (38.91 N·m)
and tip deflection (5.08 mm) quoted in the report rather than 11.12 / 1.45.

### C2. No AoA sweep, no post-stall envelope, no altitude `[ ]`

The sweep is 24 speeds × 6 load factors at **sea level only**, and there is no
α sweep at all, so stall onset and post-stall authority cannot be computed.

**Fix:** add an α sweep from −4° to at least 30°, and altitudes 0 / 1000 / 2500 /
4000 m.

**Verified by:** the CL–α curve past CLmax, and stall speed at each altitude.

### C3. No throttle / battery-voltage coupling to loads `[ ]`

The brief asks for throttle and battery-voltage coverage. The electrical side
exists in `power_closure.py` and the thermal side in `thermal_network.py`, but
nothing varies voltage and propagates it into rotor thrust and hence aero loads.

**Fix:** sweep pack voltage (fresh → sagged), map to rpm and thrust per stage,
propagate into the coupled aero load case.

**Verified by:** a table of voltage → rpm → thrust → load factor, with the
aerodynamic case actually re-solved at the extremes.

### C4. Airframe was over the R-01 ceiling `[~]`

Was **1.5962 m** against a hard 1.350 m limit. A compliant solid exists
(`gripen_print_v24_r01compliant.stl`, 1.349988 m, watertight, volume ratio
verified to 1.5e-05). Still to do: re-lay-out the duct stations in the shorter
body — a uniform scale is not a design.

**Verified by:** duct stations fitting 3 stages + inlet/outlet room in 1.350 m
(300.7 mm of 1350 mm = 22 %, already shown feasible), with the layout drawn.

### C5. Hinge moments are null in the rebuilt loads `[ ]`

Deliberately left out rather than scaled, because the source values were at
design deflection and would need surface geometry at the new scale. Needs doing
properly for control-surface loads.

**Verified by:** non-null hinge moments with their deflection and provenance.

### C6. Render and inspect every 3D artefact `[ ] DISCIPLINE`

Owner's instruction: *"Whenever running 3d design tasks, look at it. There's
enough ways to mess it up that we won't realise until we observe."*

This is why A1/A2 went unnoticed for so long: bounding box, volume and
non-manifold-edge count all passed on a part whose blades had **no attachment**.

**Rule from now on:** every solid gets a render inspected before it is described
as good, and the render is committed next to the artefact.

**Verified by:** a rendered view for every exported solid, in the repo.

### C7. pyCycle deck is a surrogate `[~]`

Deck imports and runs pyCycle (11/11 checks), but the fan map is a surrogate.
Once the duct is re-solved (B5/B6), feed the real map in.

**Verified by:** deck running on a solver-derived map, with the source named.

---

## PART D — MANDATORY INSPECTION AND ADVERSARIAL REVIEW

The owner's standing instruction, 2026-12-09: *"mandatory inspections for
everything, especially involving review agents who you ask to attack your design
for as many real world weaknesses as theoretically possible — the design flight
envelope begs to be destroyed and rebuild."*

This Part is a **gate**, not advice. No item in Parts A–C is closed on my own
say-so. Every one needs an independent attack that tried to break it and failed
to, and the attack is recorded.

### D1. Neutralise my own confirmation bias `[ ]`

The reason A1/A2 survived this long is that I kept checking things that were
already true (a box is 1.35 m, an edge count is zero) and never looked at the
part. Inspection must be *adversarial by construction*: the reviewer's job is to
find the failure, not to confirm the design.

**Rule:** every inspection names, before it runs, the specific way the item is
most likely to be wrong — then tests that. An inspection with no stated
hypothesis is not an inspection.

### D2. Independent review agents, per discipline `[ ]`

Run separate adversarial reviewers, one per domain, each given the artefacts and
*told the design is wrong* so it hunts for the weakness rather than agreeing:

- **Rotor mechanics** — root attachment, fillet stress, centrifugal, burst,
  fatigue, retention, hub disk, blade-out containment.
- **Aeroelasticity** — flutter, divergence, control reversal, coupling direction,
  CL/CD of the deformed shape, what the model cannot see.
- **Duct / propulsive** — cutoff, distortion, Reynolds, Mach, leakage, stall of
  the annulus, the momentum-vs-fast gap.
- **Structures / materials** — layup, allowables, bonding, humidity, the printed-
  vs-CFRP mismatch, safety factors.
- **Manufacturability** — can it actually be made at these tolerances; the mould
  split; CAM reachability; assembly order.
- **Thermal / electrical** — motor/ESC/pack limits, voltage sag, what happens at
  the hot end of the envelope.

Each reviewer returns a ranked list of real weaknesses with evidence, and a
verdict per item: survives / survives with caveats / fails.

**Verified by:** a written review per discipline, and a response to every finding
(fixed, or accepted with a stated reason).

### D3. Attack the flight envelope, not just the point `[ ]`

Enumerating hostile corners, each of which must be shown survivable or explicitly
declared out of envelope:

- V max at sea level **and** the speed where thrust = drag exactly (the real Vmax)
- Stall, and post-stall with full control deflection — including the departure
  mode and whether there is authority to recover
- Corner speed: max q at max available load factor
- Max q at the dive limit, where flutter margin is thinnest
- Hottest structure temperature × lowest flutter margin (the -26 % pairing)
- Burst current × saturated pack → max rotor rpm → max centrifugal
- Blade-out at 45 500 rpm — containment, and what the unbalance does to the mount
- Zero-throttle dive, where the fan windmills and may overspeed
- Landing / taxi / transport shock loads, which are often worse than flight
- One duct failed, asymmetric thrust, and the yaw authority available

**Verified by:** a table of corners with the governing limit and the margin at
each, plus a named binding corner. The binding corner is the real design driver —
if it is not identified, the envelope analysis is incomplete.

### D4. Destroy and rebuild on failure `[ ]`

Where a reviewer lands a failing verdict, the item is rebuilt, not patched to
pass. A design that only survives because a criterion was softened is a failed
design wearing a pass stamp — this is the pattern that produced the 77.20 N
"thrust" and the 2.0 kg "airframe", and it must not recur.

**Verified by:** for each rebuild, the before/after numbers and what changed
structurally rather than cosmetically.

---

## Definition of done for this iteration

1. A blade+hub that a human would believe can spin at 45 500 rpm, with a rendered
   root feature and a converged fillet stress under an allowable. (A1–A5)
2. Coupled aeroelastic returning CL and CD of the deformed aircraft at every
   speed, with the rotor either included or explicitly excluded in writing. (B1, B2)
3. A CD build-up that reconciles to the 480 km/h drag, with two reductions
   attempted and measured. (B4)
4. Post-stall control authority computed on a non-frozen polar. (B3)
5. R-03 restated honestly on the momentum thrust path. (B7)