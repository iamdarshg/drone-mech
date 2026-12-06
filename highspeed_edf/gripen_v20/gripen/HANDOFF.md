# Gripen programme — handoff

Written 2026-12-04. Everything below is read off disk on this host, not recalled.
Routing (PCB work) is being handled elsewhere; this document is Gripen only.

---

## 1. What the thing is

A 1.60 m span (85 cm half-span scale factor 0.1132666) 3D-printed airframe modelled on a Gripen,
intended as an EDF-powered model. Split-scale factor, mass target and the 480 km/h ambition are the
three constraints that have driven every decision below.

| quantity | value | source |
|---|---|---|
| print extents | 1596.19 × 390.69 × 849.95 mm | `airframe/gripen_print_v20_0850.stl`, measured |
| full-scale solid | 14092.29 × 3449.3 × 7504.0 mm, 19.666851 m³ | `airframe/REPORT_V20.md` |
| printed shell | 0.028579 m³, 1.6719 m² wetted | vtkMassProperties |
| wall for 2.00 kg PLA | **0.955 mm** (1.004 mm PA-CF) | derived, 1240 / 1180 kg/m³ |
| reference area S | **0.352478 m²** = wings+canards, −1.14 % vs a double-counted sum | `REPORT_480KMH_EDF_LIMIT.md` §1 |
| MAC | 402.0 mm print (3548.8 mm full) | `planform.py` |
| neutral point | **938.9 mm from nose** (58.8 % length); 958.9 mm from a second panel code | VLM, `vlm_np.json` |
| CG of the printed airframe | 925.4 mm measured | `cg.py` over the v20 mesh |

The neutral point is the single most important number: it is *forward* of the naive 25 %-MAC target
(986.0 mm) that the programme used for weeks, which is why pack placement kept failing. A canard
aircraft's CG has to sit near or ahead of that, not at wing quarter-MAC.

---

## 2. Aerodynamics — what is proven and what is not

**Volume mesh exists** (`aero3/gripen_aero_volume.msh`, 65,492,911 B, SHA-256 `704F87A7…`): 106,757
points, one tetra block of **307,169**, bbox ±3.2 m, physical groups `aircraft` / `farfield` / `fluid`.
Reproduce recipe and the eleven dead ends are in `REPORT_AERO_MESH.md`; the working path is
voxel-isosurface (`trimesh.voxelized(pitch).fill()` then marching cubes at 0.004) → `classifySurfaces`
at **curve 0.3 / surface 1.0** → extrude far field → one `addVolume` from both loops.

