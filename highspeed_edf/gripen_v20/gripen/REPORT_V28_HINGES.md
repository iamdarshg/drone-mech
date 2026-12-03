# v28 - hinge knuckles with a spanwise pin axis, and the three errors it took to get there

Provenance: **native run** (trimesh 4.10, manifold engine, this host, 2026-12-03). Every figure is read
back from `v28_hinge_report.json`.

## What now exists

Four hinges, one per moving surface, each with **5 knuckles** alternating between the wing and the
surface, a **0.8 mm shared pin bore** (0.10 mm radial clearance per side) and a **0.30 mm measured axial
gap** between neighbours. Outputs `gripen_solid_v28_hinged.stl` (13 bodies, watertight, 28,500,651 mm3)
and `gripen_surfaces_v28_hinged.stl` (10 bodies, watertight, 149,722 mm3).

| hinge | pin axis x | knuckles | length | pitch | min axial gap | bodies when unioned | bore radii | fused w/s |
|---|---|---|---|---|---|---|---|---|
| aileron +z | 452.3 mm | 5 (3 wing / 2 surface) | 22.1 mm | 22.37 mm | 0.30 mm | **5/5** | 0.5 / 0.5 / 1.8 / 1.8 | yes / yes |
| aileron -z | 452.3 mm | 5 (3 / 2) | 22.1 mm | 22.37 mm | 0.30 mm | **5/5** | same | yes / yes |
| flap +z | 429.3 mm | 5 (3 / 2) | 23.5 mm | 23.85 mm | 0.30 mm | **5/5** | same | yes / yes |
| flap -z | 429.3 mm | 5 (3 / 2) | 23.5 mm | 23.85 mm | 0.30 mm | **5/5** | same | yes / yes |

Bore radii (0.5, 0.5, 1.8, 1.8) are the four wall crossings of a ray cast across the bore: the two inner
values are the bore wall at the pin radius + clearance, the two outer the boss outside diameter. Nothing
returns a hit inside the bore, so the pin passes.

## Three errors, each caught by a gate rather than by eye

**1. The knuckle axis was drilled through the wing thickness.** `trimesh.creation.cylinder()` puts its
axis on +z, and the code then rotated it +90 deg about x, sending the axis to -y. Measured in a
standalone probe: a knuckle nominally 22.08 mm long spanned only **z -1.7 .. 1.7 mm** - its own
diameter - and the axial gap between neighbours came out **18.98 mm** instead of the intended pitch
margin. In this model **z is already the span direction**, so no rotation belongs there at all.

**2. The hinge line was evaluated at negative z.** `x = m*z + b` was fitted on +z data; evaluating it at
z = -3.44 m returns x = 405 mm, but **both wing plates are mirrored and share the same x range**, so the
axis landed 41.9 mm forward of the aileron's leading edge and 17.3 mm forward of the flap's. A hinge
line is straight in 3D only if you read it from the geometry: the design axis is now each plate's own
**measured leading edge + boss radius**, and the fitted-line value is carried alongside so the
discrepancy is visible (aileron +3.7 mm on the +z side and -43.7 mm on the -z side, which is the
mirroring, not a fitting error).

**3. A binding test that could not fail.** With the axis through the thickness every knuckle sat in the
same slab, so "clusters 1/5" was meaningless. The gate is now directional - union all five knuckles of
one hinge and require **exactly five bodies back** with a measured axial gap >= SIDE_CLR - and it is
paired with a volume-accounting check that both the wing and the moving surface actually gained
material (620.2 / 413.5 mm3 at the aileron, 661.6 / 441.1 mm3 at the flap).

## What this still does not do

- **The pin is a bore, not a part.** No pin, clevis or retaining collar is modelled; the bore is sized
  for common 0.8 mm stock.
- **Aileron and flap now share a pin diameter**, which v25 could not do (0.5 vs 0.8 mm) - but only
  because the knuckle boss, not the plate wall, now carries the load. The aileron plate is still
  0.877 mm thick, so the boss must be bonded, not printed integrally, or the surface thickened.
- **The hinge line is the plate's leading edge**, which is a defensible engineering choice (maximum
  moment arm, no cove) but it is not the aerodynamic hinge the surfaces were lofted around; a real
  design places the pin at 15-25 % of the surface chord and adds a cove.
- **No structural check** on the knuckle root: a 3.6 mm OD boss on a 0.877 mm plate, loaded at the
  5.0102 kg·cm hinge moment, has not been stress-checked.
- The pushrod still has no enclosed run through the wing.