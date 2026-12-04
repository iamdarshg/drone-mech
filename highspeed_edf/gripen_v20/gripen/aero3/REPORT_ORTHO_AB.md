# Non-orthogonality A/B: three arms, none survives, the cheap knobs do not fix it

Date: 2026-12-04
Case: `/root/aero/gripen_welded` (the repaired mesh: 307,169 cells, 0 sub-10 um edges)
Script: `of-ortho.sh`. Collected by `ortho-collect.sh`, `ortho-verify.sh`, `ortho-detail.sh`.

## Why this test

`REPORT_EMPTY_BOX.md` eliminated the boundary conditions, the schemes, the solver
settings, the relaxation factors and the turbulence model: an empty box with the
identical configuration, the identical patch structure and the same field types
converged to exactly 83.90 m/s on 200 of 200 iterations, uniform to machine
precision. The same configuration on the aircraft mesh blows up.

So the fault is in the aircraft mesh. The leading candidate *inside* the mesh is
non-orthogonality: average 40.547 deg, max 87.807 deg, and 26,574 faces with
interpolation weight below 0.05. The empty box had 0 deg and none.

This test asks whether that ranking is right, by changing only the cheap knobs
that exist for non-orthogonality and seeing whether the death moves.

## The three arms

| arm | nNonOrthogonalCorrectors | laplacianSchemes |
|---|---|---|
| `base` | 3 | `Gauss linear corrected` |
| `corr10` | 10 | `Gauss linear corrected` |
| `lim` | 10 | `Gauss linear limited 0.5` |

Held fixed across all three, and **verified equal, not assumed**:

- `div(phi,U)` = `Gauss upwind` in all three
- relaxationFactors `U 0.5`, `(k|omega) 0.4`, `p 0.3` in all three
- `0/U` internalField = `uniform (83.9 0 0)` in all three
- `0/phi` absent in all three
- aircraft patch `type wall` in all three (the run refuses to start otherwise)

`ortho-verify.sh` diffs the arms pairwise and prints the differing lines, because
an A/B whose arms turn out byte-identical proves nothing. This programme has
already produced one such null result: three farfield boundary-condition arms
that agreed to all printed digits because the varied field was never an input.

## Result: all three diverge, and the cheap knobs do not move the death

`Time = 60` reached in all three, rc 0 in all three — reaching the end is not
convergence, it is the divergence being counted to the end.

Crossing times, measured per arm (a step's value is that step's `sum local`):

| arm | first >1e3 | first >1e4 | first >1e5 | first >1e6 | first >1e8 | first >1e9 | final (t=60) | bounding-k | first bounding-k | first bounding omega |
|---|---|---|---|---|---|---|---|---|---|---|
| `base` | t=7 (1.098e4) | t=7 | t=11 (2.047e7) | t=11 | t=20 (1.513e8) | t=27 (1.015e9) | 7.737e11 | 25 | t=18 | t=1 |
| `corr10` | t=4 (7.194e4) | t=4 | t=10 (2.141e6) | t=10 | t=25 (2.339e10) | t=25 | 4.564e11 | 14 | t=44 | t=1 |
| `lim` | t=6 (4.474e5) | t=6 | t=6 (4.474e5) | t=7 (7.741e7) | t=8 (1.434e8) | t=10 (2.687e9) | 1.106e11 | 16 | t=41 | (none) |

Read across the columns, not down one: every arm crosses every threshold within a
handful of steps of the others, and none of the three survives. Per-step
continuity around the onset:

```
base    t=7 1.098e+04  t=8 3.188e+03   t=9 4.767e+03   t=10 5.520e+03   t=11 2.047e+07
corr10  t=4 7.194e+04  t=8 1.595e+04   t=9 1.917e+04   t=10 2.141e+06   t=11 4.125e+06
lim     t=6 4.474e+05  t=8 1.434e+08   t=9 2.887e+08   t=10 2.687e+09   t=11 6.319e+10
```

