# Gripen EDF airframe — design state (2026-12-03)

This is the working engineering record for the 85 cm-span Gripen model with a 92 mm electric
ducted fan. It is **not finished and not fabricable**. Every number below is labelled with how it
was obtained, because several earlier versions of this work quoted figures that turned out to be
wrong and were retracted.

Provenance legend: **[measured]** from this project's own geometry or a real bench point,
**[published]** from a datasheet or vendor page, **[derived]** arithmetic on the two,
**[assumed]** an input nobody has measured yet.

---

## Where the design stands

| item | state | the number |
|---|---|---|
| external geometry | watertight solid, 7 bodies | `gripen_solid_v20_cut.stl` 47,728 tris, 0 boundary/non-manifold, 19.666851 m³, 14092.3 × 3449.3 × 7504.0 mm |
| printed-scale export | done | `gripen_print_v20_0850.stl` 1596.19 × 390.69 × 849.95 mm at scale 0.1132666 |
| aero volume mesh | **done** | 307,169 tets / 106,757 points, 6.4 × 5.2 × 5.7 m far field — see `REPORT_AERO_MESH.md` |
| rotor geometry | **done, gated** | 9 blades × 17.1 mm chord, Ø92.0 mm measured (was stated as 92.2), hub/tip 0.40, 5.1 mm bore for a 5 mm shaft, 42,110 rpm design point; `edf3/rotor_check.py` 14/14 — see `edf3/` |
| control surfaces | done, horns included | ailerons +20.07 %, flaps +20.04 % area, 4 horns 2.4 × 12.2 × 8.0 mm |
| servos | **chosen and placed** | 4 × Hitec D145SW at 7.4 V, stations measured from wing thickness — see `controls/SERVO_SELECTION.md` and `controls/SERVO_INTEGRATION.md` |
| servo bays / pushrods | **absent from the CAD**, but a printable tray exists | solid sections, 0 interior voids; tray + lid built and watertight, 9.69 g each |
| power/endurance | measured constants, revised design point | 288 km/h for 4 min on a 1.45 kg pack, AUW 3.98 kg, SM 12 % MAC |
| 480 km/h | **unreachable with this fan** | 302 km/h ceiling at the calibrated η, 24.1 kW needed vs 6.0 kW largest real unit |

## The four things that were wrong and are now measured

1. **Thrust at speed.** An earlier summary quoted 75.92 N at 94 mm and a +26.37 N margin for
   480 km/h. That figure was `0.5·ρ·A·V²` — the thrust of a jet at *twice* flight speed. Momentum
   theory gives zero at Ve = V0. Corrected: 480 km/h needs **79.10 N**, and the fan makes 22.1 N
   there at 5.4 kW shaft.
2. **Drag coefficient.** The controls model used CD0 = 0.03; the wetted-area build-up gives
   **0.02060** (0.01873 raw + 10 %). A first pass inflated it to 0.03615 because it treated the
   vertical fin as a horizontal surface, so the fin's form factor came out at 11.1 and it produced
   46 % of all drag.
3. **Fan efficiency.** Assumed 0.55, then **calibrated to 0.582** against a real bench point:
   45,180 rpm / 43.15 N static at 3,000 W electrical. The same model reproduces a second data point
   (39.23 N at 2.6 kW) to **+0.4 %**.
4. **Centre of gravity.** The 25 %-MAC target (986 mm) sits *behind* the neutral point, i.e. the
   aircraft would have been statically unstable. The neutral point was computed two independent
   ways — a validated vortex-lattice model at **938.9 mm** and the controls panel code at 958.9 mm,
   a 20 mm spread over a 1596 mm fuselage. The design point is now 12 % static margin at 890.7 mm.

## Why it cannot be called ready without intervention

- The 480 km/h requirement is a **propulsion-class** problem. Nothing in the 90 mm EDF market
  reaches it; the largest real unit tested in this study makes 302 km/h at this drag level.
