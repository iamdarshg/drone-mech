# Internal blade geometry — 92 mm EDF rotor and stator

Status: **geometry built, watertight, and stress-checked.** Not CFD-analysed (there is no
OpenFOAM on this host), so every flow number here is momentum theory anchored to a measured
bench point, not a solved field.

This closes the objective item "internal blade geometry", which no earlier round delivered —
`gripen-blades` produced only motor research (12,411 B) and four NACA coordinate files.

## Design point — inherited from measurement, not chosen

From `REPORT_480KMH_EDF_LIMIT.md` §4, which derives it from the drag requirement:

| quantity | value | source |
|---|---|---|
| exit diameter | 92.0 mm | optimum by bisection on exit area |
| hub/tip ratio | 0.40 → hub 36.8 mm | 5 mm shaft + hub wall |
| annulus area | 55.84 cm² | π(R_tip² − R_hub²), as built |
| exit velocity | 188.8 m/s | Ve/V0 = 1.416 at 480 km/h |
| mass flow | 1.535 kg/s | ρA·Ve |
| pressure rise | 11,971 Pa | thrust/area |
| rotor speed | 42,110 rpm | tip Mach 0.596 at 202.8 m/s |
| solidity | 0.70 → 9 blades | 17.1 mm chord, section Cl 0.61 |

## What was built

`C:\kictmp\edf\rotor_geom.py`, outputs in `D:\ep-audit-evidence\gripen\edf3\`.

Each blade is lofted through **13 span stations × 50 ring points** (26 chord points on the upper
surface, 24 on the lower, closed) with:
- a **NACA 4-digit thickness distribution** whose root section is 2.6 mm and tip 0.85 mm — the root
  is thick because that is where the bending moment is;
- a **circular-arc camber line** scaled by a loading function `sin(π(0.15 + 0.7s))` that peaks near
  60 % span, so camber runs 0.4° at the ends and 4.0° at mid-span (Cl ≈ 0.61);
- **free-vortex twist** — stagger = `atan2(v_ax, v_θ)` with `v_θ ∝ 1/r` about the design swirl of
  63.3 m/s at mean radius, which is what makes the work distribution uniform rather than a
  constant-angle guess;
- a 64-sided hub barrel with a 5 mm shaft bore, and a 8-vane outlet guide ring (NBLADES − 1) whose
  vanes are real closed solids swept from hub to tip.

| part | triangles | watertight | volume | area | extents |
|---|---|---|---|---|---|
| `rotor_blade.stl` | 1,300 | **yes** | 0.5875 cm³ | 10.53 cm² | 8.05 × 18.53 × 27.6 mm |
| `hub.stl` | 512 | **yes** | 25.571 cm³ | 57.88 cm² | 36.8 × 36.8 × 26.0 mm |
| `stator_ring.stl` | 96 | **yes** | 1.8547 cm³ | 63.40 cm² | 14.0 × 92.0 × 92.0 mm |
| `rotor_assembly.stl` | 12,212 | **yes** | 30.859 cm³ | 152.64 cm² | 36.8 × 36.8 × 59.0 mm |

Rotor mass in PLA at 1240 kg/m³ = **38.3 g** for the assembly; one blade 0.73 g.

## Two bugs of my own, both caught by measurement rather than by inspection

1. **Ring size mismatch.** `blade_section()` returns `2·N_CHORD − 2 = 50` points per station, but
   the loft loop assumed `N_CHORD = 26`. The result was *closed and watertight yet geometrically
   mangled* — 676 triangles, 0.0728 cm³ for a blade that should be ~0.59 cm³, with a radial extent
   of 13.8 mm instead of 27.6. **Watertightness alone did not catch it; the volume did.** Fixed by
   taking the ring size from the array: `n = verts.shape[1]`, with an assertion that every station
   has the same count.
2. **Stator vanes were open ribbons.** The vane corner was built as
   `[dx, rr·ca + dy·sa·0.0, rr·sa]` — the tangential term multiplied by zero — so each vane was a
   flat sheet in the axial/radial plane with no thickness, 0 volume, not watertight. Rebuilt with
   the proper frame `x = axial`, `y = r·ca − t·sa`, `z = r·sa + t·ca`, four side quads plus both end
   caps per vane.

## Stress, recomputed from the built geometry's own mass

Centrifugal force at the root uses the actual blade mass and the actual centre of gravity
(`r_cg = R_hub + 0.42(R_tip − R_hub)`, outboard because the loading peaks there), at
ω = 2π·42,110/60 = 4,410 rad/s:

| quantity | value |
|---|---|
| blade mass (PLA) | 0.728 g |
| r_cg | 29.99 mm |
| centrifugal force | **424.9 N** |
| root section (chord × t) | 40.49 mm² |
| σ centrifugal | 10.49 MPa |
| aero load per blade | 7.43 N |
| σ bending | 5.84 MPa |
| **combined** | **16.34 MPa** |

Safety factors against the measured allowables (PLA bulk yield 68 MPa flat, 41 MPa interlayer
upright; PA11-CF interlayer **20 MPa**):

| orientation / material | SF | verdict |
|---|---|---|
| PLA printed **flat** (load in-plane) | **4.16** | viable |
| PLA printed **upright** (load across layers) | 2.51 | acceptable |
| PA-CF printed **upright** | 1.22 | **marginal** |

**The finding that matters for the build:** print orientation is a design parameter, not a slicer
setting, and the carbon-filled filament is *not* automatically the better choice — PA11-CF's
interlayer adhesion (20 MPa) is worse than PLA's (41 MPa) despite similar bulk strength. Print the
rotor flat in PLA or accept a 1.2 SF in PA-CF.

## Honest limits

- **No CFD.** Tip Mach 0.596 means compressibility and shock losses near the tip are real and are
  *not* in this model. The momentum-theory efficiency (0.582, calibrated to a HET 9305-700 bench
  point) is a static-thrust fit and will overstate efficiency at 1.42× flight speed.
- The 9-blade/17.1 mm chord choice comes from a solidity target, not from a blade-element optimum;
  a BEMT sweep over blade count and chord would be the next honest step and is not done.
- Root fillet is not modelled — a sharp root-to-hub junction is a stress concentration the 4.16 SF
  does not cover.
- The hub is solid; a real part needs a motor can interface, a balance boss, and a spinner.
- Print time and support strategy are not estimated.