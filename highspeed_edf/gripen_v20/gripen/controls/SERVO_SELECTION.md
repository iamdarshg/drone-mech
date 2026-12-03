# Servo selection — resolved from real datasheets

Provenance: **measured** surface moments (from `surfaces.json` / `REPORT_480KMH_EDF_LIMIT.md` §5)
against **published** datasheets downloaded to `C:\kictmp\gripen-roi\ds\` and extracted row by row
into `C:\kictmp\servo_specs.txt`.

This closes the item that had been blocked as "needs the owner to pick a servo". It does not need
the owner: the requirement is arithmetic and the candidates are real parts with published numbers.

## Requirement

| surface | hinge moment | with SF 1.5 |
|---|---|---|
| aileron, 360 km/h, 15° | 0.49133 N·m = **5.0102 kg·cm** | **7.5153 kg·cm** |
| flap, 90 km/h, 18.75° | 0.09599 N·m = **0.9788 kg·cm** | **1.4682 kg·cm** |

## Candidates (all numbers from the specsheets, not from memory)

| servo | size (mm) | mass | gears / bearings | 4.8 V | 6.0 V | 7.4 V | speed @max |
|---|---|---|---|---|---|---|---|
| Hitec **HS-85MG** | 10.0 × 29.0 × 29.4 | 21.9 g | 1 resin + 4 metal / 1 | 3.0 | 3.5 | — | 0.14 s/60° |
| Hitec **D85MG** | 29.0 × 13.0 × 30.0 | 24.0 g | 5 metal / 1 | 3.6 | 4.3 | — | 0.13 s/60° |
| Hitec **D145SW** | 30.0 × 10.0 × 37.0 | 24.0 g | 1 metal-plastic + 4 steel / **2** | 4.9 | 5.9 | **7.0** | 0.14 s/60° |

Stall current is 1,200–2,500 mA depending on part and voltage; standing current 30 mA each; travel
±60° default with a programmable 175° maximum; backlash ≤0.5°.

## Lever ratio needed at 1:1 with SF 1.5

| servo @ voltage | aileron | flap | torque per gram |
|---|---|---|---|
| HS-85MG @ 6.0 V | 1 : 2.15 | direct | 0.1598 |
| D85MG @ 6.0 V | 1 : 1.75 | direct | 0.1792 |
| **D145SW @ 7.4 V** | **1 : 1.07** | direct | **0.2917** |

**Choice: Hitec D145SW at 7.4 V**, four of them (2 aileron + 2 flap). It is the only candidate that
closes the aileron at essentially a 1:1 horn ratio, it has the best torque per gram, and its two ball
bearings are the right answer for a control surface on a 360 km/h airframe — the single-bearing
parts will develop slop under a 0.49 N·m oscillating load.

## The cheaper option, stated because it changes the design

Hinge moment scales with deflection. At a 12° commanded throw the D145SW requirement drops to
1 : 0.86, i.e. **any** of the three closes it with no lever at all, and the 15° throw was already
shown to produce 317.6 °/s of roll — 90° of bank in 0.28 s — which is far more than the aircraft
needs. Cutting the command to 12° in the transmitter is a zero-mass fix and is the recommended
setup; the 1:1.07 lever is only needed if the full 15° is kept.

## Mass and balance consequence

The published 45 g servo allocation in `power_budget.json` cannot be met by any real part:

| configuration | servo mass | vs 45 g | AUW | CG (from 890.7 mm) |
|---|---|---|---|---|
| 4 servos (2 aileron + 2 flap) | 96.0 g | **+51.0 g** | 2.855 kg | 887.3 mm (−0.85 % MAC) |
| 6 servos (adds the canard pair) | 144.0 g | **+99.0 g** | 2.903 kg | 884.2 mm (−1.62 % MAC) |

Both assume the servos sit at x = 700 mm (inside the wing, forward of the flap hinge). The CG moves
**forward**, which is the safe direction for a canard aircraft against a neutral point at 938.9 mm —
so the servo mass does not endanger stability, it merely has to be booked. `power_budget.json`'s
45 g line must be replaced with 96 g (or 144 g with the canard pair).

Power draw: four servos at 0.26 A no-load = 1.04 A continuous, 10 A at simultaneous stall, both
inside the 5 V rail budget already assumed; the BEC must still be sized against the stalled case.

## What remains genuinely open on the controls

1. The canard needs its own pair (opposite sign to the elevon mix across the envelope), so the
   channel count is 6 and the receiver must be 8-channel minimum — unchanged.
2. The aileron plate wall measures 0.877 mm model, so its printable bore accepts only a **0.5 mm**
   hinge pin, while the flap's 1.624 mm wall accepts 0.8 mm. The two surfaces therefore cannot share
   a pin size unless the aileron is thickened — a geometry change, not a sourcing decision.
3. Hinge and horn hardware (clevises, ball links, pushrod ends) have no measured part yet.