- **CD0 is a build-up, not a solved value.** The volume mesh exists and has been run through
  no solver yet, so it is a mesh, not a result. An earlier version of this line said the
  machine has no CFD solver and that WSL lacks OpenFOAM; that was **wrong** and is withdrawn —
  OpenFOAM v2406 is installed in the `Ubuntu2404` WSL distro (`simpleFoam`, `snappyHexMesh`,
  `checkMesh`, `foamToVTK`). Running it is open work, not missing capability.
- **Every EDF figure is static thrust.** Installed thrust behind a 40.6 × 95.9 mm oval intake at
  133 m/s is unmeasured by anyone; no vendor publishes it.
- **The servos have nowhere to go.** The solid is closed with no bay, no pushrod run and no horn
  mount; that is new CAD and only a print can validate it.
- **The pack is 3.6× larger** than the earlier budget assumed (1.45 kg vs 0.405 kg) once the power
  was computed from measured constants. That is an aircraft-level decision.

## File map

```
REPORT_AERO_MESH.md              the volume mesh, its recipe, and eleven dead ends
REPORT_480KMH_EDF_LIMIT.md       drag build-up, calibrated fan, ceilings, rotor print orientation
ROUND44_POWER_AND_CONTROLS.md    servo choice, corrected power budget, endurance, absent servo bays
servo_bay_probe.json             the sectioning evidence that there are no cavities
controls/SERVO_SELECTION.md      requirement vs three datasheets, lever ratios, mass and CG effect
controls/SERVO_INTEGRATION.md    the tray, the measured stations, pushrod buckling, revised balance
controls/servo_tray/             the built tray + lid STLs and their verified numbers
controls/servo_placement.json    per-station thickness, tray margin, pushrod SF, balance
controls/wing_thickness_scan.json  ray-cast thickness vs chord station (the placement evidence)
controls/power_budget_corrected.json   every number with its provenance
controls/budget_measured.py      the script that produces it (edit constants, rerun)
controls/surfaces.json           measured hinge lines, plate walls, horn geometry
edf3/REPORT_ROTOR_GEOMETRY.md    blade/stator/hub construction, four corrected figures, and stress
edf3/rotor_design.json           the design point (including shaft 5.0 / bore 5.1 mm)
edf3/rotor_geom.py               the generator (writes beside itself; reproduces the part bit-for-bit)
edf3/rotor_check.py              the 14-invariant gate; grades rotor_assembly.stl, exits non-zero on failure
edf3/rotor_stress_final.py       root section + unsymmetric bending, with the equilibrium check
edf3/rotor_blade.stl, rotor_blade_trimmed.stl, hub.stl, stator_ring.stl   the parts
edf3/rotor_assembly.stl          the printable rotor, 9 blades + hub, Ø92.0, 32.3546 cm³
edf3/motor_research.md           the vendor/motor evidence behind every EDF figure
```
## Servo integration (added after the first push)

A printable tray and lid for the D145SW are built and verified watertight
(`controls/servo_tray/`, 456 and 12 tris, 6.54 + 3.15 g PLA, 1.5 mm walls, 8 mm glue flanges, two
M2 holes). Servo stations are now measured rather than assumed: the wing is thick forward
(x 220–300 mm, up to 13.23 mm) and thin aft (x 440 mm → 7.28 mm) while every horn sits at
x 462–475 mm, so a servo cannot sit beside its horn. Chosen stations x 360 mm (aileron, 115.8 mm
pushrod) and x 420 mm (flap, 44.0 mm); local walls 12.08 and 12.05 mm clear the 11.9 mm tray by only
0.15–0.18 mm. The pushrod must be **2.0 mm steel** — a 1.5 mm wire gives SF 1.20 at 18 N over the
aileron run. Balance closes at AUW 4.022 kg with the 1.45 kg pack at x 1046 mm (12 % MAC).
Details and the still-missing CAD integration are in `controls/SERVO_INTEGRATION.md`.