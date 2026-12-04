# v30 - the linkage as printable geometry, not dimensions

Provenance: **native run** (`controls/build_linkage_parts.py`, CadQuery + trimesh, this host,
2026-12-03). Delivers the step v29's own "what is still not closed" asked for: *"No physical part is
drawn ... The next honest step is a STEP/STL of the arm pair, not a claim."*

## The chosen pair changed, and why

v29's efficient pick was **4 mm servo arm / 8 mm horn**. It cannot be manufactured. A blade that
reaches r = 4 mm runs straight across the spline bore, and any hub able to carry the D145SW's
**5.10 mm** spline needs r ≈ 4.2 mm, so the 0.9 mm pin hole lands *inside the bore*. Torque was right;
the part was not buildable.

The **6 mm servo arm / 12 mm horn** pair is in v29's own passing table with the identical ratio,
torque and travel, and carries 2 mm more radial room:

| quantity | value |
|---|---|
| arm ratio | 2.00 |
| torque at the hinge | 14.00 kg.cm |
| margin over the 7.5153 kg.cm requirement | **1.86x** |
| surface travel from +-60 deg servo | 30.0 deg |
| pin hole | 0.90 mm both ends |
| printed mass per surface | **1.376 g** |

## The clamp is a split ear, because the hub wall cannot be tapped

A Ø4.2 hub around a Ø5.10 bore leaves a **1.65 mm** wall. Nothing a servo will survive can be threaded
into that. The hub is therefore a split eye: a 3.0 x 2.8 mm ear beyond the ring, a 1.0 mm radial slit
from the bore through the ear, and a **2.2 mm** cross bolt at (y 4.80, z 2.50) that pulls the ear closed
on the spline. Bolt inner edge 3.70 mm against a bore radius of 2.55 mm, so the bolt cannot intrude.

## Parts delivered

| part | STEP | STL | bbox (mm) | volume (mm3) | bodies |
|---|---|---|---|---|---|
| `servo_arm_r6` | 91,969 B | 76,384 B | 12.203 x 10.400 x 5.010 | 259.624 | 1, watertight |
| `horn_arm_r12` | 54,622 B | 27,084 B | 19.001 x 10.000 x 4.601 | 382.836 | 1, watertight |
| `pushrod_clevis` | 42,114 B | 2,284 B | 13.000 x 6.000 x 4.000 | 160.800 | 1, watertight |
| `pushrod_2mm` | 5,801 B | 12,484 B | 2.001 x 2.002 x **98.075** | 308.105 | 1, watertight |
| `hinge_pin_08` | 10,261 B | 25,084 B | 1.601 x 1.601 x 14.001 | 8.244 | 1, watertight |

The rod is **98.073 mm** of body, which with 2 x 9.0 mm of clevis equals the solver's **116.073 mm**
pin-to-pin run exactly.

## The eleven checks, and the four errors they caught

Every check passes on the delivered files (`linkage_parts_r6_r12.json`, `all_ok: true`):

```
PASS servo_arm_r6: spline bore open end to end      | 0 face hits along the bore axis
PASS servo_arm_r6: bore diameter                    | 2.5469 mm (expect 2.550)
PASS servo_arm_r6: clamp bore crosses both ears     | 4 face hits along X beside the bolt bore
PASS servo_arm_r6: clamp bore clears the spline     | 3.70 mm > 2.55 mm
PASS servo_arm_r6: slit parts the ring              | 0 face hits outward along +Y
PASS servo_arm_r6: pin hole clear of the hub        | 4.2 < 5.55 mm
PASS servo_arm_r6: 0.9 mm pin hole                  | 0.4494 mm to nearest surface
PASS servo_arm_r6: solid inboard of the pin         | contains() at x=4.4
PASS horn_arm_r12: 0.9 mm pin hole                  | 0.4494 mm
PASS horn_arm_r12: solid inboard of the pin         | contains() at x=10.4
PASS pushrod: length matches the solver run         | 98.073 mm vs 98.073
```

Four of my own probes were wrong before these passed, and each failure named the error rather than the
part: a ray *along* a through-bore legitimately returns 2 face hits (0 is a **filled** hole); a "material
beside the pin" probe at r+1.5 mm sat outside an 8.8 mm-reach arm; taking the smallest section polygon
measured the clamp slot, not the bore; and sampling a part's bounding-box mid-z hit a fillet or air
instead of the feature. The checks now use `contains([p])` for "is this metal", a ray down the hole axis
for "is this pierced", and explicit feature coordinates rather than inferred ones.

Two real defects were found and fixed by those checks: the horn blade floated 1.6 mm proud of its
bonding flange (it must interpenetrate, or two touching solids print as two bodies), and the servo arm
blade was centred on z = 0 while the hub spans 0..5.

## Reproducibility, measured rather than claimed

Three consecutive runs of the committed script give one STL hash, one volume and one face count, so the
build is deterministic. Re-running it against the committed artefacts gives **all five STL files
byte-identical** and a byte-identical `linkage_parts_r6_r12.json`; the five STEP files differ by exactly
**one line each** - the `FILE_NAME(... '2026-12-03T17:47:20' ...)` timestamp that OpenCASCADE writes -
with every other line matching (e.g. 2,230 of 2,231 lines identical for `servo_arm_r6.step`).

That check found a real defect this round: the copy of the script committed alongside the parts was the
**pre-fix** version, whose horn blade merely touched its flange (z-span 5.6 mm, 536 faces) instead of
interpenetrating it (4.6 mm, 540 faces). The artefacts were correct and the script could not reproduce
them. The script in this branch is the one that does.
## What is still not closed

- **The 0.16 mm arm-plane margin from v29 is untouched.** The two arm planes are 7.95 mm apart against
  an 8.11 mm limit; moving the horn 0.16 mm toward the mid-wall restores 1 mm and is a CAD edit to the
  moving surface, not a linkage choice.
- **No pin, collar or bolt hardware is specified** beyond the 0.9 mm hole and the 2.2 mm bolt bore.
- **Printed-pin slop** stands at 1.43 / 2.87 / 4.30 deg of surface free play for 0.05 / 0.10 / 0.15 mm
  per pin, so drill and ream to 0.05 mm or bush the holes.
- **The horn bonds to a 0.877 mm aileron skin.** There is no boss on that skin and no peel calculation;
  it is a single printed face in tension.
- **Hinge geometry is unchanged from v29**: chordwise hinge position and cove were never resolved.
- **No root stress check and no flutter analysis including free play.**

All of these are stated because the alternative is a number that looks finished.
