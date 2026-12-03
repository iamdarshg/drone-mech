# Gripen: the 480 km/h requirement is not reachable with an EDF — measured, with the exact gap

Written 2026-11-30. Supersedes the 480 km/h sections of `REPORT_480KMH_AND_BALANCE.md`, whose drag
figure (D = 49.55 N) came from an inherited CD0 and whose "480 km/h is reachable" conclusion was wrong.

## 1. The decisive number, derived rather than inherited

Two CD0 values were in circulation and they disagreed by 2.3×, so neither could decide the question:

| source | CD0 | at 480 km/h |
|---|---|---|
| `REPORT_AERO2_V10.md` (inherited) | 0.012892 | 49.5 N |
| `gripen-controls` `power_budget.json` | 0.030 | 115.2 N |

I derived it from the measured wetted areas of the v20 mesh (`C:\kictmp\edf\cd0.py`) using
`CD0 = Σ Cf·FF·Q·S_wet / S_ref`, fully turbulent flat-plate friction (the honest assumption for a
3D-printed skin with layer lines):

| body | wetted m² | Cf | FF | Q | Cd0 contribution |
|---|---|---|---|---|---|
| fuselage | 0.7731 | 0.002747 | 1.144 | 1.00 | 0.00689 |
| canopy | 0.0167 | 0.004438 | 2.036 | 1.05 | 0.00045 |
| wing R | 0.3128 | 0.003380 | 1.215 | 1.05 | 0.00383 |
| canard R | 0.0631 | 0.003884 | 1.337 | 1.05 | 0.00098 |
| fin | 0.1302 | 0.003523 | 2.014 | 1.10 | 0.00072 |
| wing L / canard L | mirror | | | | 0.00383 / 0.00098 |

Total wetted **1.5868 m²** (wetted/S_ref = 4.743). **CD0 = 0.01873, and 0.02060 with a 10 %
allowance for leakage, protrusions and surface imperfection.** Sanity check: the real Saab Gripen
flies at Cd0 ≈ 0.02 referenced to wing area, so a build-up landing there is credible.

**A bug worth recording, because it changed the answer by 2.2×:** the first build-up treated the
vertical fin as a horizontal surface — chord x, span y, so "t/c" came out as y/x = 52.8 %, giving a
form factor of **11.1** and 46 % of the total drag. A fin's thickness axis is z, not y. With the axes
corrected the fin contributes 0.00072 instead of 0.0159 and CD0 drops from 0.0362 to 0.0206.

## 2. What that means at 480 km/h

q = 10,889 Pa, CL = 0.0072, **drag = 79.1 N** (the induced term is negligible at this CL, so drag is
essentially mass-independent: 79.10 N at 2.804 kg, 79.13 N at 4.217 kg).

The aircraft therefore needs **thrust equal to 2.88× its own weight** at 480 km/h. A 90 mm EDF
develops about 43 N of *static* thrust, i.e. T/W 1.56 at rest, and installed thrust at 1.3× exhaust
velocity is a fraction of that. The requirement is not a fan problem, it is an order-of-magnitude
problem.

Shaft power to hold 480 km/h, by exit diameter (fan efficiency 0.75):

| exit mm | Ve m/s | Ve/V0 | ideal kW | @0.75 kW |
|---|---|---|---|---|
| 60 | 209.9 | 1.57 | 13.35 | 17.80 |
| 70 | 203.6 | 1.53 | 12.82 | 17.09 |
| 92 | 188.8 | 1.42 | 12.91 | 17.21 |
| 110 | 172.7 | 1.30 | 12.10 | 16.14 |
| 140 | 159.6 | 1.20 | 11.59 | 15.45 |

Optimum found by bisection on the whole design (`C:\kictmp\edf\fan_close.py`): **92 mm fan needs
16.82 kW shaft = 18.69 kW electrical**; a 160 mm fan still needs 15.16 kW shaft.

## 2b. The fan efficiency is not assumed — it is calibrated against a measured fan

