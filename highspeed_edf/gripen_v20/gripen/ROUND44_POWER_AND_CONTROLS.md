# Round 44 — power, endurance and servo integration measured against real parts

Provenance labels: **[measured]** from this programme's own geometry/bench data, **[published]** from a
downloaded datasheet, **[derived]** arithmetic on the two, **[assumed]** an input nobody has measured.

---

## 1. Servo selection is resolved (was blocked on "owner must pick a servo")

Requirement **[measured]** from the hinge moments in `surfaces.json`: aileron 0.49133 N·m (5.0102
kg·cm) at 360 km/h / 15°, flap 0.09599 N·m (0.9788 kg·cm) at 90 km/h / 18.75°. With SF 1.5 that is
**7.5153 / 1.4682 kg·cm**.

Three published parts were downloaded and read row by row (`C:\kictmp\servo_specs.txt`):

| part | size mm | mass | bearings / gears | stall 4.8 V | 6.0 V | 7.4 V | lever needed @SF1.5 |
|---|---|---|---|---|---|---|---|
| Hitec HS-85MG | 10.0 × 29.0 × 29.4 | 21.9 g | 1 BB, 1 resin + 4 metal | 3.0 | 3.5 | — | 1 : 2.15 |
| Hitec D85MG | 29.0 × 13.0 × 30.0 | 24.0 g | 1 BB, 5 metal | 3.6 | 4.3 | — | 1 : 1.75 |
| **Hitec D145SW** | 30.0 × 10.0 × 37.0 | 24.0 g | **2 BB**, 1 metal-plastic + 4 steel | 4.9 | 5.9 | **7.0** | **1 : 1.07** |

**Chosen: 4 × Hitec D145SW run at 7.4 V.** Only candidate that closes the aileron near 1:1, best
torque per gram (0.2917 vs 0.1792 and 0.1598), and the two ball bearings matter for a 0.49 N·m
oscillating load. The flap closes direct on all three.

**Cheaper alternative worth knowing:** hinge moment scales with deflection, so cutting the commanded
aileron throw from 15° to 12° drops the requirement to 1 : 0.86 — i.e. **any of the three works with
no lever at all**. The 15° throw already produces 317.6 °/s of roll (90° of bank in 0.28 s), far more
than the airframe needs, so 12° is the better setup and the lever is only needed if 15° is kept.

Weight: 4 × 24 g = **96 g against the 45 g allocation** in `power_budget.json` (+51 g), 6 servos with
the canard pair = 144 g (+99 g). Booked; it moves the CG forward, which is the safe direction.

## 2. The old power budget used three wrong constants; all three are now measured

| constant | old budget | now | provenance |
|---|---|---|---|
| CD0 | 0.03 | **0.02060** | [measured] wetted-area build-up 0.01873 + 10 % |
| fan η | 0.55 | **0.582** | [calibrated] 43.15 N measured static at 2,700 W shaft |
| static thrust | 27.2 N | **42.6 N @3 kW, 67.9 N @5.4 kW** | [derived] momentum theory with the calibrated η |
| AUW | 3.013 kg | **2.855 kg** | [measured] airframe 2.000 + components with real servos |

Corrected result (`power_budget_corrected.json`, `budget_measured.py`): at 480 km/h the drag is
**79.10 N** (CL 0.0073, T/W **2.83**), not 115 N. Thrust available at that speed is 11.4 N at 2.7 kW
shaft and 22.1 N at 5.4 kW — **short by 57 N**.

**Ceilings [derived]:** the 92 mm fan at the measured 3 kW bench point sustains **239 km/h**; at 5.4 kW
shaft **302 km/h**. The 480 km/h requirement is a propulsion-class problem, not a drag one.

## 3. Endurance is now the binding constraint, not the pack

4 minutes of level flight at each speed, with the corrected CD0 and η:

| cruise | P electrical | energy for 4 min | pack at 200 Wh/kg |
|---|---|---|---|
| 288 km/h | 4.36 kW | 290.7 Wh | **1.45 kg** |
| 360 km/h | 8.50 kW | 566.8 Wh | 2.83 kg |
| 432 km/h | 14.68 kW | 978.7 Wh | 4.89 kg |

So the honest design point is **288 km/h for 4 minutes on a 1.45 kg pack**, not the 0.405 kg the old
budget assumed (that allocation gives 0.4 min at 360 km/h). Balance for that pack **[derived]**:
x_pack **1013 mm**, CG 890.7 mm, **static margin 12.0 % MAC** against the measured neutral point at
938.9 mm, AUW **3.98 kg**, W/S 111 N/m², stall **44.2 km/h** at CLmax 1.2 — all inside the airframe
(1536 mm) and with margin on every gate the programme has been checking.

## 4. The airframe physically cannot accept the servos yet — measured, not assumed

`C:\kictmp\gripen-roi\servo_bay_probe.py` → `servo_bay_probe.json`. Sectioning the v20 solid at the
three servo stations (aileron 62 % semi-span, flap 35 %, wing root 15 %) gives a **filled section with
zero interior holes at every station**:

| station | x (print) | section | interior holes | verdict |
|---|---|---|---|---|
| aileron servo est. | 325.7 mm | 391.0 × 29.6 mm | 0 | SOLID |
| flap servo est. | 173.0 mm | 253.9 × 37.5 mm | 0 | SOLID |
| inboard wing root | 59.8 mm | 108.8 × 29.3 mm | 0 | SOLID |

A D145SW needs a 32 × 12 × 39 mm cavity. There is no servo bay, no pushrod run and no horn mount in
the solid; fitting one is new CAD, and it can only be validated by printing.

What *does* exist is the horn hardware, as separate bodies in `gripen_surfaces_v20_cut.stl`
(8 bodies): four horns at **2.4 × 12.2 × 8.0 mm** with centroids at x 462.3 / 475.2 mm and z ±179.0 /
±344.0 mm, plus the two ailerons (74.8 × 6.3 × 159.4 mm) and two flaps (109.2 × 7.0 × 169.9 mm) with
negative signed volumes because their normals are inverted — cosmetic, but worth fixing before any
boolean work.

## 5. Why this cannot be finished without the owner — the goal's explicit question

Everything below is measured, not a matter of more effort:

1. **480 km/h is unreachable with a 92 mm EDF.** 302 km/h ceiling at the calibrated efficiency,
   needing 24.1 kW electrical for 480 against a largest-real-unit 6.0 kW. Needs a decision: accept
   ~290–300 km/h, or change propulsion class (turbine / twin EDF / pusher) — that changes the airframe.
2. **CD0 is a build-up, not a solved value**, because the WSL distro `Ubuntu2404` has no OpenFOAM and
   only gmsh + panel methods exist. The volume mesh exists (307,169 tets) precisely so a solver can be
   pointed at it, but nothing on this machine can run it.
3. **Every EDF number is static thrust.** Installed thrust at 133 m/s, duct losses, and the intake
   penalty behind a 40.6 × 95.9 mm oval are unmeasured; no datasheet gives installed thrust at speed.
4. **Servo bays, pushrod runs and horn mounts do not exist in the geometry** (§4) — new CAD, and
   printable-only validation.
5. **The aileron wall is 0.877 mm**, which limits its hinge bore to a 0.5 mm pin while the flap accepts
   0.8 mm. Sharing one pin size needs the aileron thickened — a design change with a mass cost.
6. **The pack grew 3.6×** (0.405 → 1.45 kg) once the power was computed from measured constants. That
   is a real aircraft-level decision, not an optimisation.
