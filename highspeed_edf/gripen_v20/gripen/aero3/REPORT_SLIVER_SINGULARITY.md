# The potentialFlow singularity is six sliver cells at one point on the surface

**Date:** 2026-12-04
**Status:** cause of the bad starting field identified and localised; not yet repaired.

## What was wrong, in one line

`potentialFoam` did not fail for an unknown reason. It produced a field with a
2.98e7 m/s cell because six of the mesh's 307,169 cells are films 3.2 µm thick,
and they all sit within 1.7 mm of one point on the aircraft surface.

## Chain of evidence

1. `u-field-audit.py` measured the field `potentialFoam` wrote: 307,169 cells,
   |U| median **1.550085 m/s**, 23.5 % of cells below 1 m/s, only **25 cells**
   within 10 % of the 83.9 m/s freestream, and a single cell at **2.981794e+07
   m/s**. It is not a freestream, so runs 3 and the laminar arm — both starting
   from it — were never a test of anything.

2. `u-localise.py` found *where*. The top ten cells by |U| are:

   | cell | \|U\| m/s | x | y | z |
   |---|---|---|---|---|
   | 84486 | 2.9818e+07 | −0.1338 | −0.0398 | 0.1156 |
   | 105586 | 2.2837e+07 | −0.1332 | −0.0392 | 0.1156 |
   | 214836 | 1.2469e+07 | −0.1330 | −0.0387 | 0.1163 |
   | 214834 | 1.2448e+07 | −0.1344 | −0.0401 | 0.1163 |
   | 214838 | 4.2221e+06 | −0.1347 | −0.0397 | 0.1170 |
   | 214840 | 3.6496e+06 | −0.1340 | −0.0390 | 0.1170 |

   All within about 4 mm of **(−0.134, −0.040, 0.116)**. Only 109 cells exceed
   1e3 m/s, 25 exceed 1e4, 7 exceed 1e5, 6 exceed 1e6 — and every one of them is
   in that cluster. A boundary-condition fault would spread over a face of the
   box; this is a point.

3. `msh-singularity.py` asked whether a degenerate cell is there. Six of the
   twelve smallest cells in the whole mesh are inside 1.7 mm:

   | cell | volume m³ | rank by volume | distance to cluster |
   |---|---|---|---|
   | 84486 | 7.4362e-13 | 4th | 0.060 mm |
   | 105586 | 7.4361e-13 | 5th | 0.887 mm |
   | 214834 | 8.4296e-13 | 6th | 0.929 mm |
   | 214836 | 9.3499e-13 | 7th | 1.570 mm |
   | 214838 | 2.3237e-12 | 8th | 1.638 mm |
   | 214840 | 1.8137e-12 | 9th | 1.655 mm |

   The two smallest cells in the mesh (202471, 7.8965e-15 m³, and 195590,
   1.2510e-14 m³) are 755 mm and 888 mm away — a **different** defect, and the
   one checkMesh's `highAspectRatioCells` names.

4. `msh-surface-pinch.py` cleared the surface as a suspect. The six triangles
   within 2 mm have **normal coherence 0.958** (near-perfectly parallel) and
   areas 1.39–3.82 mm², i.e. *larger* than the global median 1.78 mm². The
   surface there is smooth, flat and well-formed. The defect is purely
   volumetric.

5. `msh-lattice.py` tested the obvious hypothesis — that the sliver sits on the
   4 mm voxel lattice, where marching cubes is ambiguous — and **killed it**.
   Ordinary control cells within 20 mm of the cluster also touch a lattice plane
   to 0.000 µm, as do both global-minimum cells. Alignment is not the
   discriminator. (Cheap hypothesis, falsified cheaply, recorded so it is not
   retried.)

6. `msh-sliver-cause.py` found the real discriminator — the shortest edge:

   | group | shortest edge | edge ratio (max/min) |
   |---|---|---|
   | six slivers at the cluster | **0.0032 mm** | 589–1177 |
   | two global-minimum cells | 0.858 / 1.886 mm | 3.1 / 1.7 |
   | ordinary cells within 20 mm | 1.875–4.617 mm | 1.9–10.8 |

   All six slivers have the *identical* shortest edge, **3.2 µm**, and exactly
   **six** cells in the entire mesh have an edge below 10 µm — these six, and
   nobody else. Across the mesh the shortest-edge p01 is 0.7256 mm and the
   median 1.8856 mm, so these are 590× below p01.

## Mechanism

Two marching-cubes vertices on the surface **nearly coincide** — for cell 105586
the raw lattice-unit coordinates were x ∈ {−33.5066, −33.0000, −33.3333,
−33.3326} and z ∈ {28.5778, 29.0000, 29.0000, 29.0003}: two vertices 0.4 µm apart
in x and two 1.2 µm apart in z. So the triangulated surface has duplicate-but-not-
merged vertices there, the volume mesher wedges a film between them, and
`potentialFoam`'s gradient across a 3.2 µm edge explodes.

This is the same class of failure as the two flat cells, but not the same
mechanism: 202471 and 195590 have *normal* edges (3.1 and 1.7 ratio) and are
simply flat slabs — a marching-cubes isosurface cannot produce a wall-normal
prism layer. The cluster slivers are duplicate vertices, which is a weld
tolerance problem.

## What this changes

- The `potentialFoam` "failure" is explained and is **not** a solver-settings or
  mesh-family problem: it is six cells at one point out of 307,169.
- The laminar A/B is worthless for a second reason beyond the one already
  recorded: both arms started from a field poisoned by these six cells.
- The next action is not the empty-box test. It is **weld the surface at the
  cluster** (or move the sliver apex ~0.5 mm along the cell's long axis, which
  keeps the cell alive instead of collapsing it to zero volume), re-run
  `potentialFoam`, and re-run `u-field-audit.py`. If the field then carries
  83.9 m/s, the whole chain is unblocked and every earlier divergence is
  re-interpreted. That is a single decisive experiment, and it is cheap.

## Provenance

Every number above is from a script in `aero3/` run against
`gripen_aero_volume.msh` (65,492,911 B) and the OpenFOAM case at
`/root/aero/gripen_case` in WSL `Ubuntu2404`. No number here comes from a
literature value or an estimate. The mesh itself is my own voxel/marching-cubes
construction at 0.004 m with `classifySurfaces` (curve 0.3 / surface 1.0).

Scripts: `u-field-audit.py`, `u-localise.py`, `msh-singularity.py` (in
`C:\kictmp\`), `msh-surface-pinch.py`, `msh-lattice.py`, `msh-sliver-cause.py`
(in `C:\kictmp\`). The first two are committed; the last four are measurement
scripts and should be committed with this report.
