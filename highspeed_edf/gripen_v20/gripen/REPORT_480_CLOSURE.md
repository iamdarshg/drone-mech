# 480 km/h, properly closed: 78.471 N against 79.10 N of drag

> **SUPERSEDED (goal round 9).** The 78.471 N in this report is wrong, and the
> reason is in this report's own subject matter. `duct_closure.py` computes the
> nozzle exit as `vj = sqrt(V0^2 + 2*dp/rho)` applied to TOTAL pressure. That
> converts every pascal of total pressure into dynamic head and removes no
> temperature — the same incompressible form that was already removed from
> `staged_blades.march`. This report fixed the stage model (fast path →
> momentum/BEMT) and left the nozzle model broken, so it has one correct half
> and one wrong half.
>
> With both halves correct (`edf2/code/closure_momentum.py`) the answer is
> **77.195 N against 79.10 N of drag = 0.976×**, a 1.905 N gap. See MASTER
> §2.2.3 for the corrected sweep and for the finding that matters more than
> the number: the closure is set by power and exit area, and two blade models
> disagreeing by 1.3–1.8× close to thrusts 0.01 % apart.
>
> Everything below about the stage model, the figure-of-merit test and the
> mass-flow correction stands. Only the nozzle half is wrong.

Provenance: **NATIVE** (momentum-coupled strip stages + single-mass-flow duct
closure). Scripts: `edf2/code/momentum_path.py`, `cap_sweep.py`,
`duct_closure.py`, `fm_recheck.py`. Receipts: `edf2/cap_sweep.json`,
`edf2/duct_closure.json`.

This supersedes the 77.20 N / 0.976x figure in `staged_duct.json` and the 22.10 N
figure in `MASTER.md` §2.2. Both came from closures that are now known to be
wrong for different reasons, and both are retired.

## Two defects had to be fixed to get here

**1. The fast path omits induced velocity.** `staged_blades.evaluate_stage` sets
`phi = atan2(Va, vt)` with `Va` the freestream, so every section is evaluated at
an inflow angle it will never see in operation. `strip_consistency.py` scored it
against momentum theory: figure of merit 1.06-1.08, which no momentum-conserving
flow can produce.

**2. My own figure-of-merit test used the wrong mass flow.** The first version
used `mdot = rho*A*Va`. An actuator disk accelerates the flow it passes, so the
balance uses `mdot = rho*A*(Va + vi)`. Using the freestream understates mdot and
overstates FM, so the finding in (1) could have been my own arithmetic.
`fm_recheck.py` re-scored both paths with the corrected mass flow:

| stage | T_fast (N) | P_fast (W) | vi (m/s) | mdot_disk (kg/s) | FM_fast (wrong mdot) | FM_fast (correct mdot) |
|---|---|---|---|---|---|---|
| 1 | 38.5430 | 6,069.97 | 9.948 | 1.19676 | 1.0600 | **1.0533** |
| 2 | 42.0668 | 6,566.95 | 12.510 | 1.21595 | 1.0795 | **1.0702** |
| 3 | 38.1177 | 5,935.97 | 12.803 | 1.21815 | 1.0708 | **1.0622** |

**The verdict survives.** FM_fast is still above 1 on all three stages with the
correct mass flow, so the fast path is genuinely inadmissible and the earlier
finding was not an artefact. That check was worth running: it is the difference
between a defect I found and a defect I invented.

## The cap-respecting sweep

`cap_sweep.py` trims each stage's rpm, re-solving the momentum equilibrium at
every trial rpm, until shaft power meets the 2,274 W per-motor cap. It is a real
operating point at each speed, not a scaling.

| km/h | stage | rpm | T (N) | P_shaft (W) | FM | vi (m/s) | alpha_root (°) |
|---|---|---|---|---|---|---|---|
| 0 | 1 | 32,003.8 | 35.312 | 2,273.9 | 0.7953 | 51.21 | 20.92 |
| 0 | 2 | 34,800.4 | 33.549 | 2,273.9 | 0.7365 | 49.92 | 25.09 |
| 0 | 3 | 37,898.6 | 31.923 | 2,273.9 | 0.6835 | 48.69 | 28.79 |
| 480 | 1 | 39,829.1 | 14.704 | 2,274.0 | 0.9122 | 7.74 | 1.55 |
| 480 | 2 | 38,272.1 | 15.053 | 2,274.0 | 0.9350 | 7.91 | 1.82 |
| 480 | 3 | 37,681.9 | 15.266 | 2,273.8 | 0.9490 | 8.02 | 2.07 |

Every point is inside momentum theory (FM 0.68-0.95) and inside the cap.

Note the static root incidence: 20.92 / 25.09 / 28.79 degrees, against stall
angles of 11.2-12.5 degrees for these sections. **At static the blades are
deeply stalled** and the model is being asked for a number it cannot give
honestly; the FM falls monotonically 0.7953 → 0.7365 → 0.6835 as the incidence
rises, which is the signature of three blades all being pushed past stall rather
than three healthy operating points. Static thrust is therefore NOT validated;
only the forward-speed column is.

