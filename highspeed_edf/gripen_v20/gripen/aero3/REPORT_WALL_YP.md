# y+ on the aircraft wall, measured for the first time

`aero3/wallcells.py`. Reads the repaired mesh (`gripen_aero_volume_flatfix.msh`,
the one the flatfix run actually used) through the gmsh API, rebuilds the tet
connectivity, marks every cell that shares a face with an `aircraft` triangle,
and measures each cell's thickness exactly.

Thickness for a tet is exact, not an estimate: `V = A*h/3` with `A` the largest
face area, so `h = 3V/A_max`.

## Why this mattered

Three runs have diverged and every cheaper explanation has been eliminated: the
boundary set (three arms byte-identical), the turbulence model (confounded A/B
withdrawn), the starting flux (`potentialFoam` overwrites `U` internal field with
zero and builds `phi` with `NO_READ`), the solvers themselves (an empty box with
the same dictionaries converges at exactly 83.90 m/s). What had never been
measured is whether the wall treatment has a mesh it can work with.

## Result: the wall function is being asked to serve four orders of magnitude

`q = 0.5 rho V^2` at 83.9 m/s is 4311.52 Pa. `u_tau = V_inf sqrt(Cf/2)`, and
`Cf` for a body at Re ~2.3e6 is 0.003-0.006, so the band below brackets the
plausible range rather than picking one value.

| Cf | u_tau [m/s] | y+ min | y+ p10 | y+ median | y+ p90 | y+ max |
|---|---|---|---|---|---|---|
| 0.0030 | 3.2494 | 0.38 | 92.25 | 186.13 | 528.29 | 9,325.09 |
| 0.0045 | 3.9797 | 0.47 | 112.99 | 227.96 | 647.02 | 11,420.86 |
| 0.0060 | 4.5954 | 0.54 | 130.46 | 263.22 | 747.11 | 13,187.67 |

- **The median is inside the wall-function window** (30 < y+ < 300). This is not
  a "the first cell is 100x too thick" failure, and it is not a "y+ was never in
  the window" failure. Stating it as either would be wrong.
- **The p90 is outside it** (528-747) and **the max is two orders outside it**
  (9,325-13,188).
- **The min is 0.38**, which is wall-resolved territory, and a wall function is
  not valid there.

So a single `nutkWallFunction` / `kqRWallFunction` pair spans y+ 0.4 to 13,000 on
this surface. No single wall function is correct over that range.

## The mesh is a voxel skin, not a boundary layer

| quantity | value |
|---|---|
| cells | 307,169 |
| wall-adjacent cells | **169,966 (55.3 %)** |
| interior cells | 137,203 |
| aircraft triangles | 195,490 |
| farfield triangles | 5,238 |
| total volume | 187.923942 m3 |
| median cell volume | 8.854434e-09 m3 |
| inverted cells | 0 |

Thickness distribution (all cells): p0.1 5.148e-05, p1 2.780e-04, p5 3.936e-04,
p25 6.963e-04, **p50 1.142e-03**, p75 2.806e-03, p95 2.354e-01, p99 2.801e-01,
p99.9 3.192e-01 m.

Wall cells only: min 1.755e-06, p1 2.458e-04, **p50 8.592e-04**, p90 2.439e-03 m.
Interior only: min 4.217e-05, p1 3.482e-04, p50 2.282e-03 m.

The jump from a median wall thickness of 0.86 mm to a p95 of 235 mm is the whole
story: there is essentially **one thin cell at the wall and then a coarse
interior**, with no growth layers between. That is what produces 26,572 faces
with interpolation weight below 0.05 — those faces sit in the jump.

## Where the degenerate cells live

Normalised shape quality `6 sqrt(2) V / edge_max^3` (1.0 = regular tet):
p1 2.186e-03, p5 5.536e-03, p25 2.583e-02, p50 6.053e-02, p75 1.346e-01,
p95 4.508e-01, p99 6.208e-01.

| population | cells | wall-adjacent | interior |
|---|---|---|---|
| q < 1e-3 | 677 | 654 (96.6 %) | 23 |
| q < 1e-2 | 31,229 | 26,498 (84.9 %) | 4,731 |
| h < 1e-5 m | 2 | 2 (100 %) | 0 |
| h < 1e-4 m | 26 | 10 (38.5 %) | 16 |
| h < 1e-3 m | 136,228 | 102,155 (75.0 %) | 34,073 |

The bad cells are **wall-localised**, which is consistent with the wall-function
story and with the earlier finding that the surviving checkMesh failures are
thin-slab failures.

## What this does NOT claim

- **My `q` is not checkMesh's determinant.** checkMesh reports 109,452 cells with
  determinant < 0.001; my q < 1e-3 gives 677. Those are different metrics and I
  did not reproduce OpenFOAM's. The 109,452 figure is only ever quoted from
  checkMesh's own output, never from this script.
- **This does not prove the divergence is caused by y+.** A wall function clips
  and blends; y+ 0.4 and y+ 13,000 are both mis-served but neither is
  catastrophic on its own. What is established is that the wall treatment basis
  is inconsistent across the surface, which is a defect in its own right and
  which no amount of scheme tuning can repair.
- **y+ here is an estimate from an assumed Cf**, not a solved field. Measuring it
  properly needs a converged run, which is the thing being blocked.

## Ranked state after this measurement

1. **Wall treatment basis inconsistent**: y+ spans 0.4 to 1.3e4, one cell layer,
   median wall thickness 0.86 mm jumping to 235 mm. Measured here for the first
   time.
2. **26,572 faces at interpolation weight < 0.05**, 199 faces at volume ratio
   < 0.01, max skewness 6.611 with 283 skew faces. The flat-cell repair removed
   the high-aspect-ratio failure (4464.2025 -> 245.10413 OK) and delayed the
   blow-up from t=7 to t=16, and did not remove these.
3. Whether 1 or 2 is *the* trigger is not established. Both point at the same
   place: the mesh has no boundary layer, so a wall-function turbulence model
   has no valid basis on it.

The cheap next experiment, in order: rebuild the near-wall region with inflation
layers to a target y+ (not another scheme change), and if that is out of scope
for this machine, run the case **laminar with no wall functions at all** as a
control that removes the entire question — the earlier laminar A/B cannot serve
that purpose because it was run from the poisoned field.