Every number above uses η = 0.75, which was an assumption. There is one fully published bench point
for this fan class in `gripen\edf3\motor_research.md` — **HET 9305-700 + 700-68-1400Kv, 10S:
36.35 V × 82.4 A = 3,000 W electrical, 45,180 rpm, 43.15 N static** — so I solved for the efficiency
that reproduces it (`C:\kictmp\edf\calibrate.py`):

| η_fan | model static thrust | error vs 43.15 N |
|---|---|---|
| 0.50 | 39.01 N | −9.6 % |
| 0.55 | 41.57 N | −3.7 % |
| **0.582** | **43.15 N** | **0.00 %** |
| 0.70 | 48.82 N | +13.1 % |
| 0.75 | 51.12 N | +18.5 % |

**Calibrated η = 0.582**, and the independent cross-check on the same fan at 8S (2,616 W, 39.23 N
measured) gives **39.38 N, +0.4 %**. The momentum model is therefore validated to under half a
percent against real data — which is what makes the verdict below trustworthy rather than a guess.

Re-run with the calibrated efficiency, the top speeds fall by 20–27 km/h:

| unit | P_elec kW | top speed at η 0.75 (old) | **at η 0.582 (calibrated)** |
|---|---|---|---|
| HET 9305-700 8S | 2.62 | 249 | **228** |
| HET 9305-700 10S | 3.00 | 260 | **239** |
| Schübeler HST + DSM4335 | 4.10 | 289 | **266** |
| Jetfan 90 v2 at limit | 5.50 | 319 | **293** |
| Schübeler HST + DSM4341 | 6.00 | 329 | **302** |

And the power 480 km/h needs rises to **24.1 kW electrical — 4.0× the largest real 90–93 mm unit**
(was 18.69 kW / 3.1× at the assumed efficiency). The calibration moves every conclusion in the same
direction, so the verdict hardens rather than weakens.

## 3. No EDF can supply it, and enlarging the fan does not help

Largest real 90–93 mm units, each figure traced to a fetched page (`gripen\edf3\motor_research.md`):

| unit | electrical | measured/claimed static thrust |
|---|---|---|
| HET 9305-700 (bench, 10S) | 3,000 W | 43.15 N |
| Jetfan 90 v2 | up to 5,500 W | 61.8 N @ 6.3 kgf |
| Schübeler DS-51-DIA HST + DSM4341-1050 | 3.5–6.0 kW | 53–76 N |

Top speed with those and CD0 = 0.0206 (`C:\kictmp\edf\edf_limit.py`):

| unit | electrical kW | shaft kW | η 0.65 | η 0.75 | η 0.85 | **η 0.582 (calibrated)** |
|---|---|---|---|---|---|---|
| HET 9305-700 8S | 2.62 | 2.35 | 237 | 249 | 259 | **228** |
| HET 9305-700 10S | 3.00 | 2.70 | 248 | 260 | 272 | **239** |
| Schübeler HST + DSM4335 | 4.10 | 3.69 | 276 | 289 | 302 | **266** |
| Jetfan 90 v2 at limit | 5.50 | 4.95 | 304 | 319 | 333 | **293** |
| Schübeler HST + DSM4341 | 6.00 | 5.40 | 313 | 329 | 343 | **302** |

**Best real unit: 302 km/h at the calibrated efficiency. Requirement: 480 km/h.**
Enlarging the disc is measurably futile: at a 5.4 kW shaft budget a 92 mm disc gives ~300 km/h and a
160 mm disc gives ~310 km/h — about 10 km/h for an intake 10 % of the aircraft's length.

**Verdict: 480 km/h is not achievable with a ducted fan in this airframe.** It needs a turbine, or a
fundamentally lower-drag and higher-powered design. This is the intervention point the goal asked
for, and it is a *requirement* conflict, not an effort shortfall.

The gap, stated three ways: speed 480 / 302 = **1.59x**; power at the calibrated efficiency
24.1 / 6.0 = **4.0x**; and thrust required at 480 km/h is **2.88x the aircraft's own weight**, which
no ducted fan reaches at 1.4x its exhaust velocity.