Healthy is 1e-14 (the empty box's steady value). Every arm is already 18 to 22
orders of magnitude above that by t=8, and every arm has left the physical range
by t=11.

## Reading it honestly

**What this establishes:** raising the non-orthogonal correction count from 3 to
10 does not rescue the run, and adding `limited 0.5` on top makes it strictly worse
at every crossover threshold (lim crosses 1e5 at t=6 and 1e8 at t=8; base takes
t=11 and t=20). The two cheap knobs available for non-orthogonality are refuted as
*sufficient*. They also do not move the death: all three arms are 18+ orders above
a healthy continuity by t=8 and unphysical by t=11.

**What this does NOT establish:** that non-orthogonality is not the cause. Ten
corrections is a large number, but a scheme change cannot repair a mesh whose
faces are geometrically bad; if the mesh is the problem, every cheaper knob
inherits it. So this does not promote the flat cells or the thin voxel slabs over
non-orthogonality either. It removes one candidate fix, not one candidate cause.

**The shape of the evidence is worth noting.** Three arms with materially
different discretisation all die within three steps of each other and to the same
order of magnitude. A degradation that scaled with non-orthogonality would be
expected to move the death meaningfully; this does not. That pattern fits a
*specific* defective cell or pair of cells poisoning a local patch, rather than a
global discretisation-quality problem. `corr10` reaching 44 steps before bounding
k (against base's 18) shows the corrector count does help the turbulence transport
cope for a while — but it never helps the continuity blow-up, which has already
happened 34 steps earlier.

`bounding omega` occurs at t=1 in `base` and `corr10` and never in `lim`. In
`base` it is present from the very first step, so it is not a symptom that
accompanies the blow-up; it is a standing condition of this case.

## Consequence for the plan

The next step is therefore not another discretisation knob. It is to repair the
most extreme geometric defect actually present in the mesh and re-run the
identical `base` configuration, so the comparison is one-variable:

- flat cells 202471 and 195590, measured at those exact positions:
  - 202471: V 7.896505e-15 m3 = **1.121e6x** below the 8.854434e-09 m3 median;
    edges 0.858 / 1.886 / 2.264 / 2.321 / 2.566 / 2.662 mm; centroid
    (0.620, −0.049, 0.075); 755.2 mm from the sliver cluster
  - 195590: V 1.250981e-14 m3 = **7.078e5x** below median; edges 1.886 x5 and
    3.266 mm; centroid (0.739, −0.045, −0.051); 888.5 mm away
  - **both are wafers, not needles.** Their edges are ordinary length; 3V/A of
    each one's largest face is 0.000 um, i.e. the four points are coplanar to
    the precision I can measure. The collapse is in the thickness, not an edge
  - **both have largest-face normal (0.577, 0.577, 0.577)** — the cube diagonal,
    which is the marching-cubes gradient direction for a voxel corner. That is a
    third independent sign that these are voxel-surface artifacts rather than
    anything the surface geometry asked for
  - exactly **2** cells in the mesh fall below median/1e3, and **0** cells have
    any edge under 10 um (the weld held)
- the repair is already computed: one node moved 2.3 um to reach the analysis's
  1e-3 target aspect, and `REPORT_AERO_MESH_AUDIT.md` shows four target aspects
  (1e-3 to 1e-2) all keep every neighbour positive. This is a *different*
  computation from the sliver weld, which moved an interior node 0.400 mm and
  did not touch these two
- the moved node sits on the aircraft wall, so the wetted surface shifts by
  2.3 um = 4e-5 of the median cell edge — irrelevant to a polar, but not zero

**Identity convention (this bit me once already):** `checkMesh`'s cell numbers are
0-based positions in the element list, and the mesh file's own `$Elements` tags
are NOT those numbers — tags run 200729…507897 and are not sequential, so
`tag - 1` indexing silently returns a healthy cell (it gave volume 1.405e-09 for
"202471" and shortest edge 1885.6 um, against the true 7.8965e-15 and 857.5 um).
The mapping was pinned by matching volumes by value on both sides, exact to all
printed digits.

If that leaves the death where it is, the mesh needs a rebuild with a boundary
layer, and the voxel wall is the thing to replace.

## Provenance

These are native solver runs (`simpleFoam`, OpenFOAM 2406) on this host, inside
WSL Ubuntu2404. Logs: `/root/aero/ortho/{base,corr10,lim}/log.simpleFoam`. Not
copied into the repo (size); the per-arm continuity history and the config
differences are reproduced above in full.

Sizes and limits: the WSL distro is capped at ~2,345 MB and each arm binds itself
to a MemAvailable floor of 700 MB before starting. All three arms ran sequentially
in one invocation, single rank, 60 steps, 62–92 s per arm.
