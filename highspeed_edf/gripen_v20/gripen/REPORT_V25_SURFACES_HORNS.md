# v25 - control-surface bodies repaired and horn hard points attached

Provenance: **native run** (trimesh 4.10, manifold engine, this host, 2026-12-03). Every number is read
back from `v25_surfaces_report.json` and `v25_verification.json`.

## Two defects fixed

**1. All eight bodies were inside-out.** `gripen_surfaces_v20_cut.stl` stores every horn and every
moving surface with **negative signed volume**: four horns at -234.7 / -234.8 mm3 and four surfaces at
-18,140 to -55,537 mm3. A slicer or a boolean treats those as inverted, so nothing downstream could
be trusted. Two of the four surfaces also carried **inconsistent winding** (`wind=False`), which
`Mesh.invert()` alone does not repair - `manifold` rejects them with `Not all meshes are volumes!`.
Fixed with `trimesh.repair.fix_normals(multibody=True)` and gated on
`all(q.is_winding_consistent and q.volume > 0)`.

**2. The horns were free-floating markers, not hard points.** Measured centre-to-surface standoffs
were **0.265 mm** at the ailerons and **0.427 mm** at the flaps, and the centroids sit 15.64 / 21.42 mm
from the plate centroids. A union of two disjoint solids returns two bodies, so the markers were
never attached.

## What was done

Each horn is translated toward its plate by `standoff + 0.3 mm` so it genuinely embeds, then fused
with the **manifold** engine (the only working engine on this host: `scad` is not installed, and
`engine="scad"` raises).

**Verification is by volume accounting, because it has a direction.** A gap-free union of disjoint
solids would gain exactly the horn volume and stay two bodies; a fabricated "fused" soup would gain
nothing. Measured:

| surface | volume in | volume out | gain | horn | overlapped | bodies |
|---|---|---|---|---|---|---|
| flap +z | 55,536.5 mm3 | 55,688.4 mm3 | +151.8 | 234.7 | **82.9** | 1 |
| flap -z | 55,489.6 mm3 | 55,641.5 mm3 | +151.9 | 234.7 | **82.9** | 1 |
| aileron +z | 18,161.8 mm3 | 18,352.0 mm3 | +190.1 | 234.7 | **44.6** | 1 |
| aileron -z | 18,140.4 mm3 | 18,330.7 mm3 | +190.3 | 234.7 | **44.5** | 1 |

Eight bodies in, **four bodies out**, all watertight, all positive, **4 of 4 horns fused with measured
overlap**. File: `gripen_surfaces_v25_horns.stl`.

## Honest limits

- The horn is now attached to the **moving surface**, which is the right side of the hinge, but its
  position is still wherever the source CAD marked it (x 462.3 / 475.2). A real horn has to sit on
  the surface's own structure, and the plate is only 6.26-7.02 mm thick where it lands.
- Hinge pins are unchanged: **0.5 mm aileron, 0.8 mm flap**, so the two surfaces still cannot share a
  pin unless the aileron is thickened.
- The pushrod still has no internal run through the wing (v23 proved zero interior holes at the servo
  stations; the slot there is a surface channel).
- These are printed shells, not a bonded assembly drawing: no adhesive line, no bolt pattern, no
  insert is modelled on the horn.