**Drag polar is a build-up, not a solution.** CD0 = **0.02060** with 10 % allowance (0.01873 raw):
1.5868 m² wetted, fully turbulent `Cf = 0.074/Re^0.2` at Re 1.42×10⁷. Cross-check: the pure
skin-friction floor is 0.01237, so build-up/floor = 1.51 — inside the 1.2–2.2 band a real build-up
occupies. A 20 %/40 % laminar fraction would give 0.01560 / 0.01247.
**There IS CFD on this host — this line previously said the opposite and was wrong.**
OpenFOAM is installed in the `Ubuntu2404` WSL distro at `/usr/lib/openfoam/openfoam2406`
(`WM_PROJECT_VERSION=v2406`, 312 executables). Present: `simpleFoam`, `pimpleFoam`,
`checkMesh`, `gmshToFoam`, `decomposePar`, `reconstructPar`, `foamToVTK`,
`postProcess`, `snappyHexMesh`, `surfaceFeatureExtract`, `blockMesh`, `setFields`.
Absent: `foamRun`, `foamMultiRun`, `foamPostProcess` (2406's newer launcher naming).
Use the distro name **`Ubuntu2404`** exactly — `Ubuntu24.04` returns WSL_E_DISTRO_NOT_FOUND.
WSL2 is capped by `~/.wslconfig` at memory=2500MB / processors=4, so any solver run is
memory-bounded; run it as a background job with an explicit cell budget.
**The volume mesh has now been through a solver, and the solver diverges.** That is
the state as of 2026-12-04, recorded in `aero3/REPORT_FIRST_SOLVER_RUN.md`:

- `checkMesh -allGeometry -allTopology` on the converted case passes every check
  that decides whether the domain is a mesh at all — boundary openness 5.23e-19,
  cell volumes 7.91e-15 to 0.01348 totalling 187.92394 m³, face pyramids, face
  tets, flatness, concave cells. It fails only quality metrics: aspect 4464.2 on
  2 cells, skewness 6.611 with 283 skew faces, 109,455 cells with determinant
  < 0.001 (35.6 %, mostly the thin voxel wall slabs), 26,574 faces with
  interpolation weight < 0.05, 205 with volume ratio < 0.01, average
  non-orthogonality 40.547°. So: poor, not invalid.
- `simpleFoam` at 83.9 m/s (Re 2.3×10⁶ on the 402 mm MAC, kOmegaSST + wall
  functions) advances and then loses it twice. Attempt 1 reached t = 22 before
  the sum of forces hit 5.56e20 N; attempt 2, with first-order upwind and heavier
  relaxation, reached t = 120 and diverged harder at 1.18e53 N with 77
  bounding-`k` events.
- The `potentialFoam` failure was **my bug, now fixed**: my rewritten
  `system/fvSolution` had no `Phi` solver entry, so it aborted with
  `Entry 'Phi' not found in dictionary "system/fvSolution/solvers"` before doing
  any work. With the entry it converges to continuity 5.7036892e-07 and writes a
  genuinely non-uniform `0/U`. That closed the initialisation question.
- **From the solenoidal start it still diverges — but that start was not
  solenoidal in the sense that matters, and a claim I made here an hour ago is
  withdrawn.** I ran a laminar A/B (same mesh, same BCs, turbulence off) and it
  diverged with a continuity error at t = 2 of **4336.5451** against RANS
  **4336.4323**, 0.0026 % apart, which I read as "turbulence is ruled out". It is
  not: the two arms shared the *same starting field*, so the agreement measures
  the field, not the physics. The tell was in the first force report — both arms
  began at **7.68e8 N** to eight significant figures, which two independent
  divergences do not do.
- Measuring that field (`aero3/u-field-audit.py`) shows `potentialFoam` did not
  produce a freestream: 307,169 cells, median |U| **1.55 m/s**, **23.5 % below
  1 m/s**, only **25 cells** within 10 % of 83.9 m/s, and a **2.98e7 m/s** cell.
  Its `Continuity error = 5.7036892e-07` was true and irrelevant — a solenoidal
  field is not necessarily the field you asked for.
- **A discrete defect was then found and repaired, and the repair did not fix the
  start.** Six needle cells, all with a shortest edge of exactly 3.199 µm, sat
  within 1.7 mm of one point on the surface — two unmerged marching-cubes
  vertices with a film of tets wedged between them. `aero3/msh-weld.py` moved
  **one interior node** (tag 100355, 0.40 mm, not a surface node) and verified
  the written file: shortest edge 3.199 → 206.908 µm, cells under 10 µm 6 → 0,
  volume +2.8e-14 m³, 307,169 cells and all connectivity unchanged.
  `aero3/verify-welded-report.py` re-checks all 17 claims from both meshes
  independently (17/17, and it goes red correctly when pointed at the source).
  Result on the welded mesh: peak cell speed fell **2.98e7 → 1.13e3 m/s**, a
  26,000× improvement on exactly the thing the repair targeted — and the field
  still carries **no freestream** (37 of 307,169 cells within 10 % of 83.9 m/s,
  median actually *fell* to 0.77 m/s, 74.3 % of the domain below 1 m/s). Details
  in `aero3/REPORT_WELDED_MESH.md`.
- **The BC set is eliminated, and so is my "poisoned `0/phi`" theory.** The three
  farfield arms (`inletOutlet`, `freestream`, `freestream`+`fixedValue` p)
  produced byte-identical `0/U` because `potentialFoam` writes
  `U = fvc::reconstruct(phi)` — `U` is an **output**, so its boundary types
  cannot steer the solve. I then predicted that deleting the inherited `0/phi`
  would fix the start. **That was wrong, and two experiments killed it:**
  (i) deleting `0/phi` and forcing `0/U` back to `uniform (83.9 0 0)` gave
  byte-identical `Phi` residual histories to the unforced arm, and
  (ii) `-initialiseUBCs` made the field *worse* (85.9 % of cells below 1 m/s).
  The reason is in `potentialFoam`'s own `createFields.H`: it reads `U` with
  `MUST_READ` and then immediately does `U = dimensionedVector(U.dimensions(),
  Zero)`, and it builds `phi` with `IOobject::NO_READ`. So neither `0/U`'s
  internal field nor `0/phi` is ever used. There was nothing to delete.
- **The case configuration is sound — proven by an empty box.** A plain
  `blockMesh` box of the same bounding box, the same patch structure
  (one `farfield` patch over all six faces), the same `fvSchemes`/`fvSolution`
  copied verbatim, and run 1's exact relaxation, converges and stays uniform:
  `simpleFoam` 200/200 iterations rc 0, continuity `sum local` 4.82e-14,
  `checkMesh` **`Mesh OK.`** with non-orthogonality 0, and `200/U` measures
  **46,080 of 46,080 cells at exactly 83.90 m/s** (`u-field-audit.py` exit 0 —
  the first exit 0 that gate has produced). The aircraft case on the identical
  config reaches t = 22 and dies at 5.56e20 N, with 37 of 307,169 cells (0.012 %)
  ever within 10 % of the freestream. Details in `aero3/REPORT_EMPTY_BOX.md`.
- **So the cause is IN THE MESH**, and the empty-box result is what establishes
  it rather than the argument I had before. Ranked by evidence: (1)
  non-orthogonality 40.547° average with 26,574 faces at interpolation weight
  < 0.05 — the empty box had zero of either and converged in one pass, and the
  aircraft case's odd-even residual alternation (0.332 → 0.029 → 0.263 → 0.0096
  → 0.316) is the classic signature of a coupling that does not close; (2)
  109,455 cells (35.6 %) with determinant < 0.001, the thin voxel wall slabs,
  with no prism layer to resolve the gradient; (3) the two flat cells. What the
  empty box does **not** do is rank those three, because it differs from the
  aircraft case in three ways at once (no surface, 46,080 vs 307,169 cells,
  zero vs 40.5° non-orthogonality) — so "the mesh is bad" is now supported while
  "*this* property of the mesh is bad" is still open.

