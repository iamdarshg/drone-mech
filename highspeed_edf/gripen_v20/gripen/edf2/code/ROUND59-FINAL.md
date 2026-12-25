# Round 59: the drag basis, the ESC, the fans and the thermal at the owner's 2.7 kW point

Status: **C1 is MET; the envelope is NOT.** The 480 km/h thrust requirement was
being set against the **1.596 m body's** drag. Adjudicated against the buildable
R-01-compliant 1.35 m airframe, the +20 % requirement is **67.57 N**, and the
2.7 kW design clears it. The ESC, thermal and control gates still fail, and the
real-OpenFOAM aeroelastic / FEA-CFD evidence is still absent.

Scoreboard (`python envelope_scoreboard.py`): **1 PASS, 3 FAIL, 2 UNKNOWN, 4 RUN**,
`ENVELOPE NOT MET`, exit 1.

## The three owner questions

| question | answer |
|---|---|
| Does 2.7 kW close the +20 % thrust requirement? | **Yes — on the compliant drag basis.** Compliant 480 km/h drag 56.31 N (band 55.34–56.88 N); need 67.57 N. Max fitting pair 2 × 85.97 mm makes **80.96 N at η 0.90** (+43.8 %) and **76.92 N at measured η 0.85** (+13.8 % over the 1.20× need). |
| Is the latest ESC good for 2.7 kW? | **No.** 60 A/phase is the design/burst rating. 2700 W draws 60.8 A bus / **66.1 A phase** nominal and **67.1 A at sag** → over by 6.1 / 7.1 A. Needs a **70 A continuous/phase** ESC (420 A aggregate) with the top-side spreader; 60 A caps motor power near 2.45 kW. |
| Do the fans fit, and what do the thermals do? | 87.6 mm is the measured shipped rotor; 2 × circular 87.6 = 175.2 mm > 171.95 mm fuselage → **does not fit**; max fitting circular pair **2 × 85.97 mm**. 130.59 / 131.91 mm are unbuilt design targets and exceed the 91.41 mm measured exhaust cavity. Thermal: **ESC 157.2 °C vs 100 °C (1.57×)**, winding 181.6 °C vs 155 °C (1.17×); needs r_esc ≤ 0.898 K/W **and** r_sa ≤ 0.2315 K/W. |

## What changed and why

### 1. C1 drag basis — adjudicated 56.31 N, not 79.35 N (`round59_drag_basis.json`)

79.35 N is `q · S_ref_model(0.3523) · CD(0.020685)` — the **1.596 m body**, whose
CD0 was built on S_wet 1.5868 m². That exceeds the 1.35 m compliant closed solid's
1.2129 m² by 1.31×; wetted area cannot exceed the closed surface and parasite drag
is linear in it. The 1.596 m body is what **R-01 forbids**. 44.64 N is also
inadmissible (it omits 11.20 N of the measured 20.36 N duct). 67.67 N is the
closed-solid stress ceiling only.

Adjudicated design value: **56.31 N** (round-44 measured occlusion proxy at
S_wet 0.9228 m²; band 55.34–56.88 N). Independent cross-check: area-scaled
79.10 × (1.35/1.596)² = 56.58 N.

### 2. Geometry — measured from the compliant STL (`gripen_print_v24_r01compliant.stl`)

Length 1.349988 m, span 0.718855 m, fuselage **171.95 mm wide × 139.31 mm tall**,
total area 1.21291 m², 47,952 tris. It is a uniform 0.845758677 scale of the
1.596 m body (203.1 × 164.7 mm). The compliant solid has **no duct cavity** — it
is sealed aft of x = −0.165; the only openings are two ~35 mm forebody inlets.
Through the existing scaled exhaust the cap is **77.3 mm**, so any duct above
77.3 mm needs a new duct station.

Two circular 87.6 mm ducts need 175.2 mm — **3.2 mm too wide**. The max fitting
pair is **2 × 85.97 mm**. (Note: `MASTER.md` lists the shipped duct as a flattened
84.9 × 95.9 mm section; two of those total 169.8 mm and fit — but a *circular*
rotor of 87.6 mm does not, and the 84.9×95.9 and 97.19×91.41 cavity measurements
remain unreconciled.)

### 3. Direction trade at 2.7 kW (`round59_direction_trade.json`)