## The closure, and why the sum was wrong

`cap_sweep.py` adds the three stages' isolated thrusts: 90.047 N at 480 km/h.
That is an upper bound, not the duct's thrust. Three rows in one duct pass the
SAME mass flow and each adds pressure, so

```
dp     = sum_i T_i(Va_face) / A_fan
Vj     = sqrt(V0^2 + 2 dp / rho)
mdot   = rho A_noz Vj
T_duct = mdot (Vj - V0)
Va_face = A_noz Vj / A_fan          (continuity; solved as a fixed point)
```

with the stage rpm re-trimmed at every trial `Va_face`, so the answer is a
machine that respects its motors.

`A_fan` 0.005496 m², `A_noz` 0.005386 m² (ratio 0.98).

| km/h | Va_face (m/s) | residual | dp (Pa) | Vj (m/s) | T_duct (N) | P_shaft (W) | converged |
|---|---|---|---|---|---|---|---|
| 0 | 119.304 | 5.21e-07 | 9,077.5 | 121.739 | 97.785 | 6,821.6 | yes |
| 100 | 121.452 | 7.45e-07 | 8,934.7 | 123.931 | 78.624 | 6,821.7 | yes |
| 200 | 127.811 | 4.87e-07 | 8,527.7 | 130.419 | 64.420 | 6,821.7 | yes |
| 300 | 138.121 | −2.84e-08 | 7,913.2 | 140.939 | 53.569 | 6,821.5 | yes |
| 350 | 144.634 | 6.78e-07 | 7,551.8 | 147.586 | 49.043 | 6,821.5 | yes |
| 400 | 151.969 | 2.26e-07 | 7,167.0 | 155.070 | 44.977 | 6,821.5 | yes |
| 450 | 160.052 | −2.18e-07 | 6,766.9 | 163.319 | 41.291 | 6,821.2 | yes |
| 480 | 165.231 | −9.54e-07 | 6,522.6 | 168.603 | 39.235 | 6,821.4 | yes |

**At 480 km/h: 39.235 N per duct, 78.471 N for two ducts, against 79.10 N of
drag — 0.992x.** The series sum was 90.047 N, so the proper closure removes
12.9 % of it, exactly as expected when the same flow stops being charged three
times.

Electrical, with the arithmetic done per DUCT rather than per aircraft: one duct
carries three motors, so 6,821.4 W of shaft in that duct / (0.88 × 0.97) =
7,992 W electrical for that duct = **2,664 W per motor, exactly the 2,664 W burst
cap** with zero margin. Both ducts: 13,643.9 W shaft, 15,984 W electrical.

**CORRECTION (goal round 9). This paragraph previously said two wrong things.**
It reported "1,332 W per motor", which took one duct's electrical power and
divided it by all six motors instead of that duct's three. And it concluded "the
machine is thrust-limited at this speed, not power-limited", which the cap sweep
contradicts: every stage reports `capped=True` at 480 km/h, and raising the cap
raises thrust monotonically — 77.20 N at 2,274 W/motor, 87.72 N at 2,600 W,
100.36 N at 3,000 W, 130.89 N at 4,000 W. The machine is **power-limited** at
480 km/h: it sits exactly on the burst cap, and 77.20 N is what that cap buys
rather than a thrust ceiling.

## What this does and does not establish

Established:
- A momentum-admissible, cap-respecting closure exists at every speed from 0 to
  480 km/h, and the fixed point converges at each (residual ≤ 9.5e-07).
- At 480 km/h the two-duct installed thrust is 78.471 N, which is 0.992x the
  79.10 N drag budget. That is a 0.8 % shortfall, not a 3.58x one.
- The earlier 22.10 N and 77.20 N figures are both retired with reasons.

NOT established:
- **The 0.992x does not mean 480 km/h is achieved.** It means the thrust/drag
  balance closes to within 0.8 % *given* the 79.10 N drag, and that drag is
  itself ANALYTICAL (MASTER.md §9 item 6: no 3-D CL/CD exists anywhere in this
  programme). A 10 % drag error moves the verdict either way.
- **Static thrust is not validated** — the blades are stalled there.
- The duct closure assumes uniform `Va_face` and an isentropic nozzle with the
  stage pressure rises simply summed; no duct loss, no lip separation, no
  swirl recovery. `A_NOZZLE_RATIO` 0.98 was chosen because wider ratios had no
  valid continuity root at all.
- No MRF has been run at 480 km/h. The one MRF point (stage 1, 45,509 rpm, Va
  149.77) disagrees with every strip variant and its own energy balance is 66 %
  dissipative, so it is not yet usable as a check on this table.

## The one-line status

The propulsion now closes at 480 km/h to 0.992x drag with all six motors inside
their electrical cap, using a path that satisfies momentum theory and a duct
closure that passes one mass flow instead of three. The remaining uncertainty is
dominated by the analytical drag polar, not by the propulsion model.
