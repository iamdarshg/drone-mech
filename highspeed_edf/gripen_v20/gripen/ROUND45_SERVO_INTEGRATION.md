# Round 45 - servo integration into the airframe, and what still blocks fabrication

Date: 2026-12-03. Provenance for every number: native run on this host (trimesh 4.10, manifold engine,
pymupdf for datasheets). Saved artefacts are named so they can be re-read rather than trusted.

## Closed this round

**Servo choice, from real datasheets.** `controls/SERVO_SELECTION.md`. Requirement 5.0102 kg·cm
aileron (7.5153 with SF 1.5), 0.9788 flap. Chosen **4 x Hitec D145SW at 7.4 V**: 24.0 g, 2 ball
bearings, 4 steel + 1 metal-plastic gears, 7.0 kg·cm (lever 1:1.07), best torque per gram
(0.2917 vs 0.1792 D85MG, 0.1598 HS-85MG). Cheaper path recorded: at a 12° commanded aileron throw the
requirement drops to 1:0.86, so any of the three works with no lever - and 15° already gave 317.6 °/s.

**Servo bays cut into the wing (`gripen_solid_v23_servotrays.stl`).** Four bays plus four pushrod
slots at the aileron (x 360, z ±344) and flap (x 400, z ±179) stations. Mould line unchanged (extents
delta 0.000 mm), 7 bodies, watertight, 0 boundary edges. Each pocket is anchored against **both**
skins (ceiling = min top over the footprint − 1.2 mm; floor = max bottom + 1.0 mm), because the wing
tapers under the tray; verified by a vertical ray returning 4 y-hits where v20 returned 2.

**Control-surface bodies repaired and horns attached (`gripen_surfaces_v25_horns.stl`).** All eight
bodies were inside-out (negative signed volume; two also inconsistent), now positive and
winding-consistent. The four horns were floating 0.265 / 0.427 mm off their plates; each is embedded
and fused with `manifold`, verified by volume accounting: gains +151.8 / +151.9 / +190.1 / +190.3 mm³
against a 234.7 mm³ horn, i.e. 82.9 / 82.9 / 44.6 / 44.5 mm³ of real overlap. 8 bodies in, 4 out.

**Power and endurance corrected.** `controls/power_budget_corrected.json`: 92 mm fan ceilings
**239 km/h at 2.7 kW shaft, 302 km/h at 5.4 kW**; 480 km/h needs 24.1 kW electrical against a largest
real unit of 6.0 kW. Endurance, not pack mass, binds: 4 min at 288 km/h needs a **290.7 Wh** pack
(1.45 kg at 200 Wh/kg); at 360 km/h 566.8 Wh; at 432 km/h 978.7 Wh.

**Three previously published figures retracted**, each with the reason:
- "75.92 N thrust at 480 km/h, +26.37 N margin" was `0.5·ρ·A·V₀²`, the thrust of a jet at *twice*
  flight speed. Momentum theory gives zero at Ve = V0. Correct drag at 480 km/h is **79.10 N** and the
  fan makes **22.1 N** there at 5.4 kW shaft.
- CD0 0.03 (controls) vs 0.0129 (aero report) - neither was derived. Wetted-area build-up gives
  **0.02060**; a first attempt produced 0.03615 only because it treated the vertical fin as horizontal
  (form factor 11.1, 46 % of all drag).
- Fan efficiency 0.55 assumed → **0.582 calibrated** against the one published bench point
  (45,180 rpm / 43.15 N static at 3,000 W electrical), and it reproduces a second point to +0.4 %.

## The finding that needs the owner

**480+ km/h is not reachable with an EDF in this airframe.** Best real unit tops out at **302 km/h**
(24.1 kW electrical needed for 480 against 6.0 kW available: a 4.0x power gap), and enlarging the disc
does not help - a 160 mm disc still needs 15.16 kW shaft. That is the "reason this cannot be done
without my intervention" the objective asked for, and it is arithmetic from measured constants, not a
lack of effort.

Secondary decisions the design cannot resolve alone:

1. **Servo mass vs the 45 g allocation.** Four real servos are 96 g (+51.0 g), moving AUW 2.804 ->
   2.855 kg and CG 890.7 -> 887.3 mm. Six (adding the canard pair, which `aero/trim.json` shows is
   required since the canard's sign is opposite the elevon's across the envelope) is +99.0 g.
2. **Hinge pin sizes.** Aileron plate wall 0.877 mm accepts only a **0.5 mm** pin; flap wall 1.624 mm
   accepts 0.8 mm. The two surfaces cannot share a pin unless the aileron is thickened - a geometry
   change, not a tolerance.
3. **Pushrod run.** The wing has **zero interior holes** at the servo stations, so there is no enclosed
   tunnel: the 3 mm slot cut in v23 is a surface channel, and a real pushrod needs either a routed
   channel through a non-load path or an external fairing.
4. **Tray protrusion.** An 11.9 mm tray cannot hide in an 11.11-12.80 mm wing while keeping an outer
   skin. Measured protrusion 3.07 mm (aileron) / 2.08 mm (flap), worth +7.07 % CD0 blunt or +1.06 %
   faired - i.e. fair them, or accept ~9.3 km/h.

## Pushed

`iamdarshg/drone-mech` main is at **0fcaae4**, after PR #23 (design record), #24 (servo integration),
#25 (v23 bays) and #26 (v25 surfaces/horns), all under `highspeed_edf/gripen_v20/gripen/`.
Local-only history remains in `E:\engineering-portfolio-audit` (no remote configured).

## Not done, and why

- No CFD: the WSL distro `Ubuntu2404` has no OpenFOAM, so the drag polar is still a build-up and the
  mesh has no boundary layer. The volume mesh itself is delivered (`gripen_aero_volume.msh`, 307,169
  tets, 106,757 points, verified by meshio).
- No measured propulsion: every EDF figure is static-thrust bench data; nothing at the 133 m/s
  installed design point exists publicly.
- The tray is sized for the cavity but is not yet a discrete tray + lid part set booleaned into the
  wing, and no adhesive line, bolt pattern or insert is modelled at the horn.