Actuator disk, real annulus (26 mm hub), V0 = 133.33 m/s, P_shaft = 6 × 2700 ×
0.88 × 0.97 = 13,828 W. Ranked: **#1 2 × 85.97 mm max fitting pair** (no fuselage
change; 80.96 N at η 0.90; needs a new duct station); #2 1 × 139 mm single;
#3 2 × 130.6 mm (needs a ~262 mm fuselage; 87.0 N at η 0.90). The old shipped
2 × 87.6 mm (if it fit) is 81.31 N at η 0.90.

### 4. ESC / fan / thermal gates (`round59_hardware_gates.json`)

- ESC: 60 A/phase is design/burst, 1.67× the board-only FET continuous limit
  (26.8–52.0 A, central 35.9 A at 45 °C / Tj 175 °C without the mandated top-side
  spreader). Copper holds 65.1 A worst phase at 18 µm; the rev_b board still has
  499 unconnected, 17 clearance pairs <0.6 mm and a 15 A BEC FAIL.
- At 2700 W: 60.81 A bus nominal / 66.10 A phase (over 6.10 A, +10.2 %); at sag
  (8.1 Ah, 12S, 17.93 mΩ) 61.69 A bus / 67.06 A phase (over 7.06 A, +11.8 %).
  Required: **70 A continuous/phase**. 60 A caps motor power near 2.45 kW.
- Thermal at 2700 W: loss 395.28 W/motor (q_cu 81.1, q_iron 242.9, q_esc 71.3);
  ESC 157.16 vs 100 °C; winding 181.64 vs 155 °C; **thresholds tighten from the
  2664 W 0.238/0.911 to r_sa ≤ 0.2315 K/W and r_esc ≤ 0.8981 K/W**. Cooling the
  ESC alone moves the limit to the winding; an exposed 40 mm can alone leaves
  winding at 161.6 °C; both still miss 155 °C. First transient limit stator
  32.0 s; pack 60 °C at 36.5 s.

## Integration

- `envelope_scoreboard.py`: C1 now reads 56.31 N / 67.57 N from
  `round59_drag_basis.json` + `round59_direction_trade.json` and reports the
  measured-η 0.85 thrust and the drag/thrust caveats. `C4.temperature` and
  `C4.electrical` now report the 2.7 kW round-59 gates. Other rows unchanged.
  `envelope_scoreboard.json` regenerated; `test_round59_scoreboard.py` pins it
  (18 assertions + 2 mutants; reverting drag to 79.35 makes C1 FAIL again).
- `STATUS_AUTHORITY.md`: airframe drag, closure, thermal, electrical, control rows
  updated to the round-59 owners.
- `MASTER.md`: §2.2.3 and §9 item 8 now state the compliant drag basis and that
  C1 is met while the remaining gates still fail. `verify_coupled_report.py`
  still 58/58.

## Still open (the honest state)

- **C4.temperature FAIL** — needs r_esc ≤ 0.898 K/W AND r_sa ≤ 0.2315 K/W.
- **C4.electrical FAIL** — needs a 70 A continuous/phase ESC + spreader.
- **C4.control_authority FAIL** — servo margin 0.83 at 480 km/h / 25°; throw
  ≤ 13.9° or a 2:1 lever.
- **C2/C3 UNKNOWN** — no FEA-CFD coupled / real-OpenFOAM aeroelastic result.
- **C4.rigidity RUN** — flutter clearance is WITHDRAWN/OPEN (do not quote a
  flutter margin).
- **C4.pressure RUN** — 996.8 Pa = 109.4 % of 911 Pa/stage; stage η NOT validated.
- **C4.strength RUN** — `fea/blade5/blade5.json` peak SF 0.215 at a singular
  re-entrant corner vs p99 SF 2.19–2.33; unresolved conflict.
- **Drag** is a build-up + measured duct, NOT a CFD force; **thrust** is
  actuator-disk, stage η not validated. Both would change the margin if wrong.
- The 2 × 85.97 mm pair needs a **new duct station** and is 0.01 mm inside the
  current fuselage width.
- **C6 CAM** correctly not started.

## Test record (2026-12-25)

```
round59_drag_basis.py        exit 0  8/8 checks PASS
round59_hardware_gates.py    exit 0
round59_direction_trade.py   exit 0  18/18 checks
test_round59_drag_basis.py   exit 0  GREEN (+ 7/7 mutants)
test_round59_hardware_gates.py exit 0 GREEN (41 checks)
test_round59_direction_trade.py exit 0 16 tests OK
test_round59_scoreboard.py   exit 0  GREEN (18 + 2 mutants)
verify_coupled_report.py     exit 0  58/58 PASS
envelope_scoreboard.py       exit 1  ENVELOPE NOT MET (expected)
```
