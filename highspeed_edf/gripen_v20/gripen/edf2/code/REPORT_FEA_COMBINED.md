# Combined-load FEA of the stage-1 EDF blade

**What this is.** The first finite-element solve in this programme that applies all
available loads *simultaneously* and reports a stress against a named allowable. Every
number below is either a solver output on real geometry, or explicitly labelled as an
assumption or as absent.

**Basis of the report.** Executed runs: CalculiX 2.21 and gmsh 4.12.1 in WSL
`Ubuntu24.04`, on the programme's own `edf2/geometry/stage1_blade.stl`. Not inferred
from documentation, not extrapolated.

---

## 1. What was actually solved

A tetrahedral solid of the real stage-1 blade, with five loads in **one** static step:

| # | Load | Value | Provenance |
|---|------|-------|------------|
| 1 | Centrifugal | 45,500 rpm about the rotor axis | `blade_root_stress.json` (`rpm`) |
| 2 | Gravity | 9.80665 m/s² | standard |
| 3 | Aerodynamic | 25.0 N axial (stage thrust / 8 blades) | `thermal_network.json` thrust |
| 4 | Thermal | 20 °C → 29.6 °C with α = 2e-6 /K | 9.6 K = V²/2c_p at 500 km/h |
| 5 | Actuation | **NOT APPLIED — no number exists** | `hinge_moments: null` in `vlm_loads_auw.json` |

Mesh: 1568 nodes, 4530 tetrahedra, 170 root nodes fixed. Material was set to CFRP
(E = 55 GPa, ν = 0.30, ρ = 1550 kg/m³) — **all assumed**, because the mould receipt
records no material and no layup anywhere in the repository.

## 2. The peak stress is a singularity, and this is proved

A single solve returns **peak von Mises 1630.8 MPa**, which against a 350 MPa
allowable would be a safety factor of **0.21** — an apparent catastrophic failure.

That number must not be quoted, and three independent measurements say why.

**(a) The peak diverges under refinement while p99 is stable.**

| mesh (subdivision) | tetrahedra | peak | p99 | p95 | median |
|---|---|---|---|---|---|
| 1× | 4,527 | 1528.7 MPa | 160.2 MPa | 77.4 MPa | 10.7 MPa |
| 4× | 20,378 | **2220.4 MPa** | **149.9 MPa** | 90.9 MPa | 12.9 MPa |

The peak **rose 45 %** when the mesh was refined, while the 99th percentile stayed
flat (160.2 → 149.9 MPa, −6 %). A quantity that diverges under refinement while a
robust percentile converges has no converged elastic value.

**(b) The peak migrates toward the root corner as the mesh is refined.** Its distance
from the blade root plane falls from **3.363 mm to 1.347 mm** (span fraction 0.104 →
0.042). A genuine stress raiser stays put; a singular point makes the peak chase it,
which is exactly what is observed.

**(c) The over-stress is confined to a handful of elements.** Only **0.6 %** (1×) and
**0.4 %** (4×) of elements exceed 350 MPa, and excluding the top 1 % of elements by
stress that becomes **0.0 %** at both levels. The material as a whole is not over
stressed; a few elements at the corner are.

The corner is the blade/hub junction, which the programme's own
`blade_root_stress.json` already flags: *"blade surface meets the hub cylinder at a
sharp re-entrant corner: a SINGULAR st…"*.

So the two honest numbers are:

* **peak (not a design stress):** 1529–2220 MPa, still climbing with refinement, and
  migrating into the corner.
* **p99 (the stress the material sees):** ≈ **150–160 MPa**, stable across a 4.5×
  mesh refinement, with 0.0 % of elements over the allowable outside the top 1 %.

Against the low-end CFRP woven allowable of 350 MPa, the p99 band gives
**SF = 2.19–2.33** (2.19 from the coarser mesh's 160.2 MPa, 2.33 from the finer mesh's
149.9 MPa). Against the high end (550 MPa), **SF = 3.44–3.67**. The requirement was
1.5. On the converged statistic the blade **passes**; on the divergent peak it appears
to exceed the allowable by **4.4×–6.3×** (1528.7/350 and 2220.4/350).

## 3. Two controls that make the above trustworthy

**Body loads are genuinely applied (not silently absent).** Re-running with density
scaled to 1e-9 removes the centrifugal and gravity inertial terms and leaves the
aerodynamic and thermal terms. Mean |Sxx| falls from 20.75 MPa to 2.23 MPa — so body
forces account for **89.2 %** of the stress. A run that reported "all loads applied"
while actually applying none would not show this drop.

