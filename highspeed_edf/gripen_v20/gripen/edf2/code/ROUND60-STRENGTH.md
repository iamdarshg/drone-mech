# Round 60 — blade-root strength adjudication (2.7 kW design)

**Verdict: RUN-WITH-CAVEAT.** The p99 stress basis PASSES at the 46,304 rpm design point
(SF 1.68 vs 350 MPa; 1.75 at the 45,500 rpm FEA baseline). The old 203.5 MPa hand model
is retracted and replaced by 135.6–145.6 MPa (SF 2.40–2.58). A local root stress raiser
remains (91 elements, 0.45 %, above 350 MPa): a 1.5–2.0 mm root fillet is required and is
**UNVERIFIED** (no converged fillet submodel was produced). Strength is **not signed off**.

Artefacts: `round60_strength.py` → `round60_strength.json`; pinned by
`test_round60_strength.py` (58/58 checks, exit 0). Inputs: `fea/refine2_validate/validate.json`,
`round60_reconcile.json`, `round60_designstress.json`, `round60_over350.json`,
`round60_te.json`, `round60_clamp.json`, `round60_rpm.json`, `round60_beamcheck.json`,
`blade_root_stress.json`, `staged_duct.json`, `power_closure.json`.

## 1. What the peak actually is

The peak sits on the **trailing-edge (TE) line where the blade leaves the hub**
(r ≈ 12.85–13.0 mm). The TE is a razor wedge: **12.0° included angle** at the root
(`round60_te.json`, constant 11.99–12.00° across 11.6–13.0 mm). A linear-elastic field at
a sharp wedge corner is singular, σ ~ r^−p, so no mesh can converge it.

Evidence that the peak is an artefact, not a physical stress:

| test | result | meaning |
|---|---|---|
| mesh refinement, corrected axis | peak **1562.3 → 3086.6 MPa** (×1.98) while local element size halves (0.72 → 0.37 mm) | peak diverges; p_implied = **1.02** (r^−1) |
| same refinement, p99 | **204.4 → 200.5 MPa** (×0.98) | bulk field stable |
| clamp-depth sweep, same s1 mesh | peak **3087 → 5102 → 11375 MPa** at clamp depths 0.6 → 1.0 → 1.5 mm, peak tracking the clamp edge (xroot = 1.347 / 1.497 mm); 2.0 mm clamp drops it to 691 MPa at a different node | peak follows the boundary condition, not the load |
| hub geometry | peak at r = 12.85 mm, i.e. **inside the 13.0 mm hub** | a stress there cannot exist in the assembled rotor |
| away from the TE line | excluding d < 1.5 mm from the TE, one element still reaches **2320.8 MPa** | the raiser is the whole root transition, not only the TE tip |

`round60_clamp.json`: 6 ccx solves on the exact 20,378-tet s1 mesh, only the fixed node
set changed. Baseline (0.6 mm clamp) reproduces `refine2_validate` s1 exactly
(peak 3086.6, p99 200.5, 91 elements > 350 MPa).

**Adjudication:** the peak is **inadmissible** as a design stress; **p99 owns the
strength status**. That is a peak-ignore rule justified by *evidence* (divergence + clamp
dependence + TE wedge geometry + location inside the hub), not by convenience.

## 2. Axis adjudication

The shipped `fea/blade5` and `refine2` decks spun the blade about **X** (radial) and
pushed the 25 N "stage thrust" along **X** (radial). The corrected decks spin about **Z**
(the rotor axis) and push the thrust along **Z** (`refine2_validate.py` validated the
rebuild reproduces the shipped family before quoting corrected numbers). The corrected
Z-spin field is the admissible one; the X-spin numbers are superseded.

## 3. RPM — the decisive variable

The whole pass/fail hinges on the rpm, and the FEA decks run at 45,500 rpm, which is the
bench/mesh anchor, not the 2.7 kW design point. Three cases, all solved on the s1 mesh
with the corrected axis (`round60_rpm.json`):

| case | rpm | source | p99 MPa | SF(p99) vs 350 | verdict |
|---|---|---|---|---|---|
| FEA/bench baseline | 45,500 | existing decks | 200.5 | **1.75** | PASS |
| **2.7 kW, 480 km/h design point** | **46,304** | `staged_duct.json` (46,303.7) / `power_closure.json` (46,299.4) | **208.0** | **1.68** | **PASS** |
| round-59 conservative upper bound | 49,209 | measured tip Mach 0.796, D 87.6, Va 149.77 | 236.2 | **1.48** | **FAIL** |

The 46,304 rpm comes from the continuity-solved stage-1 inflow (168.69 m/s, 8 blades,
11.70 N/blade); the 0.796 tip Mach that round 59 matched with Va = 149.77 m/s sits at
~46,300 rpm once the continuity-solved inflow is used. 49,209 rpm is kept as the
conservative upper bound, not the design point. **If 49,209 rpm owns, the blade FAILS.**

## 4. Hand model: retraction and correction

`blade_root_stress.json` (203.5 MPa; "root platform ≥ 3.02 mm") is **RETRACTED**:

* it used the **mid-span chord** 21.9 mm × 2.015 mm (A = 44.1 mm²) as the root section,
  but the real root loop at x = 12.0 mm has **A = 10.57 mm²** (chord 13.1 mm);
* it treated the root moment as a scalar and used a flat-plate offset;
* the "≥ 3.02 mm platform" follows from the 44.1 mm² section the blade does not have.

Corrected (`round60_beamcheck.py`): linear axial field on the **real root loop**, exact
polygon moments (A, Cy, Cz, Iy, Iz, Iyz), moments about the cut centroid, solved in the
global (y,z) frame and **verified by integrating the stress back to N, My, Mz** (residual
5.7e-14):

| cut x (mm) | A (mm²) | N (N) | My (N·mm) | Mz (N·mm) | max σ (MPa) |
|---|---|---|---|---|---|
| 12.00 | 10.57 | 666.5 | 293.2 | −221.5 | 135.6 |
| 12.50 | 10.45 | 664.7 | 299.3 | −237.8 | 143.7 |
| 12.85 | 10.58 | 662.6 | 291.2 | −247.5 | **145.6** |
| 13.00 | 10.75 | 662.4 | 280.9 | −250.5 | 144.5 |

**Corrected root-cut beam: 135.6–145.6 MPa → SF 2.40–2.58 vs 350 MPa.** Consistent with
the FEA p99 field (200–236 MPa) given the root-transition concentration. The old 203.5 MPa
was coincidentally near the p99 but built on the wrong section; do not quote it.

## 5. The fix — quantified, UNVERIFIED

p99 passes, but 91/20,378 elements (0.45 %) exceed 350 MPa: **79 at the TE corner, 11 at
mid-span of the root transition, 1 at the LE corner**. So a geometric fix is still required.

* Budget referenced to the corrected root-cut beam: **Kt ≤ (350/1.5) / 145.6 = 1.60**
  (allowable local peak 233.3 MPa for SF 1.5).
* **Recommended root fillet: r = 1.5–2.0 mm** on the 2.0 mm-thick root, with the TE
  corner rounded at the root by the same radius. Inglis/Neuber bracket for this geometry
  gives Kt ≈ 1.1–1.3 → local peak 160–190 MPa → SF 1.85–2.20. **Design point: 1.5 mm
  minimum, 2.0 mm preferred.**
* A fillet alone does **not** need a thicker root platform once the beam stress is the
  corrected 136–146 MPa (the old "platform" conclusion came from the retracted 44.1 mm²
  section and the retracted 203.5 MPa).
* Mass impact: not quantified (no fillet solid was built). The fillet adds material at
  the root only; a CAD mass check belongs to the unverified work.

**Status: UNVERIFIED.** The fillet/hub submodel did not converge in the time available.
What did run: the 6-solve clamp sweep and the 3-solve rpm sweep on the s1 mesh (all ccx
exit 0). What did not: any filleted geometry mesh or solve, so no converged fillet stress
exists. The recommendation is analytical, not FEA-verified.

Next step: build a local hub + blade + fillet submodel (1.5 and 2.0 mm), mesh at two
sizes, show the fillet peak converges and clears 233 MPa, then re-run the s1 deck with
the filleted root.

## 6. Verdict

| item | status |
|---|---|
| p99 basis at 46,304 rpm (SF 1.68) | **PASS** |
| p99 basis at 45,500 rpm (SF 1.75) | PASS |
| hand model corrected (136–146 MPa, SF 2.40–2.58) | PASS |
| local root stress, 91 elements > 350 MPa | **OPEN** — needs 1.5–2.0 mm fillet |
| fillet submodel | **UNVERIFIED** |
| p99 basis if 49,209 rpm owns (SF 1.48) | **FAIL** |
| overall | **RUN-WITH-CAVEAT, not signed off** |

## 7. Limits

* No filleted geometry was meshed: the fix is analytical, status UNVERIFIED.
* Material is **ASSUMED** CFRP 1550 kg/m³ (the mould receipt states no material or
  layup); 350 MPa allowable is the program's number.
* The 25 N/blade aero load is ~2.1× the 480 km/h stage-1 blade thrust (11.7 N); the
  attribution run drops aero: p99 231.5 → 235.7 MPa (+3.4 %), so it is a mild
  conservative bound, not a resolved aerodynamic load.
* Peak stress is not a physical stress; no notch/fatigue rule has been applied to the
  root transition.
* Thermal is a 9.6 K uniform step, not a transient; hub conduction and hinge moments are
  not modelled.
* 49,209 rpm remains an unresolved alternative design rpm; the status flips to FAIL there.

## 8. Reproduce

```powershell
cd D:\ep-audit-evidence\push\drone-mech\highspeed_edf\gripen_v20\gripen\edf2\code
python round60_strength.py      # writes round60_strength.json
python test_round60_strength.py # 58/58 checks, exit 0
```

Solver runs (CalculiX 2.21, WSL Ubuntu2404):
`fea/refine2_validate/{s0,s1}_corrected` (fea-audit), `fea/round60_clamp/d*` (6 solves),
`fea/round60_rpm/r45500|r46304|r49209` (3 solves).
