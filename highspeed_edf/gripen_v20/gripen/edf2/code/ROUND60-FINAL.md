# Round 60 — final state: what closed, what still fails, what needs the owner

**Verdict: ENVELOPE NOT MET.** 2 PASS (C1, C4.control_authority), 2 FAIL
(C4.temperature, C4.electrical), 2 UNKNOWN (C2, C3), 4 RUN (thrust, pressure,
rigidity, strength). Scoreboard: `envelope_scoreboard.py` → `envelope_scoreboard.json`.

Round 60 closed the *design* analysis for thermal/electrical/control/strength and
made the remaining gates explicit. Nothing is built.

## Where each gate stands

| gate | state | what closes it |
|---|---|---|
| C1 thrust +20 % | **PASS on the walled fit** — 2 × 81.0 mm duct (2 mm wall + 2 mm web) makes 79.81 N at η 0.90 vs 67.57 N needed (+41.7 %), 75.86 N at η 0.85 (+12.3 %). 85.97 mm was a zero-wall width bound. | Build the 81 mm duct station; resolve the 3-stage stack (108.7 mm + gaps) overlapping the canard root in x −0.12..0.02; reconcile the 82.5 N RANS drag (+46.5 % over the 56.31 N basis) |
| C4.temperature | **FAIL on the pack** — motor/ESC steady pass (ESC 91.6 °C, winding 141.6 °C, stator 96.8 °C) with r_esc 0.7805, r_sa 0.1889; pack reaches 60 °C at 35.4 s (8.1 Ah) / 45.3 s (9.16 Ah) → 2.7 kW is a BURST. | Active pack cooling: sustained 2.7 kW needs r_pack ≤ 0.0143 K/W (h ≈ 700 W/m²K on 0.10 m², liquid cold plate); passive sustains ~180 W/motor, forced air (0.10 K/W) ~1115 W. **Hardware (round 60c)**: cold plate small (0.205 m², 3.5 L/min, 5 W pump) but **air-side rejection needs ~0.50 m² = 54 % of the wetted airframe** at the drag-basis h (281 W/m²K, 17.5 K dT), an external radiator is impossible (0.02 m² face = 218 N drag vs 56.3 N budget), the loop adds +1.17 kg (actuator-disk T/W 2.05 → 1.77, below R-04), and on a 40 °C day the area exceeds the whole airframe (127 %); a 16.2 Ah pack cuts it to 0.27 m² (29 %). Or accept 2.7 kW as a burst with a documented duration |
| C4.electrical | **FAIL on R-12/R-13** — as-built 60 A ESC fails (66.1 A/phase nominal / 67.1 A sag); 70 A/phase ESC + 25 µm plating passes hardware (67.06 A sag, 4.4 % margin), but 2.7 kW draws 60.81 A nominal / 61.69 A sag vs the locked 50 A / 60 A caps. | Owner decision: revise R-12/R-13 (e.g. 65 A nominal / 70 A burst) or size the sustained point at ≤ 60 A/stage (2637 W/motor, still clears C1 at 81 mm) |
| C4.control_authority | **PASS with design change, yaw UNVERIFIED** — as-built 8.0/7.5 mm lever margin 0.83 fails; printed 2:1 lever (6/12 mm) + flap limited to 10° at 480 km/h gives aileron 25° margin 1.56, flap 10° margin 1.54; roll unchanged 41.02 N·m. Yaw sized, not built (needs ≥ 12 kg·cm servo at 20°). | Build the 2:1 lever, set the 10° flap limit, and add the yaw servo/hinge/horn |
| C4.strength | **RUN, not signed off** — p99 PASS (SF 1.68 at 46,304 rpm / 1.75 at 45,500); 91 elements (0.45 %) > 350 MPa at the root transition; 1.5–2.0 mm root fillet required and UNVERIFIED. Hand model 203.5 MPa retracted → 136–146 MPa. 49,209 rpm → SF 1.48 FAIL. | Filleted-root FEA; confirm the governing rpm |
| C4.pressure | RUN — static rise 996.8 Pa = 109.4 % of 911 Pa/stage; stage η NOT validated | A cascade that actually loads the blade |
| C4.rigidity | RUN — divergence 2.94–4.07× design speed; tip deflection 0.28–0.39 mm; flutter OPEN (k-method candidates ~80× over residual bar) | Qualified flutter analysis |
| C2 / C3 | **UNKNOWN** — one-way CFD (RANS 388k cells) → flexible beam FE only; no mesh motion, no second CFD pass, no 3-D solid/shell FEA | Closed-loop CFD↔FEA and a 3-D FEA |

## Owner decisions still open

1. **R-12/R-13 at 2.7 kW** — revise the locked caps, or accept 2637 W/motor.
2. **R-13 burst duration** — thermal closure assumes ≤ 30 s at 2.7 kW; longer needs a bigger pack or active cooling.
3. **Active pack cooling is approved** — the required r_pack ≤ 0.0143 K/W (liquid cold plate at 2.7 kW) is now a design input, not a question.

## Durability added this round

- `round60_sustained_point.py` — the sustained-point / active-pack-cooling model
  (cooling ladder, required r_pack, current-limited points, pack energy).
  Re-run after any power/pack change.
- `envelope_scoreboard.py` — C1 now reads the walled-fit duct row; C2/C3 read the
  FSI verdict; C4 rows read the round-60 owners (temperature, electrical,
  control, strength, pressure, rigidity).
- `test_round60_sustained_point.py` (23 checks), `test_round60_scoreboard.py`
  (44 checks incl. a walled-duct mutant), and the updated
  `test_round59_scoreboard.py`.
- `round60_control.node.test.mjs` now runs the sustained-point and scoreboard
  checks too.

## Reproduce

```bash
cd edf2/code
python round60_sustained_point.py && python test_round60_sustained_point.py
python envelope_scoreboard.py            # exits 1: ENVELOPE NOT MET
python test_round60_scoreboard.py
```
