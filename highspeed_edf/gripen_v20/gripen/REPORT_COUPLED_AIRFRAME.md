# The airframe is coupled to the power unit — and the fin was the thing to worry about

*Goal round 9. Provenance labels throughout: NATIVE = computed here by a model in
this repo; PROPAGATED = carried from a source quoted beside it; ASSUMED = chosen,
with the reason; BOUND = an upper or lower limit, not an estimate.*

---

## 1. What the coupling now does

`edf2/code/airframe_coupling.py` closes the loop between the structure and the
propulsion, in both directions that this level of model can support:

| direction | mechanism | status |
|---|---|---|
| aero → structure | VLM strip load applied to a 3-node-per-station beam | NATIVE |
| structure → aero | twist changes local incidence, which changes lift | NATIVE (`aeroelastic_loop.py`) |
| propulsion → drag | duct closure thrust against the build-up drag | NATIVE |
| propulsion → structure | motor/ESC/pack heat, and the fan-flow rise it causes | NATIVE (`thermal_network.py`) |
| temperature → structure | E and G derated, which moves V_flutter | NATIVE |

What it does **not** do, stated so nobody reads more into it: no FEM (one beam per
component, no wing-body-canard interaction, no fuselage flexibility, no
body-freedom flutter), no 3-D CFD (strip/VLM, so separation, tip vortices and
duct-airframe interference are outside), steady aero for trim with unsteady strip
theory for flutter (a linear result, not a limit-cycle amplitude), and the thermal
resistances are ASSUMED — so the burst *times* are bounds while the *ordering* of
which node binds is the result.

## 2. The number that changed everything

The structural summary quotes `flutter_ratio` = 1.9657 for the fin. That ratio is
`V_flutter / 75.0 m/s`, where 75 is a `VMAX_REF` constant in the reference script
— **not** the aircraft's design speed. Measured against the actual 480 km/h design
point:

| component | V_flutter @ 25 °C | margin vs 133.33 m/s | V_flutter @ 26.66 °C | margin hot | ratio vs the 75 m/s constant |
|---|---|---|---|---|---|
| wing | 192.638 m/s | **1.4448** | 190.575 | 1.4293 | 2.5685 |
| canard | 393.089 m/s | **2.9482** | 388.880 | 2.9166 | 5.2412 |
| fin | 147.424 m/s | **1.1057** | 145.845 | **1.0938** | 1.9657 |

So the fin is not "comfortably clear with a 1.97 ratio". It has **10.6 % of speed
margin at 25 °C**, and the margin is *falling* as the structure warms. Solved for
the crossing: the fin's flutter speed equals the 480 km/h design speed at
**39.16 °C** structure temperature. The wing and canard are still clear at 120 °C.

**This is the strongest statement in this report and it is uncomfortable: the fin
is the component that limits the design point, and a warm day plus a long climb
close a 10 % margin.** Nothing here proves an actual flutter event — the model is
linear strip theory on an unswept surface with an assumed E — but it identifies
where the margin is being spent, which is what a margin is for.

## 3. Two-way aeroelastic relief is real and bounded

`aeroelastic_loop.py` iterates twist ↔ incidence ↔ lift to a fixed point. It
converges everywhere (worst 12 passes), and the converged state satisfies
`q = q_rigid + qdyn·c·(dCL/dα)·φ` to 5.1e-08 of the rigid load — measured against
the load the loop actually applied, so an accumulated (double-counted) update
cannot look converged.

| component | lift ratio, 15 m/s → 133 m/s | tip twist range | tip deflection | iterations | reason |
|---|---|---|---|---|---|
| wing | 0.99887 → **0.91719** | −0.02034 → −0.02539 deg | 0.118 → 0.147 mm | 9 | largest chord, most bending, but twist dominated by the outboard section |
| canard | 0.99972 → **0.97865** | −0.01008 → −0.01305 deg | 0.0198 → 0.0257 mm | 7 | stiff and short, so almost no relief |
| fin | 0.99809 → **0.87119** | −0.03597 → −0.03898 deg | 0.120 → 0.127 mm | 12 | least stiff per unit chord, so most twist per Newton |

Fixed-point residuals of the 133 m/s rows: wing 4.09e-08, canard 5.10e-08, fin
3.15e-08. `edf2/code/relief_table.json` holds the same numbers straight out of
`sweep()`, so the table above is a copy of the model rather than a retyping.

**A discretisation limit that shows up in figure (a).** The VLM table has cases
only at 40, 60, 85 and 134 m/s, and `trim_solve` picks the case nearest the
requested speed. Above about 110 m/s the loop therefore reuses the 134 m/s case,
so the fin reads 0.87119 at both 110 and 133.3 m/s and the sweep is
piecewise-constant rather than smooth. The end points are unaffected — 133.3 m/s
genuinely is the 134 m/s case — but the shape of the curve between 396 and
480 km/h is a step, not a slope. Adding intermediate VLM speeds would fix it and
has not been done.

Every twist is nose-down, which is what an elastic axis aft of the aerodynamic
centre must produce. Washout, not amplification — the sign is a physical check,
not a preference.

## 4. Thermal: the motor binds, not the pack

`thermal_network.py` couples four nodes (winding → stator → duct air, ESC plate →
duct air, pack → ambient). At the burst point:

- binding node **winding**, 11.64 s to its 155 °C limit
- ESC steady state 144.56 °C, above its 100 °C limit and therefore withheld along
  with the winding, stator and pack steady states
