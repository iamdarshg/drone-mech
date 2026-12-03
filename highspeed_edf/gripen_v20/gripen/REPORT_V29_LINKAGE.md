# v29 - the servo-to-hinge linkage, solved against measured geometry

Provenance: **native run** (`linkage.py`, this host, 2026-12-03), inputs all measured earlier in this
programme. Output `controls/linkage_solution.json`.

## It closes, and here is the arithmetic

Requirement at the aileron, with a 1.5 safety factor on the measured 5.0102 kg·cm hinge moment:
**7.5153 kg·cm**. A D145SW gives 7.0 kg·cm at 7.4 V, so the minimum arm ratio is
`r_horn / r_servo = 1.0736`.

25 arm pairs were swept over real servo-spline sizes (4-8 mm) and ratios 1.0-2.0, requiring torque
margin >= 1.0, at least 15 deg of surface travel and a rod that stays inside the local wall. **20 pass.**
The efficient pick is a **4 mm servo arm with an 8 mm horn** (ratio 2.00): 14.00 kg·cm at the hinge,
**1.86x** the requirement, and **30 deg** of surface travel from the servo's +/-60 deg - enough for the
15 deg design throw *and* the 25 deg case, with slack.

| servo arm | horn | ratio | torque at hinge | margin | surface travel |
|---|---|---|---|---|---|
| 4.0 mm | 8.00 mm | 2.00 | 14.00 kg·cm | 1.86x | 30.0 deg |
| 5.0 mm | 10.00 mm | 2.00 | 14.00 kg·cm | 1.86x | 30.0 deg |
| 6.0 mm | 12.00 mm | 2.00 | 14.00 kg·cm | 1.86x | 30.0 deg |
| 7.0 mm | 14.00 mm | 2.00 | 14.00 kg·cm | 1.86x | 30.0 deg |

## The constraint that actually binds is not torque

The two arm planes sit **7.95 mm** apart across the wing thickness (bay mid-wall y = -54.05 mm, horn
centroid y = -62.00 mm), and the wing is **11.11 mm** thick at that station. A straight 1 mm pushrod
plus 1 mm clearance each side needs **9.95 mm** - it fits, with **1.16 mm** to spare. The limit is
8.11 mm of arm-plane separation, so the current 7.95 mm is inside by only **0.16 mm**: the linkage
works, but there is no margin for a fairing or a thicker rod. Moving the horn 0.16 mm toward the
mid-wall would restore 1 mm of margin, and that is a CAD edit to the moving surface, not a linkage
choice.

## Slop, stated as surface degrees

A printed linkage has clearance at two pins. For an 8 mm horn, two pins at 0.05 / 0.10 / 0.15 mm each
give **1.43 / 2.87 / 4.30 deg** of surface slop. At 4.30 deg a flutter margin would be eaten quickly, so
**drill and ream to 0.05 mm, or use brass tube bushings** - and note this is on top of the servo's own
0.5 deg backlash, i.e. 1.93 deg total at the best case.

## What is still not closed

- **No physical part is drawn**: the servo arm, horn arm, pushrod with its two ends, and the clevis are
  dimensions, not geometry. The next honest step is a STEP/STL of the arm pair, not a claim.
  **Closed in v30** (`REPORT_V30_LINKAGE_PARTS.md`, `controls/linkage_parts/`): five STEP/STL parts, all single watertight
  bodies, eleven checks passing. The 4 mm / 8 mm pair named below **cannot be built** - its pin hole lands
  inside the 5.10 mm spline bore - so v30 uses the 6 mm / 12 mm pair, which has the identical ratio,
  torque and travel.
- **The 0.16 mm arm-plane margin** means the horn station must move slightly inboard in the thickness
  direction; that changes the moving surface, which changes nothing else in the model but must be done
  deliberately.
- **Flap linkage** reuses the same 4/8 mm pair and is over-strength (1.4682 kg·cm required against
  14.00 available), so it could use a shorter arm - but a common part is worth more than the grams.
- **No flutter analysis** has been done on the free-play figure above; the earlier flutter note (3.47x
  margin) did not include linkage slop.