## 3b. Independent cross-check of CD0 by a different route

A build-up can be self-consistently wrong, so I checked it against a route that shares none of its
assumptions — the pure skin-friction floor, which every real aircraft must exceed:

- Reynolds number over the full 1.596 m length at 133.3 m/s: **1.419×10⁷**, flat-plate
  `Cf = 0.074/Re^0.2 = 0.002747`
- friction floor with form factor and interference set to 1.0 (impossible in practice):
  **CD0 ≥ 0.01237**
- the build-up with form factors: **0.01873** raw, 0.02060 with allowance

**Ratio 1.51**, inside the 1.2–2.2 band a real aircraft build-up occupies, so the number is credible.

And the same arithmetic says what would be needed: **a 6 kW electrical (5.4 kW shaft) EDF delivers
only 22.1 N at 480 km/h**, so holding that speed on it demands **CD0 = 0.00575 — a 72 % drag cut**
below a build-up of the aircraft's own geometry. That is not a refinement; it is a different aircraft.

## 4. The rotor the requirement would need, and whether it could be printed

If the power problem were solved, the rotor is defined by the momentum solve: annulus 66.45 cm²,
Ve 188.8 m/s, mass flow 1.535 kg/s, pressure rise **11,971 Pa**, swirl 63.3 m/s at the mean radius,
**42,110 rpm**, tip speed 202.8 m/s, **tip Mach 0.596**.

Real 90 mm EDFs are rated 45,000–53,000 rpm, so the speed itself is inside the mechanical envelope.
The blade design (`C:\kictmp\edf\rotor.py`): at solidity 0.70 an **11-blade** rotor has a 14.0 mm
mean chord and section Cl 0.61 at Re 2.1×10⁵, and a **9-blade** rotor a 17.1 mm chord at Cl 0.61,
Re 2.6×10⁵ — both comfortably inside a sustainable Cl.

Printed-blade survival at 42,110 rpm (root section, centrifugal plus aerodynamic bending):

| material | blades | centrifugal | bending | allowable | verdict |
|---|---|---|---|---|---|
| PLA, printed **upright** (load across layers) | 9 | 21.4 MPa (SF 1.9) | 23.9 MPa (SF 1.7) | 41 MPa interlayer | marginal |
| PLA, printed **flat** (load in-plane) | 9 | 21.4 MPa (**SF 3.2**) | 23.9 MPa (**SF 2.8**) | 68 MPa bulk XY | **viable** |
| PA-CF, upright | 9 | 19.2 MPa (SF 1.0) | 23.9 MPa (SF 0.8) | 20 MPa interlayer | **fails** |
| PA-CF, upright, 12 blades | 12 | 19.2 MPa (SF 1.0) | 42.6 MPa (SF 0.5) | 20 MPa interlayer | **fails** |

**Print orientation is decisive and had not been specified anywhere.** A rotor printed flat puts the
centrifugal load in the XY plane (PLA bulk yield 68 MPa, SF 3.2); printed upright it pulls across
layer bonds and PA-CF fails outright, because its interlayer adhesion (20 MPa) is *worse* than PLA's
(41 MPa) even though its bulk strength is comparable. So: **PLA, printed flat, 9 blades** — and the
counter-intuitive finding is that the carbon-filled filament is the wrong choice for this part.

## 5. Control system and surface choice (agent `gripen-controls`, cross-checked)

The architecture is **6 servos**, not 4: 2 aileron/elevon, 2 flap, 2 canard. The canard **cannot be
slaved to the elevon mix**, and this is confirmed from the trim table rather than assumed —
`D:\ep-audit-evidence\gripen\aero\trim.json` shows the two deflections with opposite signs across the
envelope (V=12 m/s: elevon +9.06°, canard −9.31°; V=20: elevon −0.25°, canard +0.25°). It needs its
own channel and its own servo pair; an 8-channel rx is the practical minimum.

