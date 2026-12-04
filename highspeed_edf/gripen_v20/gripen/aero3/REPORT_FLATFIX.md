# The flat-cell repair: real progress, and not the fix

`aero3/msh-flatfix.py` repaired the two coplanar cells that `checkMesh` reported as
`cells 2` with max aspect ratio 4464.2025. This records exactly what that repair
changed and what it did not.

## What was repaired

Both cells were **wafers, not needles**: ordinary edge lengths, thickness
collapsed to zero, four points coplanar to measurable precision.

| cell | volume | below median 8.854434e-09 | edges [mm] | centroid |
|---|---|---|---|---|
| 202471 | 7.896505e-15 | 1.121e6× | 0.858 / 1.886 / 2.264 / 2.321 / 2.566 / 2.662 | (0.620, −0.049, 0.075) |
| 195590 | 1.250981e-14 | 7.078e5× | 1.886 ×5, 3.266 | (0.739, −0.045, −0.051) |

`3V/A_max` of each one's largest face is **0.000 µm**, so the four vertices are
coplanar. Both largest-face normals are **(0.577, 0.577, 0.577)** — the cube
diagonal, which is the marching-cubes gradient direction for a voxel corner. That
is independent evidence these are voxel-surface artifacts rather than anything
introduced by the weld.

The repair moved **exactly two nodes**, both on the aircraft wall:

| node | cell | displacement | direction | aspect before → after |
|---|---|---|---|---|
| 13278 | 202471 | +2.300 µm | (0.5774, 0.5774, 0.5774) | 3.851e-06 → 1.000e-03 |
| 60529 | 195590 | +1.730 µm | (0.5773, −0.5774, −0.5773) | 1.389e-05 → 1.000e-03 |

Verified by reloading the written file: 307,169 cells unchanged, min volume
7.896505e-15 → 9.005779e-13, cells below 1e-12 m³ 2 → 1, total volume
187.923942 both sides, dV = −7.929657e-12 m³ (−0.00000000 %), no inverted cells.

The direction matters and was the second sign error of this programme: the lift
must be applied along `−normal` when the apex is on the negative side of its
opposite face. `repair-analysis.py` originally took `abs()` of that signed
distance, which pushed the apex THROUGH the face and produced the confident false
conclusion "every displacement breaks a neighbour". With the sign kept, all four
target aspects (1e-3 … 1e-2) keep every neighbour positive.

CAVEAT: both moved nodes are on the aircraft wall, so the wetted surface shifts
by up to 2.30 µm, which is 1.11e-03 of the median cell edge and ~3e-6 of chord.
Irrelevant to a polar; not literally zero.

## What it changed in the run (one variable: the mesh)

Identical `base` config both sides — 3 non-orthogonal correctors,
`Gauss linear corrected`, `div(phi,U) Gauss upwind`, relaxation U 0.5 / p 0.3 /
(k|omega) 0.4, endTime 60.

| measure | welded base | flatfix | verdict |
|---|---|---|---|
| checkMesh | `Failed 5` | **`Failed 4`** | improved |
| max aspect ratio | 4464.2025 (2 cells) | **245.10413 OK** | failure gone |
| max skewness | 6.6109678 / 283 faces | 6.6109678 / 283 faces | unchanged |
| faces interp. weight < 0.05 | 26,572 | 26,572 | unchanged |
| faces volume ratio < 0.01 | 205 | 199 | marginal |
| cells determinant < 0.001 | 109,455 | 109,452 | marginal |
| bounding-k events | 25 | **0** | improved |
| first continuity > 1e3 | t=7 (1.098e4) | **t=16** (3.952e3) | delayed |
| first > 1e5 | t=11 (2.047e7) | **t=20** (3.022e5) | delayed |
| first > 1e8 | t=20 (1.513e8) | **t=26** (3.303e8) | delayed |
| first > 1e12 | — | t=34 (3.411e12) | — |
| final t=60 `sum local` | 7.737e11 | 4.453e25 | worse |

Per-step continuity for the first 14 steps (healthy reference: the empty box
settles at 1e-14):

| t | flatfix | welded base |
|---|---|---|
| 1 | 0.0536 | 9.674e-03 |
| 2 | 0.0199 | 0.0248 |
| 3 | 4.503e-03 | 0.0204 |
| 4 | 0.0127 | 0.0639 |
| 5 | 0.0195 | 0.6586 |
| 6 | 0.0112 | 167.65 |
| 7 | 0.0175 | 10,979.8 |
| 8 | 0.0508 | 3,188.5 |
| 9 | 0.1477 | 4,766.9 |
| 10 | 0.3857 | 5,520.5 |
| 11 | 3.6308 | 2.047e7 |
| 12 | 5.0465 | 5.068e6 |
| 13 | 8.3801 | 8.919e6 |
| 14 | 107.76 | 8.743e6 |

## The first plausible drag force, which is NOT a drag coefficient

The forces function object carries its own `writeInterval 100` under
`writeControl timeStep`, so a 60-step run writes no `postProcessing/*.dat` — the
only record is the per-step block in `log.simpleFoam`.

| t | fx [N] | fy [N] | fz [N] |
|---|---|---|---|
| 1 | **6.6517** | −4.4686 | 0.0289 |
| 2 | 95.683 | −71.150 | −8.530 |
| 3 | 90.504 | −73.458 | −3.203 |
| 4 | 41.179 | −54.622 | 3.258 |
| 5 | −22.00 | 33.06 | 23.13 |
| 8 | −6,743.6 | 26,065 | 15,735 |
| 20 | 6.157e15 | 2.8925e16 | −1.9554e15 |
| 60 | 6.0488e56 | 2.2912e57 | 2.584e57 |

q = 4311.52 Pa (rho 1.225, V 83.9 m/s). At t=1 that gives Cd = 0.00451 on
S = 0.85 × 0.402 = 0.342 m², 0.00319 on the scaled planform, 0.00154 on S = 1 m²
— **all implausibly low for this class (0.02–0.10 expected)**. t=1 is the first
step from a uniform start, not a converged answer. It is evidence that the forces
path works end to end, and it is not a drag coefficient.

## What this establishes and what it does not

Establishes: the two coplanar cells were a real mesh defect; the repair is
correct and verified; the repair removes one of checkMesh's five failures and
delays the divergence by roughly a factor of two in step count.

Does not establish: that flat cells were the cause of the divergence. The run
still dies. After the repair the surviving defects are max skewness 6.611 with
283 skew faces, 26,572 faces at interpolation weight < 0.05, 199 faces at volume
ratio < 0.01, and 109,452 cells with determinant < 0.001 — and `REPORT_WALL_YP.md`
shows those sit in a wall skin with y⁺ spanning 0.4 to 1.3e4 with no growth
layers. The next step is a near-wall rebuild to a target y⁺, not another scheme
knob: three scheme knobs have now been tested and none moved the death.
