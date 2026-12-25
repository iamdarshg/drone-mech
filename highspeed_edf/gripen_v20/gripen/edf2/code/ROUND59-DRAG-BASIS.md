# Round 59: The Compliant Drag Basis — 56.3 N, Not 79.35 N

Status: **drag basis adjudicated; +20 % thrust obstacle removed.** The 480 km/h drag of
the buildable R-01-compliant airframe is **56.3 N** (band **55.3–56.9 N**), not 79.35 N.
79.35 N is the **1.596 m body's** drag. At 2.7 kW/motor the +20 % requirement is
**67.6 N**, and the largest duct pair that physically fits the 1.35 m body
(**2 × 85.97 mm**) makes **81.8 N** at fan efficiency 0.90 — a **+45 %** margin on drag.

Script: `round59_drag_basis.py` → `round59_drag_basis.json` (8 checks, 0 failed, exit 0).
No existing source or data file was modified by this round; the only files written are
the three listed here (a diagnostic run of `drag_buildup.py` had touched its JSON output
and that file was restored to HEAD).

---

## 1. Geometry measured directly from the compliant solid

Parsed `airframe/gripen_print_v24_r01compliant.stl` as a binary STL (47,952 triangles,
7 watertight shells; header `gripen R-01 compliant, scale 0.845758677`). This is **not**
the CFD `airframe.stl` and **not** the 1.596 m `gripen_print_v23_0850.stl`.

| quantity | measured | requirement |
|---|---|---|
| length | **1.349988 m** (x −0.675224 … +0.674764) | R-01 ≤ 1.35 m — **compliant** |
| span | **0.718855 m** (z ±0.359427) | R-02 ≤ 1.00 m — **compliant** |
| fuselage width | **0.171950 m** at x = −0.125 | — |
| fuselage height | **0.139308 m** at x = −0.125 | — |
| total surface area | **1.212910 m²** (all 7 shells) | — |
| 1.596 m body (`v23`) | length 1.5962 m, width 0.203135 m, height 0.1647 m, area **1.69565 m²** | — |

The compliant body is a uniform **0.845758677** scale of the 1.596 m body
(1.5962 × 0.845758677 = 1.3500; 0.20314 × 0.845758677 = 0.17181;
0.16474 × 0.845758677 = 0.13932). The 172 × 139 mm cross-section quoted in round 58 is
therefore the **compliant** body, and the **1.596 m body is 203.1 × 164.7 mm** — which is
why a 2 × 87.6 mm pair fits the old body but not the buildable one.

### Duct fit — two 87.6 mm ducts do **not** fit the buildable airframe

* The fuselage is a **sealed solid aft of x = −0.165**: slicing every 5 mm station finds
  no internal cavity. The only openings are two small forebody inlet mouths
  (x −0.250 … −0.165), each **0.034–0.038 m wide × 0.066–0.075 m tall** → inscribed
  diameter **≈ 35 mm**. No duct passage was ever modelled in this STL.
* The only measured cavity is on the 1.596 m body: 97.19 × 91.41 mm at x = 0.725 m
  (`diameter_audit.json`, 91.41 mm inscribed). Scaled by 0.845758677 that is
  82.2 × **77.3 mm** at x = 0.613 m — so reusing the existing exhaust station caps a
  duct at **77.3 mm**.
* If circular ducts are cut through the fuselage, the geometric caps are:
  * **two side-by-side: 2·D ≤ 0.171950 m → D ≤ 85.97 mm** (175.2 mm for two 87.6 mm is
    3.2 mm too wide → **does not fit**);
  * **single duct: D ≤ 0.139308 m** (height) if it stays inside the profile, or
    ≤ 0.171950 m (width) through the widest station.
* **Max installable pair: 2 × 85.97 mm.** Max single: 139.3 mm (height-limited; round 58's
  "170 mm fits" was width-only and exceeds the height — its own note says so).
* Two 87.6 mm ducts need 175.2 mm; **the compliant fuselage is 171.95 mm wide → no.**

## 2. Every 480 km/h drag candidate, traced to what it multiplies

