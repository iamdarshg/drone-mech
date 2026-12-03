# v23 - servo bays cut with both skins guaranteed

Provenance: **native run** (trimesh + numpy on this host, 2026-12-03). Every number below is read
back from a saved artefact, not typed from a design intent.

## What changed from v20

Four servo bays and four pushrod slots are cut into the two wing bodies, one per control-surface
servo station. Nothing else moves: the outer mould line is bit-identical (extents delta 0.000 mm on
all three axes) and the seven-body structure is preserved.

| | v20 | v23 |
|---|---|---|
| triangles | 47,728 | 47,952 |
| bodies | 7 | 7 |
| watertight | yes | yes |
| boundary edges | 0 | 0 |
| extents (mm) | 1596.19 x 390.69 x 849.95 | 1596.19 x 390.69 x 849.95 |
| printed volume (m3) | 0.028579 | 0.028499 (-80 cm3) |
| 2.00 kg wall, PLA (mm) | 0.9647 | 0.9512 (-0.0135) |

Files: `gripen_solid_v23_servotrays.stl`, `gripen_print_v23_0850.stl`, `v23_boolean_report.json`,
`v23_impact.json`.

## The bays, station by station

The wing is thick forward and thin aft, and it tapers under the tray, so each pocket is anchored
against **both** skins rather than at the wall midpoint: ceiling = min(top surface over the
footprint) - 1.2 mm, floor = max(bottom surface over the footprint) + 1.0 mm.

| station | servo x | z | local wall | pocket depth | retained skin | tray protrusion |
|---|---|---|---|---|---|---|
| aileron_R | 360.0 | +344.0 | 11.11-12.80 mm | 8.83 mm | 1.2 / 1.0 mm | **3.07 mm** |
| aileron_L | 360.0 | -344.0 | 11.11-12.80 mm | 8.83 mm | 1.2 / 1.0 mm | **3.07 mm** |
| flap_R | 400.0 | +179.0 | 12.02-15.45 mm | 9.82 mm | 1.2 / 1.0 mm | **2.08 mm** |
| flap_L | 400.0 | -179.0 | 12.02-15.45 mm | 9.82 mm | 1.2 / 1.0 mm | **2.08 mm** |

Verification, per station: a vertical ray through the bay returns **4** y-hits where v20 returned
**2** (top skin, pocket ceiling, pocket floor, bottom skin) - the pocket exists and neither skin was
pierced. All four cuts are watertight single bodies.

## The honest finding: the tray cannot be hidden

The D145SW is 11.9 mm tall; the local wing is 11.11-12.80 mm at the aileron station. A tray that
keeps any outer skin therefore **must** protrude. Cutting to a 1.2 mm retained skin leaves:

- **3.07 mm** above the aileron surface (both wings)
- **2.08 mm** above the flap surface (both wings)

That is a fairing item, not a hidden installation. Its cost is priced rather than waved away
(`v23_impact.json`), against the measured CD0 = 0.02060 and S_ref = 0.352478 m2:

| treatment | frontal area | dCD0 | share of CD0 | top speed at 5.4 kW shaft |
|---|---|---|---|---|
| blunt exposure | 153 / 104 mm2 per tray | +0.00146 | +7.07 % | 352.1 km/h |
| 4:1 faired ramp | same | +0.00022 | +1.06 % | 360.0 km/h |
| baseline (no trays) | - | - | - | 361.4 km/h |

So an unfaired tray costs about **9.3 km/h** and a faired one about **1.4 km/h**. Fair the trays.

## Three bugs this work exposed, each caught by a gate rather than by inspection

1. **A floating shell from a boss that could not fuse.** The first boolean unioned a horn boss at the
   horn x, where the wing is 0.50 mm thick: it produced a 153.5 mm3 disconnected shell and 9 bodies
   instead of 7. The horn belongs on the moving surface, not the wing; removed.
2. **A pocket anchored to the wall midpoint pierces the skin.** v22 offset the pocket by half the
   retained skin from the midpoint, which put its floor 3.75 mm too deep at the aileron and punched
   the bottom skin - the vertical-ray gate returned 0 hits where v20 returned 2.
3. **A box helper with the wrong axis order.** `box(l, w, h)` mapped extents as (x, y, z) while
   callers passed (length, width, height), so a 49.8 mm tray width was laid along the wing thickness
   and both skins opened again. The signature is now `box(l, y, w)` with the wing thickness second,
   and the reason is in the docstring.

None of the three would have been visible in a render; all three were caught by the ray-count gate.

## What this does NOT do

- The pushrod still has no internal run: the wing has **zero interior holes** at these stations, so
  the 3 mm slot cut here is a surface channel, not an enclosed tunnel.
- The horn hard points are not modelled into the moving surfaces (the eight control-surface bodies
  in `gripen_surfaces_v20_cut.stl` still carry negative signed volume, i.e. inverted normals).
- Hinge pin sizes remain 0.5 mm at the aileron and 0.8 mm at the flap, which is why the two surfaces
  cannot share a pin unless the aileron is thickened.
- The tray is designed; it is not yet booleaned into the wing as a separate printed part tray plus lid
  assembly. The cavity is sized for it (tray 40.8 x 49.8 x 11.9 mm + 0.6 mm glue gap).

Those four items are the remaining reason this airframe is not fab-ready without a decision from the
owner, and they are listed here rather than implied to be finished.