Two hypotheses were eliminated by measurement rather than argument: the
freestream is aligned with the fuselage (aircraft spans 1600.00 mm in x = length,
849.95 mm in z = span), and the aircraft surface is watertight and consistently
wound (195,490 triangles, 293,235 unique edges, 0 seen once, 0 non-manifold,
signed volume +0.029936 m³ vs +0.028579 expected).

Still true: **no CL/CD from a solver exists for this airframe**, so none is
quoted. It is now a mesh that has been *run* four times and does not converge —
better information than "never run", and no closer to a polar. The lesson worth
carrying is the one that cost the most: two runs agreeing is evidence about what
they share, not about what differs.

**480 km/h is not reachable with the installed class of EDF.** At 480 km/h (133.333 m/s) the drag is
**79.10 N** at CD0 0.0206 and CL 0.0072 — and it is *mass-independent* because the induced term is
negligible. Required shaft power by exit diameter (ideal/@0.75): 60 mm 13.35/17.80 kW, 92 mm
12.91/17.21 kW, 140 mm 11.59/15.45 kW. Fan efficiency is **calibrated at 0.582** against a measured
bench point (HET 9305-700, 10S, 3,000 W electrical, 45,180 rpm, 43.15 N — the momentum model returns
43.15 N at η 0.582, and a second 8S point to +0.4 %). At that efficiency 92 mm needs **24.1 kW
electrical**. Best real unit's top speed is **302 km/h** (gap 1.59× speed, 4.0× power).

This figure was wrong once, badly: I originally reported "75.92 N at 94.22 mm ⇒ +26.37 N margin",
which is `0.5ρAV₀²` — the thrust of a jet at *twice* flight speed. Momentum theory gives zero at
Ve = V₀. That retraction is recorded in `REPORT_480KMH_EDF_LIMIT.md` and is the reason the 480 km/h
requirement is an owner decision, not an engineering task.

**Compliance surfaces already done:** straight leading edge 0.000 mm deviation at all 15 stations;
aileron +20.07 % and flap +20.04 % planform; canards moved exactly −100.0 mm forward with feasibility
checked first (0.705 m of chord buried at z = 0.60); four servo horns placed.

---

## 3. Propulsion — geometry built, and one measurement that invalidates spin claims

`edf3/` carries a real rotor, now **gated**: `rotor_blade.stl` (1,300 tris, 0.5875 cm³),
`rotor_blade_trimmed.stl` (1,506 tris, 0.5861 cm³), `hub.stl` (27.0794 cm³),
`stator_ring.stl`, `rotor_assembly.stl` (14,066 tris, **10 bodies** = hub + 9 blades at
exactly 0.5861 cm³ each, 32.3546 cm³). All watertight, all wound solid. Design point:
exit Ø92.0, hub/tip 0.40, annulus 55.84 cm², Ve 188.8 m/s, Δp 11,971 Pa, **42,110 rpm**,
tip Mach 0.596, 9 blades × 17.1 mm chord at solidity 0.70, **5.1 mm bore for a 5 mm shaft**.

Stress from the built geometry, **after correcting three of my own figures** (424.9 N →
423.5 N centrifugal, combined 16.34 → **26.66 MPa**): PLA printed flat **SF 2.55** (viable),
PLA upright 1.54, **PA-CF 0.75 — it FAILS**. Carbon-filled filament is the *wrong* choice here
because its 20 MPa interlayer is worse than PLA's 41 MPa. Print the rotor flat, in PLA. Print
orientation is decisive and was specified nowhere until it was measured.

**The size defect is FIXED.** It previously measured 36.8 × 36.8 × 59.0 mm (bbox diagonal
78.67 mm): the blade was never laid flat, so nine blades stood up along z instead of forming a
disc. The generator now rotates the blade −90° about Y and trims it to R = 46.000 mm before the
polar array. It still is not a spin-tested or balanced article — it is a gated STL.

`edf3/rotor_check.py` is the gate: 14 invariants measured off the saved STL, exits non-zero on
any failure, currently **14 PASS / 0 FAIL**. It catches the bore, the winding, the size and the
cross-file drift. Red-green was proven on the pre-fix part (13 PASS / 1 FAIL, bore 10.0000).

---

## 4. Structures and aeroelasticity — where the design actually fails

Four measured corrections, each of which overturned a previous claim:

1. **Torsional divergence: 79 km/h, not 95–141.** The earlier figure used a beam-*bending* second
   moment. Divergence is rotation about the hinge line, so the stiffness must be the polar
   (Bredt-Batho) stiffness about it: k_θ 366.6 N·m/rad, I_θ 0.1931 kg·m², f_θ 6.93 Hz ⇒
   **V_div 79 km/h** against a 37 km/h stall. The correction moves *against* the design.
2. **Aileron depth ceiling: 351 km/h** at 3.0 mm wall × 37 mm (section is 37.4 mm root, 21.8 mm tip).
   Reaching 360 km/h needs 38.0 mm of depth at 3.0 mm wall — it does not fit. Higher speeds need a
   **thicker wing trailing edge, which is a wing loft change invalidating the aero mesh and the polar.**
3. **Horn bond passes**, and the reason it previously failed was wrong: it had been computed with
   `F_out = F_rod` (202.67 N·mm), assuming the pushrod pulls square out of the blade plane. Measured
   out-of-plane angle is **3.93°**, so `F_out = 4.21 N` and `M_peel = 13.89 N·mm` — 14.6× smaller.
   At 24 mm OD / 2 mm wall: skin SF 10.6, peel 75.9, shear 11.3; governing mode is **shear (SF 4.0 at
   the smallest boss)**. Bonded horn is not a blocker.
4. **9 g closure: PA-CF passes at +11.17 %, PLA fails at −39.03 %** at 2.0 kg (`REPORT_V20.md`), i.e.
   the structural case needs the PA-CF route the rotor analysis argues against. Those two
   conclusions are in tension and have not been resolved.

Also delivered: 9 g gate (`v20_9g_gate.json`), panel buckling reconciliation, rib set (six single-island
STLs, **55.674 g** total, 2 mm web + 3 mm × 3 mm flange, lightening holes deliberately not cut so they
are upper bounds), and hinges — four hinges × 5 knuckles, 0.8 mm shared pin bore, 0.30 mm measured
axial gap (`REPORT_V28_HINGES.md`).

---

## 5. Control system — six servos, and the linkage that fits

Architecture is **6 servos** (2 aileron/elevon, 2 flap, 2 canard) because `aero/trim.json` shows the
canard cannot be slaved to the elevon mix — opposite signs across the envelope (+9.057/−9.310° at
12 m/s; −0.250/+0.250 at 90 m/s). Eight channels is the practical receiver minimum.

Hinge moments at the achievable envelope: **aileron 0.491 N·m = 5.010 kg·cm** at 360 km/h/15°, flap
0.096 N·m at 90 km/h/18.75°. With SF 1.5 that is 7.515 / 1.468 kg·cm.

Servo selection has real datasheets now (`servo_datasheets.json`): HCS D145SW 24.0 g, **7.0 kg·cm @7.4 V**,
2 ball bearings; HRC D85MG 24.0 g, 4.3 @6 V; Hitec HS-85MG 21.9 g, 3.5 @6 V. Recommendation: **D145SW**
(best absolute margin, best torque per gram 0.2917). Weight cost: 4 × 24 g = 96 g against a **45 g
allocation** ⇒ +51.0 g, AUW 2.804 → 2.855 kg, CG 890.7 → 887.3 mm (−0.85 % MAC). Six servos is +99 g.

**The linkage solves and is buildable at 6 mm / 12 mm, not 4 mm / 8 mm.** Ratio 2.00, 14.00 kg·cm
(1.863×), 30° surface travel, pushrod 116.073 mm. The 4/8 pair failed geometrically, not
arithmetically: a blade reaching r = 4 mm crosses the bore axis, and any hub carrying a Ø5.10 spline
needs r ≈ 4.2 mm, so the pin hole lands *inside* the hub. Parts exist as STEP/STL in `controls/linkage/`
(servo arm 0.286 g, horn arm 0.474 g, clevis 0.199 g, pushrod 0.381 g, pin 0.010 g ⇒
**1.34 g per surface**).

Cheapest way to remove the lever requirement entirely: **cut commanded aileron throw from 15° to 12°**
(roll rate is 317.6 °/s at 15°, so throw is not what limits roll). At 12° the ratio needed is 0.86 —
direct drive.

---

## 6. Open items, in the order I would attack them

1. ~~**`rotor_assembly.stl` is the wrong size (78.67 mm diagonal).**~~ **DONE 2026-12-04.**
   Regenerated at Ø92.0 and trimmed to R=46.000, gated 14/14 (`edf3/rotor_check.py`), committed
   and pushed as drone-mech `259140f` on branch `gripen/linkage-parts`. Along the way three
   deeper defects surfaced and were fixed: the bore was Ø10 on a Ø5 shaft; the stress model used
   a bounding rectangle for the root area and a principal-axis bending assumption on a section
   staggered 60°, together understating root stress 1.635× (16.34 → 26.66 MPa, which flips PA-CF
   from "marginal" to FAIL); and the hub faced backwards relative to the blades, so the assembly's
   signed volume was 21.80 cm³ instead of 32.35.
   **Still open from this item:** balance, a spinner, and a motor-can interface are not modelled.
   Nothing here has been printed or spun.