q = 10888.89 Pa (480 km/h, ISA sea level). S_ref compliant = **0.252140 m²**;
S_ref model = **0.3523023095 m²** (the 1.596 m body's reference area).

| candidate | drag | what it actually is | admissible? |
|---|---|---|---|
| `airframe_coupling_auw` 480 row | **79.35 N** | q·0.3523023·CD 0.020685; CD0 from S_wet **1.5868 m²**; 1.596 m body | **NO** — S_wet exceeds the closed solid |
| `drag_buildup.py` compliant area | **44.64 N** | build-up on S_wet 0.8978 with **assumed** duct 9.16 N + induced 0.31 N | **NO** — omits the measured 20.36 N duct; own gate fails |
| `round44` wetted model, S = 0.8978 | **55.33 N** | D(S) = 34.9720·(S/0.8978) + 20.3625 | yes — lower bound |
| `round44` measured occlusion proxy, S = 0.9228 | **56.31 N** | same model at the measured proxy | **yes — ADJUDICATED DESIGN VALUE** |
| `airframe_characterisation` area scale | **56.58 N** | 79.10 N × (1.35/1.596)² | yes — upper bound, independent route |
| `round44` closed-solid ceiling, S = 1.2145 | **67.67 N** | all triangles incl. buried/overlapping faces | yes — stress-case ceiling only |
| `airframe_cfd_result` | **74.17 N** | OpenFOAM, y⁺ 71–3202, pressure 83 % | **NO** — labelled inadmissible |

Why 79.35 N is rejected on geometry alone: its CD0 = 0.02060 was built on
S_wet = 1.5868 m². That is **1.31×** the entire closed-solid triangle area of the
1.35 m compliant STL (1.21291 m²) and **0.936×** the 1.596 m STL's triangle area
(1.69565 m²) — i.e. it belongs to the 1.596 m body. External wetted area cannot exceed
the closed surface, and parasite drag is linear in it.

Why 44.64 N is rejected: it is q·S_compliant·(sum_comp 0.016143 + CD_i 0.000114), with the
component duct at ff 2.839 = **9.16 N**, so it drops **11.20 N** of measured duct drag
(20.3625 N, round 38 axisymmetric CFD). There is also no measured form-drag term
(`formdrag_audit.json`: `form_drag_trustworthy: false`; a BL-resolved mesh is ~371 M cells).
Its own first gate reports the decomposition at **−38.3 %** against the documented raw CD0.

### Adjudicated value and band

```
design  = 56.31 N   (S_wet 0.9228 m², round 44 measured occlusion proxy, 95 % 0.9097–0.9359)
band    = 55.34 – 56.88 N   (S_wet 0.8978 outer-skin proxy → 0.9376 CFD wall patch)
1.20×   = 66.40 – 68.26 N   (67.57 N on the design value)   ← NOT 95.22 N
CD0     = 0.020509 on S_ref 0.252140 m² ; Cf = 0.002728 at Re 1.470e7
```

The component build-up run in this script gives 55.84–57.40 N across the same wetted band
(+0.3–0.5 N above the linear model) — consistent within its apportionment assumptions.
Even the stress-case closed-solid ceiling (68.24 N; 1.20× = 81.89 N) is not the 95.22 N
the programme had been quoting.

## 3. Why `drag_buildup.py` exits 1

It is **self-consistent, not broken**. Round 40 fixed `WETTED_BUILDUP` from 1.5868 to
0.8978 m², but its two reconciliation gates still compare against the documented
CD0 0.02060 / 0.01873 that was built on the impossible 1.5868 m². Running it:

```
FAIL decomposition reconciles to the documented raw CD0 within 25 %   0.01155 vs 0.01873 raw (-38.3 %)
FAIL the two reference-area bases give the same parasitic DRAG (0.5 %)  drag ratio 0.5609 while CD ratio is 0.7836
PASS inside the documented 10 % allowance band
PASS every component's wetted fraction is positive
PASS the apportionment sums to the wetted area used
5 checks, 2 failed → VERDICT: FAIL, exit 1
```

* **Fail 1** is the component apportionment at the new wetted area: sum 0.01155 on the
  model area (0.01614 on the compliant area) cannot reproduce a CD0 whose wetted area was
  1.77× larger. The documented CD0 is stale, not the physics.
* **Fail 2** is the cancellation invariant comparing q·S_compliant·0.016143 against
  q·S_model·0.02060 — one side rebuilt, the other stale — giving
  (0.016143·0.25214)/(0.02060·0.3523023) = **0.5609**. It was true when both sides shared
  the 1.5868-area CD; it now fails by construction.

It still writes `drag_buildup.json` and prints the 44.64 N headline (which omits the
measured duct) before returning 1. The exit 1 is the **correct** signal that the
documentation must be reissued; it is not a defect in the physics and is not why the
envelope fails.

## 4. Consequence for the 2.7 kW / +20 % verdict

At 6 × 2700 W = 16 200 W electrical, η_motor 0.88, η_esc 0.97 → **13 828.3 W shaft**.
The absolute η = 1.0 ceiling is 103.71 N → D_allowed 86.43 N, so the requirement is not
power-limited at 56 N.

| arrangement | η = 0.85 | η = 0.88 | η = 0.90 | η = 0.92 | η = 0.95 |
|---|---|---|---|---|---|
| 2 × 87.6 mm (does not fit) | 77.93 N (+38 %) | 80.41 (+43 %) | 82.06 (+46 %) | 83.71 (+49 %) | 86.16 (+53 %) |
| **2 × 85.97 mm (max fitting pair)** | **77.65 N (+38 %)** | **80.12 (+42 %)** | **81.76 (+45 %)** | **83.39 (+48 %)** | **85.83 (+52 %)** |
| 1 × 139.3 mm (single) | 79.55 N (+41 %) | 82.13 (+46 %) | 83.83 (+49 %) | 85.54 (+52 %) | 88.00 (+56 %) |

Percentages are margin on 56.31 N; the +20 % requirement is 67.57 N. **The 2.7 kW design
closes the +20 % thrust requirement on the adjudicated drag basis with the largest pair
that physically fits.** Even on the closed-solid stress case (81.89 N needed) the 2 ×
87.6 mm pair clears at η = 0.90 by +0.2 % (82.06 N); the 2 × 85.97 mm pair does not.

**The old "FAIL, short 18 N" verdict (79.35 N drag, need 95.22 N, have 77.20 N) was an
artefact of applying the 1.596 m body's drag to the 1.35 m compliant aircraft.**

What still blocks the programme (unchanged by this round): thermal (ESC 156 °C vs 100 °C),
electrical (60 A/stage at 12S), control authority (servo 0.881 vs 0.732 N·m), the
inadmissible CFD / unstarted aeroelastic case, and the fact that the 2 × 87.6 mm pair must
be re-sized to 2 × 85.97 mm (or a single 139.3 mm duct, which is a different architecture).

## 5. Limits (stated, not hidden)

* No validated drag polar at 480 km/h: build-up + measured duct drag, not a CFD force.
  The single CFD (74.17 N) is inadmissible (y⁺ 71–3202; form drag needs ~371 M cells).
* 56.31 N inherits round 44's coarse-cylinder occlusion **proxy**, not exact ray-triangle
  occlusion; 95 % band 0.9097–0.9359 m² → 55.8–56.9 N.
* Duct drag 20.3625 N is axisymmetric CFD at ff 7.44 for two ducts; the installed
  installation differs.
* "other (gears, gaps, aerials)" 8 % apportionment at Q 1.20 and nacelle/throat ff 2.40
  are assumptions; lift-induced drag 0.31 N is included.
* Thrust is actuator-disk analytical (η 0.85–0.95 band); stage η is not validated.
* 79.35 N is correct only for the 1.596 m body; the compliant S_ref is 71.6 % of it, so
  the two are not interchangeable.

## 6. Provenance

| item | source |
|---|---|
| compliant geometry | `airframe/gripen_print_v24_r01compliant.stl`, parsed in this script |
| 1.596 m body geometry | `airframe/gripen_print_v23_0850.stl`, parsed here; `airframe.stl` area 1.214473 m² |
| measured duct drag | `round38_result.json` → `F_duct_measured_total_N` 20.3625127786 N |
| wetted-area model | `round44_wetted.json` (D(S) = 34.9720·(S/0.8978) + 20.3625; proxy 0.9228, 95 % 0.9097–0.9359) |
| 1.596 m drag | `airframe_coupling_auw.json` 480 row: 79.352497 N on 0.3523023 m², CD 0.020685 |
| 44.64 N | `drag_buildup.py` run: `drag_at_design_N_on_compliant_area` 44.635 N |
| 67.67 N / 55.33 N | `round44_wetted.json` candidates (closed solid, outer skin) |
| 74.17 N | `airframe_cfd_result.json` (admissible: inadmissible) |
| thrust model | actuator disk, same as `round58_design_revision.py`, validated against `closure_momentum` |
| duct cavity | `diameter_audit.json` (97.19 × 91.41 mm, max installable 91.41 mm on 1.596 m body) |

## 7. Test record

`test_round59_drag_basis.py` pins the adjudicated numbers and re-derives them independently
(q, round-44 drag model, actuator-disk thrust, 1.20× target) and re-measures the compliant
STL (length, span, fuselage width/height, closed-surface area) instead of trusting the
JSON's copy. It also proves it has teeth: 7 mutants on a TEMPORARY JSON copy, 7/7 caught.

```
python test_round59_drag_basis.py             -> GREEN (exit 0)
python test_round59_drag_basis.py --mutants   -> mutants caught: 7/7 (exit 0)
python test_round59_hardware_gates.py         -> GREEN, 41 checks (exit 0)
python test_round59_direction_trade.py        -> Ran 16 tests, OK (exit 0)
python -m pytest test_round59_drag_basis.py test_round59_direction_trade.py -q
                                              -> 17 passed (exit 0)
```

Green run recorded 2026-12-25 07:54 IST, after the last edit to `round59_drag_basis.py`
(07:28) and to this test file. Related checks re-run green in the same pass:
`round59_drag_basis.py` (8/8), `round59_hardware_gates.py`, `round59_direction_trade.py`
(18/18), `verify_swet.py`, `verify_round27.py`.

Note: `test_round59_hardware_gates.py` is a plain script (module-level `main()`), so pytest
does not collect it; it is run directly and exits 0 with 41 checks. `test_round59_direction_trade.py`
was being edited concurrently by the round-59 direction-trade owner during this pass and
passed 16/16 once that edit settled; it is not part of this round's drag-basis change.