Hinge moments at the envelope (deflection scheduled with speed, which is what the aircraft can
actually do): aileron **0.491 N·m = 5.01 kg·cm at 360 km/h / 15°**, flap 0.096 N·m = 0.98 kg·cm at
90 km/h / 18.75°. With SF 1.5 that asks 7.52 and 1.47 kg·cm at 1:1, or **3.76 and 0.73 kg·cm with a
2:1 lever** — so a ~3.8 kg·cm servo class with a 2:1 horn does it. Mass budget 11.25 g per servo to
stay inside the 45 g allocation.

Pushrod: load 18.0 N over 120 mm. **1.0 mm piano wire buckles (P_cr 6.7 N — fails)**; 1.5 mm steel
(34.1 N, SF 1.9) or 2.0 mm carbon rod (37.7 N, SF 2.1) both clear it.

**Hinge pins — a real geometry constraint found:** the measured aileron plate wall is **0.877 mm
model** and the flap wall **1.624 mm model**. A 0.5 mm pin needs a 0.65 mm bore and fits both; an
0.8 mm pin needs a 0.95 mm bore and **cannot fit the aileron**. So the two surfaces cannot share one
pin size unless the aileron is thickened — that is a geometry change, and it is the kind of thing the
goal asked to surface rather than paper over.

**Two defects in that agent's own outputs, corrected here:**
1. `power_budget.json` uses **CD0 = 0.03**, giving 115.1 N drag at 480 km/h instead of the measured
   79.1 N. Its "480 km/h is infeasible" conclusion is therefore right for the wrong magnitude — the
   corrected figure is 24.1 kW electrical, not 27.9 kW.
2. Its static-margin note reads "1 mm of CG shift = 236.40 % MAC", which is off by three orders of
   magnitude: MAC is 3,734.64 mm, so 1 mm is **0.0268 % MAC**. The conclusion drawn from it (a 5 %
   margin needs the CG 21.2 mm ahead) is correct, so only the quoted coefficient is wrong.

**And the neutral point agrees between two independent implementations** — their `x_ac` 1.4177 m
model and my VLM's 1.2415 m model are both measured from model x = 0 with the nose at −7.0482 m, so
from the nose they are **958.9 mm and 938.9 mm: a 20 mm spread, 1.25 % of length**. Two separate
panel codes landing that close is the strongest evidence in this report that the pitching-moment
result is not a coding artefact.

## 6. What this leaves the owner to decide

The physics closes at 302 km/h with an EDF. Three coherent ways forward, each with a cost:

1. **Accept ~300 km/h** and build the airframe as drawn with a Schübeler-class 92 mm unit. The design
   then closes completely: AUW 2.804 kg, 12 % MAC, pack at x = 1416 mm (verified to fit — the
   fuselage section there is 128.4 × 147.4 mm against a 115 × 35 × 25 mm pack), 4 min endurance.
2. **Keep 480 km/h** and accept a turbine, a much larger airframe, or a far lower CD0 — all of which
   mean redesigning the airframe rather than finishing it.
3. **Keep 480 km/h as a stretch target** and size for ~400 km/h (which needs ~10 kW shaft, still above
   any 90 mm EDF but reachable by a 120–140 mm unit), accepting a larger duct.

I have not chosen between these, because option 1 changes the deliverable's headline number and
option 2 changes the aircraft; both are the owner's call. Everything else in the design still closes
at 2.804 kg / 12 % MAC.

## 7. Honest limits of this analysis

- **No CFD was run.** There is no OpenFOAM in the WSL distro (`Ubuntu2404` has no `blockMesh`,
  `snappyHexMesh` or `simpleFoam`), so CD0 is a component build-up and the polar is the report's.
  A panel-method drag estimate would not change the conclusion: the gap is 3.1× in power, not 20 %.
- The VLM supplies slopes and the neutral point, not CD0. Its validation is in
  `REPORT_480KMH_AND_BALANCE.md` (line-vortex 0.0002 % error, AR-6 wing slope −6.2 %, AC 25.9 %/25 %).
- The installed-thrust loss of a real EDF at 133 m/s is not measured by anyone in the sources I
  fetched; every bench figure above is static.
- Endurance assumes 4 min at full power, which the owner has not specified.