2. **Divergence 79 km/h vs stall 37 km/h** — the airframe is a sub-100 km/h article as built. The
   three-way choice in `controls/AEROELASTIC_VERDICT.md` needs an owner: accept a re-derived
   ~200–250 km/h envelope, authorise the trailing-edge redesign, or declare it a display article.
3. **9 g needs PA-CF, the rotor must not be PA-CF.** Resolve by material per part (skin/ribs PA-CF,
   rotor PLA flat) — never stated as one decision.
4. **480 km/h vs 302 km/h ceiling** — needs the owner's call; physics is closed at 24.1 kW.
5. **45 g servo allocation is exceeded by any real servo.** 96 g is the honest number.
6. Pack mass and CG are still provisional: 11.56 kW × 4 min = 770.67 Wh invalidated the earlier
   46.2 Wh figure, so any pack mass quoted before a measured power figure is not trustworthy.
7. Hinge pin/collar hardware, cove geometry, root stress, and flutter **including free play**
   (1.432/2.865/4.297° of slop at 0.05/0.10/0.15 mm pin clearance) are unmodelled.
8. **The solver diverges, and the cause is now located in the MESH** — the empty
   box (same BCs, same schemes, same relaxation, no aircraft) converged to a
   perfectly uniform 83.90 m/s in all 46,080 cells while the aircraft case died
   at t = 22. Everything outside the mesh is eliminated: BC set, `fvSchemes`,
   `fvSolution`, relaxation, transport and turbulence properties. Ranked
   inside the mesh, most evidence first: (1) non-orthogonality (40.547° average,
   26,574 faces at interpolation weight < 0.05) — the empty box had 0 and
   converged in one pass, and the aircraft case shows the odd-even residual
   signature of a coupling that does not close; (2) 35.6 % of cells with
   determinant < 0.001, the thin voxel wall slabs with no prism layer; (3) the
   two flat cells. The empty box does not rank these three, because it differs
   in three ways at once — it establishes "the mesh" and not "which property".
   Order of attack, decided in advance:
   (a) ~~delete `0/phi`~~ — **DONE and it was a dead theory.** `potentialFoam`'s
   `createFields.H` reads `U` then immediately sets `U = Zero`, and builds `phi`
   with `NO_READ`; the internal fields are never used. Deleting `0/phi` and
   forcing `0/U` uniform gave byte-identical `Phi` residuals, and
   `-initialiseUBCs` made the field worse (85.9 % below 1 m/s). Recorded in
   `aero3/REPORT_EMPTY_BOX.md` §1;
   (b) ~~empty-box test~~ — **DONE, see `aero3/REPORT_EMPTY_BOX.md`.** It
   eliminated the BC set and the solver config, which was its job;
   (c) ~~A/B on `nNonOrthogonalCorrectors`~~ — **DONE and it does not rescue the
   run.** Three arms, all other settings held fixed and verified equal rather
   than assumed: 3 correctors (`Gauss linear corrected`), 10 correctors
   (`corrected`), 10 correctors (`limited 0.5`). All three reach t=60 with rc 0
   and all three are unphysical by t=11; every arm is already 18–22 orders above
   the empty box's healthy 1e-14 continuity by t=8. Raising the corrections does
   not move the death, and `limited 0.5` is strictly worse (crosses 1e5 at t=6 and
   1e8 at t=8, against base's t=11 and t=20). Recorded in
   `aero3/REPORT_ORTHO_AB.md`. This refutes the cheap *fix*; it does **not**
   demote non-orthogonality as a *cause*, because a scheme change cannot repair
   faces that are geometrically bad — every cheaper knob inherits them;
   (d) ~~**the two flat cells**~~ — **DONE, and it is real progress that does not
   rescue the run.** They were wafers, not needles: 202471 is 1.121e6× below the
   median cell volume with ordinary 0.86–2.66 mm edges, and 195590 is 7.078e5×
   below with 1.89–3.27 mm edges; 3V/A of each one's largest face is 0.000 µm, so
   the four points are coplanar to measurable precision. Both have largest-face
   normal (0.577, 0.577, 0.577) — the cube diagonal, i.e. the marching-cubes
   gradient direction for a voxel corner, independent evidence these are
   voxel-surface artifacts. `aero3/msh-flatfix.py` moved exactly 2 nodes by
   2.300 µm and 1.730 µm (both on the aircraft wall) and proved the result by
   reloading. Measured effect, one-variable against the identical `base` config:
   - `checkMesh` `Failed 5` → **`Failed 4`**, and **max aspect ratio
     4464.2025 → 245.10413 OK** — the high-aspect-ratio failure is gone;
   - first blow-up delayed **t=7 → t=16**, first >1e5 **t=11 → t=20**;
   - **0 bounding-k events** against the welded base's 25;
   - and it still diverges: final t=60 `sum local` 4.4533628e+25.
   So the flat cells were real, the repair is real, and neither was the trigger.
   (`aero3/REPORT_FLATFIX.md`.)
   STILL FAILING after the repair: max skewness 6.6109678 with 283 skew faces,
   26,572 faces at interpolation weight < 0.05, 199 faces at volume ratio < 0.01,
   and 109,452 cells with determinant < 0.001.
   (e) ~~**y⁺ was never measured**~~ — **DONE, `aero3/REPORT_WALL_YP.md`.** The
   answer is not the simple one, and it would be dishonest to write it as either
   "y⁺ was fine" or "y⁺ was 100× wrong". Measured from the repaired mesh through
   the gmsh API: the y⁺ **median is inside the wall-function window** (186–263
   for Cf 0.003–0.006), but the **p90 is outside it** (528–747) and the **max is
   two orders outside** (9,325–13,188), while the **min is 0.38**, which is
   wall-resolved territory where a wall function is not valid. One
   `nutkWallFunction`/`kqRWallFunction` pair is therefore spanning y⁺ 0.4 to
   13,000 on one surface. The cause is visible in the thickness distribution: the
   wall median is 0.86 mm and the p95 wholesale is 235 mm — **one thin cell at
   the wall and then a coarse interior, with no growth layers between**, which is
   exactly where the 26,572 sub-0.05 interpolation faces sit. 55.3 % of the
   307,169 cells are wall-adjacent; 96.6 % of the worst-shape-quality cells
   (q < 1e-3) are wall-localised.
   (f) **next actual step: rebuild the near-wall region with inflation layers to
   a target y⁺**, not another scheme change — three scheme knobs have now been
   tested and none moved the death. **COSTED, and it is affordable**
   (`aero3/REPORT_INFLATION_COST.md`): an inflation stack costs one prism per
   surface triangle per layer, so a y⁺-60 wall-function grade is
   195,490 × 7 = **1,368,430 prisms** (4.5× the current 307,169 cells, 8.05×
   the 169,966 wall tets it replaces) with a 226.15 µm first cell and a 2.50 mm
   stack — a few-GB meshing job, not a several-hundred-GB one. Do not repeat my
   error here: I first estimated `area/h²` = 9.98e7 and nearly ruled the rebuild
   out; that formula is the ISOTROPIC count and inflation cells are skinny
   towers whose tangential size is set by the surface mesh. A wall-resolved
   y⁺ ≈ 1 stack (5.28e6–8.60e6 prisms, 3.77 µm first cell) is a different
   mesh-generation problem, not a setting. If a near-wall rebuild is out of
   scope on this machine, the honest fallback is a **laminar run with no wall
   functions at all**, which removes the entire question; the earlier laminar
   A/B cannot serve that purpose because both arms started from the same
   poisoned field.
   (g) the mesh rebuild, if (f) does not rescue it — and note the 0.004 m
   marching-cubes isosurface cannot produce a wall-normal prism layer, so that
   means adding a boundary layer or cutting coarser and changing scheme.
9. **Drag is still not quotable.** The first physically plausible force was
   produced during this work (flatfix t=1: fx = 6.65 N, i.e. Cd = 0.00451 on
   S = 0.342 m², 0.00319 on the scaled planform) but that is the FIRST STEP from
   a uniform start, not a converged answer, and it is implausibly low for the
   class (0.02–0.10 expected). It is recorded as evidence that the forces path
   works end to end, not as a drag coefficient. Note also the forces function
   object carries its own `writeInterval 100` under `writeControl timeStep`, so
   short runs write **no** `postProcessing/*.dat` — the only record is the
   per-step block in `log.simpleFoam`, which `aero3/parse-forces.py` parses.
   The six 3.2 µm slivers at the other location are **done**:
   `aero3/msh-weld.py` + `aero3/verify-welded-report.py` (17/17) +
   `aero3/REPORT_WELDED_MESH.md`. They were a real defect and a real repair
   (max |U| fell 26,000× from 2.98e7 to 1.13e3 m/s) but they were **not** the
   reason there is no freestream: the repaired mesh still loses 74.3 % of cells
   below 1 m/s.
   y⁺ and wall treatment become questions only once a solution exists.
   `aero3/repair-analysis.py` holds the repair analysis; note it took a
   sign-blunder to get there (see below).

10. **Inlet area and movable ducts — audited, and the T/W gap is not in the duct.**
    Asked whether the inlet-area variability is reliable, and whether a duct that
    slides into and out of the airstream could reach the T/W targets.
    (`aero3/REPORT_INLET_TWR.md`, 179/179 checks in `aero3/verify-inlet-report.py`,
    red-tested by `aero3/redtest-inlet.py` — 9/9 mutants caught.)
    - **The variability is sound; the ratio is not.** Closed throat 93.9 × 22.7 mm,
      open 93.9 × 29.5 mm (`×1.30`), only the height moves (+6.8 mm, +29.96 %), the
      four vanes at 55° account for 1,277.9 mm², contraction −1.653 % over 560 mm
      with no diffuser. But `duct.py:75` defines the throat as
      `(A_FAN + vane_extra) / 2`, so the closed throat is bit-identical to the fan
      annulus (4,259.693332984034896 mm² both) — the "1.00 area ratio" is a
      definition, not a measurement, and cannot validate the 0.9–1.1 brief.
    - **`REPORT_EDF` quotes two T/W for one aircraft.** Its headline 0.82 is
      rotor-only (23.712 N); its own duct model gives **0.562 installed** at 6S.
      One has the inlet loss switched on.
    - **The throat area is not in the loss equation.** `bemt.py:163` charges
      `duct_K · A_d · q(Va)` on the fan annulus, with `Va` set by the fan and `K`
      merely assumed. Entry area can only act through the `K` you assign it.
      At 6S the duct loses **7.421 N = 31.3 %** of rotor thrust; per 0.1 of K is
      0.742 N (4.5 % of installed thrust). The 30 % area change buys 3.340 N
      (K 1.00→0.55); **a rounded lip buys 6.827 N at the same throat area**
      (K 1.00→0.08) — **2.04× more, for no mechanism.**
    - **Nothing can reach T/W 1.0 at 6S.** Even a lossless inlet (K=0.05) gives
      only **0.805**. T/W 1.0 at 250 km/h needs **4,942 W of shaft power, 2.51× the
      6S install**, for any CD0. The fan's own V_max at 6S is 159 km/h, and 8.5 s
      of full power with drag set to zero buys 168.8 km/h (vanes closed) or
      203.3 km/h (open).
    - **The user's instinct is right, for a different reason.** Not exhaust speed
      (raising Vj raises `P_ideal = T(V₀+Vj)/2`; high Vj needs a choked throat, and
      this inlet sits at Mach 0.157 against a choke needing 0.157 A_fan). The real
      basis is **capture-area matching**: a fixed 1.00 A_fan mouth is 3.84× too
      small at 50 km/h and **1.82× oversized at 350 km/h**, spilling 1,923 mm².
      Recoverable spillage at 350 km/h is 3.34 / 5.01 / 6.68 N at loss factors
      0.30 / 0.45 / 0.60 (4.0 / 6.0 / 8.0 % of total drag). That is a drag
      argument, and it is worth having: sliding duct nets **+5.26 N** after paying
      160 g, lip nets +6.24 N after 60 g, vanes +2.90 N after 45 g.
    - **Defect found in the project's own artifacts:** `duct_results.json:bl.verdict`
      tests the diverter gap against 3× the **laminar** BL (3.0 mm vs 2.744 mm,
      passes) while the same object carries `delta_turbulent = 2.8021 mm`, which is
      **1.07× the gap**. At Re 245,329 over 90.6 mm the flow is turbulent, so the
      verdict tests the case that cannot happen.
    - **What would make it trustworthy:** measure CD0 (250 km/h at 6S holds only
      if CD0 < 0.0093, so the verdict is robust, but every newton inherits the
      0.030 estimate); measure or CFD `K` (everything in the K table is linear in
      an assumed constant); and run the report's own 10-minute bench test at **pack
      voltage, not bench rpm**, where the expected gain is 3.34 N and not 4.25 N.

**A trap worth carrying forward:** `checkMesh`'s cell numbers are 0-based
positions in the element list, and the mesh file's `$Elements` tags are NOT those
numbers — tags run 200729…507897 and are not sequential. Indexing by `tag - 1`
silently returns a healthy cell (it gave V 1.405e-09 and a 1.886 mm shortest edge
for "202471", against the true 7.8965e-15 and 0.858 mm). Match by value instead.

Three retractions are recorded rather than quietly fixed, because all three were
confident and all three were wrong. The first: `potentialFoam` was thought to be
failing for an unknown reason — it was a missing `Phi` solver entry in
`system/fvSolution`, which I had rewritten myself. The second and worse: I
concluded from a laminar A/B that turbulence was "ruled out as the cause", when
both arms of the A/B shared a broken starting field; the agreement between them
measured the field, not the physics. The third: I then attributed the bad start
to an inherited `0/phi` and wrote it into this file as the next step — reading
`potentialFoam`'s `createFields.H` showed it zeroes `U`'s internal field and
builds `phi` with `NO_READ`, so neither file is ever read. Three wrong theories
in a row on one symptom is the argument for the fourth thing I did instead:
run the empty box, and let a control settle it.

One correction worth carrying: `repair-analysis.py` first reported that **no** node
move could repair the collapsed cell, because it took `abs()` of the apex's signed
distance to the opposite face and so pushed the apex *through* the face it was
meant to retreat from, inverting the cell it was repairing. With the sign kept, a
2.30 µm move gives aspect 1e-3 at +2.050e-12 m³ minimum neighbour volume. That is
the third *dropped-sign-or-unchecked-assumption* error in this programme (the
rotor winding sign, the A/B reading, and this one) — a separate list from the
three *wrong theories about the solver* retracted above. Signed quantities stay
signed until the final magnitude; a shared input is never evidence about a
differing one; and a theory about what a file contains is worth nothing until
the source that reads it has been opened.

One number needs reconciling before CD0 is quotable: **wetted area has three
values** — 1.4496 m² measured off the mesh's own triangles, 1.5868 m² in the CD0
build-up, 1.6719 m² in §1 here. They may not all be the same quantity (1.6719 is
attached to the printed shell, which has an inner surface), but the spread is up
to 15 % and CD0's own allowance is only 10 %, so the drag basis is currently
softer than the build-up claims.

---

## 7. Tooling — what I want added, and why

Present and sufficient: gmsh 4.15.2, trimesh 4.10.0, pyvista 0.46.4, cadquery 2.7.0 / OCP 7.8.1.1,
scikit-image 0.25.2, scipy 1.16.3, numpy 2.2.6, matplotlib 3.9.2, pandas 2.2.3.

Missing, in order of how much it would change the answers:

1. **A panel/unsteady aero code that can do flutter.** Everything above is static VLM plus hand
   divergence algebra, which is why 79 km/h is a bound and not a solution. `avl` (or a Python
   equivalent) would give real eigenvalues instead of a two-degree-of-freedom estimate.
2. ~~**OpenFOAM for the `Ubuntu2404` distro**~~ — **IT IS ALREADY INSTALLED; this request was
   based on a wrong premise.** `/usr/lib/openfoam/openfoam2406`, v2406, with `simpleFoam`,
   `snappyHexMesh`, `checkMesh`, `foamToVTK` and friends on PATH inside the distro. The drag
   polar is still the largest single uncertainty (CD0 0.0206 ± a factor that only a solution
   settles) and it still feeds drag, power, thrust and the whole 480 km/h verdict — but this is
   now a *run the solver* task, not an *install the solver* task. Watch the WSL2 cap
   (`~/.wslconfig`: memory=2500MB, processors=4) and bound the cell count accordingly.
3. **`rtree`** — two separate geometry scripts (`bays2.py`, `aero3/s5_verify.py`) died on
   `ModuleNotFoundError: No module named 'rtree'` from `Path3D.polygons_full`. One pip install
   removes a recurring dead end in section-area and deviation measurement.
4. **A boolean/repair engine with provenance.** Four separate versions were needed to fix inside-out
   bodies, inconsistent winding and slivers; `manifold3d` via trimesh is already the best of what is
   installed but it silently accepts a wrong-size artefact (see item 1 of §6).
5. **A balance rig model.** No tool here checks that a printed rotor is statically and dynamically
   balanced, and no physical balancing is possible on this host.

Not needed: more mesh formats, more slicers, a CAD GUI. The bottleneck is physics, not geometry.

---

## 8. Where the evidence lives

| purpose | path |
|---|---|
| 480 km/h and balance, with corrections | `REPORT_480KMH_EDF_LIMIT.md` |
| aero mesh recipe + 11 dead ends | `REPORT_AERO_MESH.md` |
| aero mesh checkMesh audit + collapsed-cell analysis | `aero3/REPORT_AERO_MESH_AUDIT.md` |
| first solver run (diverges) + patch/flags traps | `aero3/REPORT_FIRST_SOLVER_RUN.md` |
| sliver singularity: six 3.2 µm needles, localised | `aero3/REPORT_SLIVER_SINGULARITY.md` |
| sliver repair + why it did not fix the start | `aero3/REPORT_WELDED_MESH.md` |
| **empty box: the case config is sound, the mesh is not** | `aero3/REPORT_EMPTY_BOX.md` |
| **non-orthogonality A/B: 3 arms, none rescued, `limited 0.5` worse** | `aero3/REPORT_ORTHO_AB.md` |
| **inlet area audit, T/W budget, movable-duct value, 179 checks** | `aero3/REPORT_INLET_TWR.md` |
| gate for the inlet report: 179 checks + 9 mutants | `aero3/verify-inlet-report.py`, `aero3/redtest-inlet.py` |
| gate for a solver run: converged or not | `aero3/solver-gate.py` |
| gate for a starting field: freestream or not | `aero3/u-field-audit.py` |
| gate for the welded mesh: 17 claims, 2 meshes | `aero3/verify-welded-report.py` |
| aeroelastic verdict + owner choices | `controls/AEROELASTIC_VERDICT.md` |
| hinge/linkage/servo chain (v23→v31) | `REPORT_V23…`, `V25`, `V28`, `V29`, `V31` |
| structural report and 9 g gate | `struct/REPORT_STRUCT.md`, `airframe/v20_9g_gate.json` |
| rotor geometry and motor research | `edf3/REPORT_ROTOR_GEOMETRY.md`, `edf3/motor_research.md` |
| airframe revisions v6→v28 | `airframe/REPORT_V7…V20.md`, STLs per version |

Four numbers in this file were wrong in earlier versions and are corrected here: the 480 km/h thrust
margin, the airframe mass (35.4 kg → 2.00 kg), the CG target (986 mm was aft of the neutral point at
938.9 mm), and torsional divergence (95–141 → 79 km/h). If a later document cites the old values, this
one wins.