**Non-zero thermal term.** The initial condition is 20 °C and the applied temperature
29.6 °C. Setting both to the same value would make the thermal contribution identically
zero while still appearing in the load list.

## 4. Pipeline certification (why these stresses are interpretable at all)

Before any blade number could be trusted, the centrifugal pipeline was proved against
a bar with an exact closed form (ρ·ω²·L²/2 = 39.250 MPa, total force 981.25 N):

| check | measured | expected | ratio |
|---|---|---|---|
| mean root Sxx | 39.159 MPa | 39.250 MPa | **0.9977** |
| Σ reaction force | −978.98 N | 981.25 N | **−0.9977** |
| ω²/4 response | 244.74 N | 0.2500 of full | **0.2500** |

Two independent quantities agreeing to 0.23 % is the certification. Three of my own
defects were found and fixed on the way, each having first produced a confident wrong
answer:

1. **`*EL FILE` writes stress to the `.frd`, not the `.dat`.** A 0-byte `.dat` parsed
   to "0.000 MPa", which reads as a converged zero-stress result. `*EL PRINT` is
   required.
2. **Max-over-integration-points is the wrong extractor.** It inflated the bar root by
   2.02× (79.06 vs 39.16 MPa). The mean over an element's integration points is the
   membrane value the closed form describes.
3. **A mesh that does not change proves nothing.** My first refinement varied a gmsh
   size parameter three times and got 1568 nodes / 4530 tets / an identical 1630.8 MPa
   at every setting, and I briefly reported "no divergence, therefore a real stress
   concentration". The three meshes were topologically identical because gmsh honoured
   the merged discrete surface as a hard constraint. That verdict is **withdrawn** and
   replaced by STL midpoint subdivision, which genuinely produces 4527 → 20378 tets.

## 5. Tool facts that cost runs (all measured)

* gmsh merging an STL into a `.geo` and calling `Mesh 3` writes **3128 triangles and
  ZERO tetrahedra, exiting 0**. The explicit form `Surface Loop(1) = Surface{:};
  Volume(1) = {1};` is required.
* CalculiX rejects more than **16 entries on one line** (`ERROR in splitline`), so node
  sets must be emitted in 16-wide chunks. Long joined lists killed the first blade run
  after a clean mesh.
* `/tmp` does not reliably survive between `wsl -- bash -lc` invocations on this host;
  all work lives on the project drive.
* PowerShell mangles `$VAR`, `$(...)` and nested quotes through `wsl.exe`; every job is
  launched from a script file on the Windows side.

## 6. What is NOT done, stated plainly

* **Actuation is absent, not zero.** The hinge moments are `null` in the load data with
  the reason that the source values were at a different design deflection and rescaling
  them would be an unverified claim. So the "all loads" case is four of five.
* **Motor-to-hub conduction is absent.** `thermal_network.json` has nodes for
  winding / stator / ESC / pack only — no blade, hub or airframe node exists, so the
  heat path from the motor into the composite cannot be included without inventing it.
* **Material properties are assumed.** No layup, no fibre volume fraction, no measured
  modulus or strength. The SF is quoted against a published band, low end used.
* **The corner needs a fillet.** The singularity is not a numerical artefact to be
  smoothed away; it is a real geometric stress raiser that a linear-elastic model
  cannot resolve. A fillet radius is the design fix, and the programme's
  `min_fillet_mm_for_sf` is still `null`.
* **This is not a fatigue, buckling, or modal analysis.** One static combined case.
* **The 16× refinement level had not finished at the time of writing**; the conclusion
  rests on the 1× and 4× pair, which already shows the divergence.

## 7. Files

| file | what |
|---|---|
| `code/fea_certify.py` | proves the CENTRIF card + extraction against a closed form |
| `code/fea_blade_5loads.py` | the five-load solve + mass-free control |
| `code/fea_refine2.py` | STL-subdivision refinement study |
| `code/fea_probe.py`, `fea_order_probe.py`, `fea_rf_probe.py`, `fea_bar_diag.py` | the diagnostic chain that established the ordering |
| `code/combined_load_case.py` | closed-form combination of the five terms (hand model, for cross-check) |
| `fea/cert/cert.json` | certification numbers |
| `fea/blade5/blade5.json` | five-load result + control |
| `fea/refine2/refine2.json`, `partial.json` | refinement statistics |