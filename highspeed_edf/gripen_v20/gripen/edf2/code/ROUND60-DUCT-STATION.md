# Round 60 — the duct station the round-59 basis did not cost, and the R-12/R-13 question

Two findings from measuring the compliant body directly. Both change what "C1 PASS" means.

## 1. 85.97 mm is a zero-wall bound; the walled fitting pair is ~81 mm

Round 59 chose **2 × 85.97 mm** as the direction that closes the +20 % thrust
requirement, and recorded the cost as "a new duct station cut; existing exhaust
caps at 77.3 mm". 85.97 mm is exactly half the 1.350 m compliant fuselage WIDTH
(171.95 / 2). That is a zero-wall bound: two 85.97 mm rotors leave no wall, no web
and no clearance — and the fuselage cross-section is **not a rectangle**. Its
upper shoulders taper.

`round60_duct_station.py` parses `airframe/gripen_print_v24_r01compliant.stl`
(47,952 tris, 7 shells), takes the largest shell (the fuselage, 1.349988 m long,
171.95 × 139.31 mm), slices it every 10 mm, and fits two side-by-side circles
inside each section's convex hull. A continuous corridor must be at least the
3-stage stack long (measured stage extents 40.82 + 36.14 + 31.74 mm + two 9 mm
gaps, scaled by D/87.6).

| wall / web | max constant D | corridor x | stack |
|---|---|---|---|
| zero wall (round-59 basis) | **84.0 mm** | −0.13 … +0.01 | 121.5 mm |
| 1.0 / 1.0 mm | 82.5 mm | −0.12 … +0.02 | 119.3 mm |
| 1.5 / 1.5 mm | 82.0 mm | −0.12 … +0.00 | 118.6 mm |
| **2.0 / 2.0 mm** | **81.0 mm** | −0.12 … +0.02 | 117.2 mm |
| 3.0 / 2.0 mm | 80.0 mm | −0.13 … +0.02 | 115.7 mm |

Even with **zero wall** the 2-D corridor tops out at 84.0 mm, not 85.97 mm; the
remaining gap is the rounded top/bottom shoulders. With a 2 mm wall and 2 mm
web (normal for a printed duct), the largest constant 3-stage pair is **81.0 mm**,
in the wide forebody (best centreline ~2 mm below the body axis).

**Thrust at the owner's 2.7 kW/motor.** The walled fit still closes C1: at
D = 81.0 mm, eta 0.90 gives **79.81 N** vs **67.57 N** required (1.20 × 56.31 N
adjudicated drag) — 41.7 % over drag, 18.1 % over the +20 % threshold; eta 0.85
gives 75.86 N (+12.3 %). It does **not** clear the 67.67 N closed-solid stress
case (81.20 N required) — as round 59 already said. So the new duct station is
**required** and must be sized to **~81 mm**, not 85.97 mm; that is a 5.8 % area
reduction on the pair and still clears the design criterion.

Limits: 2-D cross-section screen only — inlet lip, exhaust nozzle and equipment
volume are not cleared; wall/web are design choices; the thrust is the
actuator-disk model at eta 0.85–0.92.

**Interference flag.** The 81 mm corridor (x −0.12…+0.02, y −0.0995…−0.0185) sits
across the wing and canard root bands. `data/geometry_measured.json` gives the
wing root as x 0.030…0.536, y −0.071…−0.043, and the canard root as
x −0.267…−0.053, y −0.040…−0.028 (both at z ≈ 0.104, i.e. the side of the body).
The wing root starts just aft of the corridor end, but the **canard root
overlaps the forward 65 mm of the corridor in y and x**. A real duct station
therefore has to pass through / be faired around the canard carry-through, or
the corridor has to move aft, which shortens the available length. This screen
does not model that 3-D interference and the new duct station is not a clean cut
in the sealed solid.

## 2. At 2.7 kW/motor the stage is over the locked R-12/R-13 current caps

Locked `master_requirements.md`:

- **R-12** nominal current per stage **≤ 50 A**
- **R-13** burst current per stage **≤ 60 A**
- R-11 12S on every stage; R-14 six stages.

At 2.7 kW electrical per motor on 12S:

| quantity | value |
|---|---|
| per-stage DC current at 44.4 V | **60.81 A** |
| per-stage DC current at pack sag (V_term 43.76 V, I_pack 370.2 A) | **61.70 A** |
| ESC phase current (I_dc / 0.92, round-59 convention) | 66.10 A nominal / 67.06 A at sag |
| R-12 (50 A) | **OVER by 10.81 A (21.6 %)** |
| R-13 (60 A) | **OVER by 1.70 A (2.8 %)** |

`electrical_solver.json` independently reports the same: at the 2664 W burst cap
`i_motor_A = 60.73` with `within_60A = false`, and `deliverable_cap_W_motor =
2636.8 W`.

Round 59 framed this as "ESC 60 A/phase exceeded → buy a 70 A continuous/phase
ESC". **Upgrading the ESC does not make the aircraft compliant.** R-12/R-13 are
requirements on the aircraft's current, written as ceilings precisely so nothing
is designed that needs more. Two honest resolutions, for the owner:

1. **Keep 2.7 kW as an accepted exception** — revise R-12/R-13 via
   `tools/requirements-lock/accept.ps1` (e.g. 65 A nominal / 70 A burst).
2. **Size the sustained point inside R-13.** On the loaded 12S model, 60 A/stage
   is **2636.7 W/motor** (2664 W at the 44.4 V convention); 50 A/stage is
   2251.0 W (2220 W at 44.4 V). At the R-13-compliant point the 81 mm pair still
   makes **78.15 N at eta 0.90** (need 67.57 N), and at the R-12-compliant point
   **67.85 N** — both clear C1. So the 2.7 kW point is a dash/over-requirement,
   not a necessity for C1.

The 2.7 kW point remains the owner's stated design point; this report does not
change it. It records that at that point the stage is over the locked current
ceilings, and that the ESC selection cannot fix a requirements conflict.

## What changes in the scoreboard

- **C1** stays PASS on the adjudicated drag basis, but the buildable diameter is
  **~81 mm with a 2 mm wall** (not 85.97 mm) and the new duct station must be
  drawn to that. Thrust still clears +20 % at eta 0.90 and 0.85.
- **C1/R-12/R-13** gains a **requirements conflict** flag: 2.7 kW is over the
  locked 50/60 A per-stage caps. Not an ESC-rating problem.
- R-09/R-10 still "not yet built"; this is a feasibility screen, not the duct CAD.

## Provenance

- `round60_duct_station.py` → `round60_duct_station.json`
- `test_round60_duct_station.py` — 28 checks, **0 failed**
- Inputs: `airframe/gripen_print_v24_r01compliant.stl` (sha256 in JSON),
  `master_requirements.md`, `round59_drag_basis.json`, `round59_direction_trade.json`,
  `electrical_solver.json`
- Reproduce: `python round60_duct_station.py && python test_round60_duct_station.py`