- structure temperature at the design point **26.66 °C**, because the fan flow is
  enormous next to the losses: 6 motors plus ESCs through ~1.11 kg/s is a rise of
  about 2 K over ambient

The load-bearing result needs no assumed resistance: the pack cannot reach 60 °C
sooner than `m·c·ΔT/Q` = 2.479 kg × 1000 J/(kg·K) × 35 K / 2,381 W = **36.4 s**
even with zero cooling, which is three times the motor's limit. **The motor binds
before the battery**, and that ordering does not depend on any thermal resistance
I chose.

## 5. Thrust: 480 km/h is short, and the blades are not the lever

On the closure with both halves correct (`closure_momentum.py`: momentum stage
model, compressible isentropic nozzle), 480 km/h gives **38.598 N per duct,
77.195 N total** against 79.10 N of drag — **short by 1.905 N (0.976×)**.

The decisive finding is why chasing that gap with aerodynamics is the wrong move:
two stage models that disagree by 1.33–1.82× at the same rpm close to thrusts
**0.01 % apart** (38.601 vs 38.598 N). `T = mdot(Vj − V0)` with
`mdot = ρ·A_noz·Vj` gives `T ∝ √Δp`, so the answer is set by shaft power and exit
area. An ideal actuator disk on the same 6,822 W through the same exit area, with
**no blade model at all**, predicts 88.089 N. Power or nozzle area closes this
gap; blade shape does not.

## 6. Load cases, and a gate that was testing the wrong code path

At 480 km/h the wing root bending moment runs 1.278 N·m at 1 g to **11.120 N·m
at 9 g**. That ratio is **8.698**, not 9.000, and the shortfall is a real
property rather than an arithmetic slip: `trim_solve` picks the VLM case whose
own load factor is closest to the one requested, which at n=9 is the n=6 case,
and that case carries 4.7 % more load per unit span at the root (ratio 1.0471 at
r = 0.104 m, falling to 0.9989 outboard) than a rescaled n=1 case does.

The gate used to miss exactly this. It built its own n=9 load by rescaling the
n=1 strips and so read 11.505 N·m while the shipped path returned 11.120 N·m —
two numbers for "the 9 g case", 3.5 % apart, with the gate checking the one
nobody ships. `trim_solve` now records the span load it was actually handed
(`stations_m`, `span_load_N_per_m`, `vlm_case`), and the gate integrates *that*
and compares against the FE reaction: 11.120 vs 11.121 N·m, relative agreement
1.27e-04. Nine g also drives 1.45 mm of tip deflection against 0.17 mm at 1 g.

## 7. Gates

| gate | result |
|---|---|
| `airframe_coupling_test.py` | **8/8** — including 0.00e+00 reproduction of the reference flutter table at 25 °C through the *shipped* path |
| `aeroelastic_loop_test.py` | **7/7** — fixed-point residual 5.1e-08, relaxation-independent to 1e-09 |
| `beam_model_test.py` | **19/19** — all 0.00e+00 on six flutter/divergence figures |
| `thermal_network.py` self-test | 10/10, including a collapsed-network check against the old single-node model at 2.56e-08 |
| `verify_coupled_report.py` | **47/47** ? re-derives every figure above from the models, reads no report text, and also grades the MASTER.md ?6.3 table |
| `redtest_master_table.py` | 3 mutants (fin ratio back to the 75 m/s value, wing ratio fabricated, 39.16 ?C moved) ? **all caught**, file restored byte-identical |
| `stage_geometry.py` | 35/35, all five solids watertight |
| `cam_blade.py` | 0 gouges, contact 1.00, pair coverage 0.9672–0.9726 |
| `mold_cavity.py` | enclosure 0.9980/0.9988/1.0000, holdout 0.9968/0.9984/0.9996, interference 0.000000 mm³ |

## 8. What is still missing, precisely

1. **No 3-D CL/CD.** The drag the whole 480 km/h verdict rests on is a build-up
   (CD0 0.0206 from a 1.5868 m² wetted area) cross-checked against a skin-friction
   floor, not a solution. A 2.4 % error in it flips the verdict. The airframe
   mesh exists (`aero4/aero_volume.msh`, Gmsh 4.1: 106,757 nodes, 307,169
   tetrahedra, 200,728 boundary triangles, `fluid` and `aircraft` physical
   groups) but its own audit records **`checkMesh: Failed 5 mesh checks`** — max
   skewness 6.611 with 283 highly skew faces, 26,574 faces with interpolation
   weight below 0.05, 205 faces with volume ratio under 0.01, 2 high-aspect
   cells — and the first solver attempts on that mesh diverged. One converged
   MRF run exists, but for a single rotor, not the airframe.
2. **No MRF at 480 km/h.** The one converged run is at the static point, and its
   torque disagreed with the strip model by 5.06× — unresolved, and the reason
   the strip model's *absolute* thrust is labelled UNVERIFIED.
3. **The fin margin needs a real check.** 1.094 warm is too thin to fly on the
   strength of strip theory with an assumed E. Either the fin needs structure, or
   the design speed needs to come down, or a proper unsteady CFD+FE run needs to
   confirm it. This is now the top open item on the airframe.
4. **Static thrust is unvalidated.** Root incidence 20.9/25.1/28.8° against 11.2–
   12.5° stall angles means the model is extrapolating past its own polar.
5. **Body-freedom flutter is not modelled at all**, and the ducts are large masses
   on short pylons — a classic source of it.
