# Internal blade geometry — 92 mm EDF rotor and stator

Status: **geometry built and gated; three of my own analysis figures corrected.**
Not CFD-analysed here — momentum theory anchored to a measured bench point, not a
solved field. (OpenFOAM *is* installed on this host, see §"Where the flow numbers
stand"; the earlier claim that it was absent was wrong.)

This closes the objective item "internal blade geometry". It also corrects four
figures this report previously published, each one found by measuring the built
geometry instead of re-reading the model that assumed it.

## Design point — inherited from measurement, not chosen

From `REPORT_480KMH_EDF_LIMIT.md` §4, which derives it from the drag requirement:

| quantity | value | source |
|---|---|---|
| exit diameter | 92.0 mm | optimum by bisection on exit area |
| hub/tip ratio | 0.40 → hub 36.8 mm | shaft + wall |
| annulus area | 55.84 cm² | π(R_tip² − R_hub²), as built |
| exit velocity | 188.8 m/s | Ve/V0 = 1.416 at 480 km/h |
| mass flow | 1.535 kg/s | ρA·Ve |
| pressure rise | 11,971 Pa | thrust/area |
| rotor speed | 42,110 rpm | tip Mach 0.596 at 202.8 m/s |
| solidity | 0.70 → 9 blades | 17.1 mm chord, section Cl 0.61 |
| **shaft** | **5.0 mm** | HET 700-68 / HET 9305-700, `motor_research.md` |
| **bore** | **5.1 mm** | shaft + 0.05 mm radial FDM clearance per side |

## What was built

`C:\kictmp\edf\rotor_geom.py`, outputs in `D:\ep-audit-evidence\gripen\edf3\`.

Each blade is lofted through 13 span stations × 50 ring points (26 chord points on
the upper surface, 24 on the lower, closed) with a NACA 4-digit thickness
distribution (root 2.6 mm, tip 0.85 mm), a circular-arc camber line scaled by
`sin(π(0.15 + 0.7s))` peaking near 60 % span (camber 0.4° at the ends, 4.0° at
mid-span, Cl ≈ 0.61), and free-vortex twist.

| part | triangles | watertight | volume | extents |
|---|---|---|---|---|
| `rotor_blade.stl` (untrimmed) | 1,300 | **yes** | 0.5875 cm³ | 8.05 × 18.53 × 27.6 mm |
| `rotor_blade_trimmed.stl` | 1,506 | **yes** | 0.5861 cm³ | tip at R = 46.000 mm |
| `hub.stl` | 512 | **yes** | 27.0794 cm³ | 36.8 × 36.8 × 26.0 mm |
| `stator_ring.stl` | 96 | **yes** | 1.8547 cm³ | 92.0 × 92.0 × 14.0 mm |
| `rotor_assembly.stl` | 14,066 | **yes** | **32.3546 cm³** | 91.26 × 92.0 × 26.0 mm |

The assembly's X extent (91.26 mm) is legitimately shorter than its Y extent
(92.0 mm): the shape has 9-fold symmetry at 40° spacing, and 40° is not a
multiple of 90°, so the axis-aligned bounding box is not square. The *tip
diameter* is 92.0 mm in every radial direction, which is what the gate measures.

Rotor mass in PLA at 1240 kg/m³: one blade **0.727 g**, hub 33.578 g, assembly
**40.1 g** (32.3546 cm³ × 1.24).

### The rotor is trimmed to the hub diameter

The blade's chord is twice its thickness at the tip, so the untrimmed tip reaches
**R = 46.62 mm** — past the R_tip = 46.00 mm that the 55.84 cm² annulus and a Ø92
shroud are defined by. A part larger than the annulus it is sized for is not a
detail: the shroud would foul. The generator now intersects the blade with a Ø92
cylinder **before** the polar array, so the printable part and the annulus area
cannot disagree, and raises rather than writing a part whose tip is not at R_tip.
Trim cost: 0.0123 cm³ of blade material.

## Four corrections to what this report previously published

### 1. The shaft bore was the wrong diameter (Ø10 for a Ø5 shaft)

`build_hub()` used `inner = 0.005  # 5 mm shaft bore` as a **radius**, producing a
**Ø10.0 mm** bore. The design point has always specified a 5 mm shaft. Now
`SHAFT_D_MM` (5.0) + `BORE_CLEARANCE_MM` (0.05/side) → `BORE_D_MM` = 5.1, recorded
in `rotor_design.json` so a reader can check it without opening the source.

The arithmetic, so it can be checked by reading rather than by trusting:
`BORE_D_MM = ROTOR_SHAFT_D + 2 × ROTOR_BORE_CLR = 5.0 + 2 × 0.05 = 5.1 mm`. Both
are environment-overridable (`ROTOR_SHAFT_D`, `ROTOR_BORE_CLR`) for a different
motor can, and `build_hub(bore_d_mm=...)` now takes a **diameter**, never a
radius. Measured off the saved STL: the hub's minimum radius is 2.550 mm, so the
bore is 5.100 mm.

This is the defect the gate was written for. It survived a "regenerate" because
the ad-hoc rebuild script read a **cached** `hub.stl` from disk instead of
calling the generator.

### 2. The root area was a bounding rectangle, not the material

The root section area was taken as chord × thickness = **40.489 mm²**. A NACA
section fills only **0.6801** of its rectangle, so the real material area is
**27.622 mm²** — 1.466× smaller — and the centrifugal stress is 1.466× higher.

### 3. The mass centre was assumed, not measured

`r_cg = R_HUB + 0.42(R_TIP − R_HUB) = 29.99 mm` guessed where the loading peaked.
The **measured** volume centroid is **29.96 mm**, and the centrifugal load follows
the built blade's own mass (0.727 g), not a nominal one.

### 4. The blade is in UNSYMMETRIC bending, not simple bending

The root section is staggered **60.17°** by the free-vortex twist
(`atan2(193.2, 110.8)`), and its principal axis sits at **32.1°** (principal
second moments 13.93 and 535.33 mm⁴). The axial-load moment about the tangential
axis is therefore **not** aligned with a principal axis, and `σ = M·c/I` — which
assumes it is — understates the peak by **1.939×**.

The correct field is the linear one that satisfies force and moment equilibrium:

    σ(x, y) = a·x + b·y,   with ∫σ dA = 0,  ∫σy dA = 0,  ∫σx dA = M

solved from the signed centroidal second moments (I_x −286.05, I_y −95.83,
I_xy −153.06 mm⁴), and the extreme value taken at the polygon's actual vertices —
the corners of the bounding box are not on the section.

## Stress, recomputed from the built geometry

| quantity | previously published | **measured now** |
|---|---|---|
| blade mass (PLA) | 0.728 g | 0.727 g |
| r_cg | 29.99 mm | 29.96 mm |
| centrifugal force | 424.9 N | 423.5 N |
| root section area | 40.489 mm² | **27.622 mm²** |
| σ centrifugal | 10.49 MPa | **15.33 MPa** |
| σ bending | 5.84 MPa | **11.33 MPa** |
| **combined** | **16.34 MPa** | **26.66 MPa** |

The bending field is verified, not asserted: integrating it over the section by
independent numerical quadrature (1400² grid) gives
**∫σ dA = −0.009 N**, **∫σy dA = 0.007 N·mm**, and **|∫σx dA| = 102.487 N·mm
against 102.497 applied** — relative residuals of 2.9 × 10⁻⁵, 6.7 × 10⁻⁵ and
1 × 10⁻⁴. If those had not vanished the magnitude would be meaningless.

Safety factors against the measured allowables (PLA bulk yield 68 MPa flat, 41 MPa
interlayer upright; PA11-CF interlayer 20 MPa):

| orientation / material | SF published | **SF measured** | verdict |
|---|---|---|---|
| PLA printed **flat** (load in-plane) | 4.16 | **2.55** | viable |
| PLA printed **upright** (load across layers) | 2.51 | **1.54** | acceptable, thin |
| PA-CF printed **upright** | 1.22 | **0.75** | **FAILS** |

The last row changes this report's own conclusion. It previously called PA-CF
"marginal"; at the measured stress it does not survive the design load at all.
Print the rotor **flat, in PLA**. Carbon-filled filament is not automatically the
better choice — PA11-CF's interlayer adhesion (20 MPa) is worse than PLA's
(41 MPa) despite similar bulk strength.

## The gate

`rotor_check.py` measures the **saved STL** and exits non-zero on any violation.
14 invariants, currently 14 PASS / 0 FAIL:

body count 10 · watertight 10/10 · blade count 9 · tip diameter 92.0 ± 0.05 ·
shaft bore 5.1 ± 0.1 · bore is a through hole (0 ray crossings at r = 0.3 mm) ·
blade root on hub (gap +0.0002 mm) · hub wall 15.850 mm ≥ 0.3 · blade clearance
4.950 mm ≥ 1.0 · no blade vertices buried in the hub · blades identical (volume
spread 3 × 10⁻⁸) · all bodies wound solid (no negative signed volume) · assembly
volume positive (32.3546 cm³) · `rotor_design.json` reconciles with the part
census (trim drift 0.038 %, and the trim may only ever remove material).

**Red/green**: on the pre-fix `rotor_assembly_v3.stl` the gate reports
**13 PASS / 1 FAIL — shaft bore 10.0000 mm**, exit 1. On the current part,
14 PASS, exit 0. A gate that has never been seen red has not been tested.

Four of the invariants exist because of defects found while writing this report:
the shaft bore (Ø10 where the design says Ø5), the winding check (a hub with
negative signed volume plus positive blades summed to 21.80 cm³ instead of
32.35, and a slicer reads the hub as a void), the assembly volume sign, and the
cross-file reconciliation that catches a stale cached part surviving a rebuild.

## Reproducibility

The checked-in `rotor_geom.py` writes **beside itself** (`ROTOR_OUT` overrides)
and is self-contained: run from a scratch directory holding only the script, it
reproduces `rotor_assembly.stl` **bit-for-bit** — SHA-256
`5A7B19CDBD7282487AB2B54DD15681F5E94B2F1084E9BCEFEBB38AC5149C35FE` from both
trees. `rotor_check.py` likewise defaults to the part beside it, so the gate
grades the artefact in the repo rather than whatever is on the authoring machine.

## Where the flow numbers stand

- **Efficiency is still a static-thrust fit.** 0.582, calibrated to a HET
  9305-700 bench point, extrapolated to 1.42× flight speed. Tip Mach 0.596 means
  compressibility and shock losses near the tip are real and are not in this
  model.
- **OpenFOAM is installed on this host** — WSL distro `Ubuntu2404`,
  `/usr/lib/openfoam/openfoam2406` (v2406), with `simpleFoam`, `snappyHexMesh`,
  `checkMesh` and `foamToVTK` present (`foamRun` is not; 2406's launcher naming is
  not what is on PATH here). The earlier statement in this report that there is no
  solver on this host was **false** and is withdrawn.
- A volume mesh already exists at
  `D:\ep-audit-evidence\gripen\aero3\gripen_aero_volume.msh` (65.5 MB, 1.34 M
  lines, Gmsh 4.1, physical groups aircraft/farfield/fluid). It has **not** been
  run through a solver, so it is a mesh, not a result, and nothing here depends on
  it yet.
- The 9-blade / 17.1 mm chord choice comes from a solidity target, not a
  blade-element optimum. A BEMT sweep over blade count and chord is the next
  honest step and is not done.

## Honest limits

- Root fillet is not modelled: the sharp root-to-hub junction is a stress
  concentration the 2.55 SF does not cover.
- The hub is solid. A real part needs a motor can interface, a balance boss and a
  spinner.
- The centrifugal load at 42,110 rpm assumes the rotor reaches design speed; the
  measured unit does not (see the 302 km/h best-case result), so the stress here
  is the design case, not an observed one.
- Print time and support strategy are not estimated.
