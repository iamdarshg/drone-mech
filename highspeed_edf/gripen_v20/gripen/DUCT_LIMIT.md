# The duct cannot reach 480 km/h at the design point — and the reason is fixable

Written 2026-12-08, after the first *admissible* solver result in the programme.
Every number re-derived from disk. This supersedes the R-03 discussion in
`IDEAL_AIRFRAME.md` §6, which was based on the fast blade-element path.

---

## 1. What the first trustworthy CFD answer says

The long-duct MRF case (`/root/aero/mrf2_longduct`, 179,888 cells, 400 iterations,
1 D of room each side of the blade row) passes `mrf_result_gate.py` 7/7:

| check | value |
|---|---|
| force converged on the force, not a residual | spread **1.0e-07 N** over the last 10 |
| final global continuity error | **2.9e-07 kg/s** |
| cumulative continuity stopped drifting | moved 4.0e-06 over the last 25 steps |
| load is pressure-dominated (a fan's, not a box) | **97.6 %** of \|Fz\| |
| momentum theory satisfied | **FM 0.7242** (≤ 1 required) |
| CFD vs momentum-path BEMT | **6.4 %** apart |
| the fast path is the outlier | 38.475 vs 9.347 N = **4.1×** |

    CFD  Fz  9.3471 N   (pressure 9.1221, viscous 0.2251)
    BEMT T   9.9892 N   (Q 0.4183 N·m = 1993 W shaft)

**This is the first time a solver number passes the momentum test** in this
programme. Every earlier "answer" failed it: the compressible case gave 0.20 N of
98 %-viscous force with mass balance drifting −5,285 kg/s, and the strip sweep had
FM 2.664 static / 1.029 at 480 km/h.

## 2. The consequence: the fast path was optimistic by 4×

At the *actual 480 km/h design point* (per-stage rpm and rotor-plane velocity from
`staged_duct.json`, each stage using its own density from the duct march):

| stage | rpm | Va local | rho | T_fast | T_BEMT | ratio | FM_BEMT |
|---|---|---|---|---|---|---|---|
| 1 | 46 304 | 168.69 | 1.1934 | 11.700 | 1.521 | 7.69 | 0.605 |
| 2 | 43 066 | 165.28 | 1.2180 | 12.561 | 2.969 | 4.23 | 0.706 |
| 3 | 40 994 | 162.01 | 1.2427 | 13.150 | 4.870 | 2.70 | 0.768 |
| **duct** | | | | **37.41** | **9.36** | **4.00** | |

Two ducts: fast **74.82 N**, momentum **18.72 N**. Needed at the 1.350 m body:
**56.58 N**. So the momentum path gives **0.331×** — a factor-of-three shortfall,
not the 1.364× surplus the fast path claimed.

The ratio is not a bug: the fast path never solves induced velocity, so it keeps
believing in a force the flow cannot supply. Its FM_excess was already 7.69 at
stage 1.

## 3. WHY the shortfall exists — and it is a design error, not a physics wall

Stage 1 thrust against rotor-plane velocity, momentum path, 45 500 rpm:

| Va m/s | 100 | 120 | 140 | 149.8 | 160 | 165 | 170 | 175 | 180 | 190 |
|---|---|---|---|---|---|---|---|---|---|---|
| T N | 29.57 | 22.65 | 14.47 | 9.99 | 4.61 | 1.92 | 0.56 | 0.11 | 0.01 | 0.00 |

Thrust falls smoothly to zero as Va approaches the speed at which the blade is
doing nothing. At a fixed pitch β the incidence falls with Va, so **each stage
flies near its own thrust cutoff.** The design point puts stage 1 at
**Va = 168.69 m/s**, which is 91 % of the way from 149.77 to cutoff. Advance ratio
J = Va/(nD) = **2.495**, and a three-stage fixed-pitch stack series-tuned this way
will always sit there.

**And the duct makes it worse.** The current duct *accelerates* the flow:
freestream 133.3 m/s (480 km/h) becomes **168.69 m/s** at the rotor plane by area
contraction. That is precisely backwards. Momentum theory says duct thrust is

    T = 2 ρ A Va · vi ,   P = T (Va + vi)

so thrust at fixed power **falls** as Va rises. Measured over the annulus
A = 0.00550 m², P = 3 × 2274 W = 6 822 W:

| Va m/s | 60 | 100 | 133.3 | 150 | 168.7 | 200 |
|---|---|---|---|---|---|---|
| T per duct N | 53.32 | 49.49 | 43.16 | 40.03 | **36.80** | 32.14 |

The optimum is near **Va ≈ 60 m/s**, and the design is running at nearly **three
times** that. A duct that *diffuses* (slows the flow) to the rotor plane gets more
thrust from the same power; a duct that contracts into the fan gives away a third
of it.

## 4. What is attainable, honestly stated

Within the per-stage shaft cap of 2 274 W, the best single stage can do at
Va = 168.69 is **9.94 N** at 50 354 rpm — so pitch/rpm optimisation alone neither
saves nor damns it; the cap binds either way.

The duct-level momentum bound is what matters, and it says two ducts at
Va = 168.69 give **73.60 N** against the **56.58 N** needed — **1.30×**. So the
duct *can* reach 480 km/h in momentum terms, but only if the fan actually extracts
that much work from the flow. The BEMT stage model predicts only 18.72 N total,
because at J = 2.495 the blades are near cutoff and cannot absorb 6 822 W.

**The two models disagree about whether the blades can do the job, and the gap is
the pitch schedule.** That is the concrete technical problem to solve, and it is
solvable by design: reduce J (more rpm, or less axial contraction) and raise β to
suit, so the blades work at useful incidence instead of near cutoff.

## 5. What to change

1. **Reverse the duct contraction into a diffusion.** Target rotor-plane
   Va ≈ 60–110 m/s at 480 km/h rather than 168.69. This is a duct-area change and
   is the single largest available gain: momentum thrust at Va = 100 is
   **49.49 N/duct** versus **36.80** at 168.69, a **+34 %** for the same power.
2. **Re-design the pitch schedule for the resulting J.** J ≈ 2.5 is the disease;
   aim for J ≈ 1.0–1.4, which the rpm sweep shows is where thrust and power both
   behave (J = 1.359 at 85 000 rpm, tip Mach 1.137 — so rpm alone is not the
   answer, tip Mach binds).
3. **Fix the tip clearance.** `D_DUCT − D_ROTOR = 92.0 − 87.6 = 4.4 mm` across the
   diameter, i.e. 2.2 mm per side = **10 % of the 21.9 mm tip chord**, against the
   1–2 % a printed EDF should run. `of-mrf.sh` already carries 1.2 mm (5.5 %) as a
   partial fix from an earlier round; it should come down further.
4. Only after 1–3, re-run the duct CFD and re-derive R-03.

## 6. Honest limits of what is claimed here

- The CFD is **one stage**, at one operating point (45 500 rpm, Va 149.77, ρ 1.225).
  The three-stage duct at 480 km/h is **not solved**. The per-stage BEMT numbers at
  the design point are *predictions*, corroborated at one point to 6.4 %.
- The duct momentum bound assumes all 6 822 W reaches the flow as useful work. Real
  duct loss, tip leakage (10 % of chord) and stage-interference losses are **not**
  in it, so 73.60 N is an **upper bound**.
- The 4.00 duct-level fast/BEMT ratio is a stage-model result, not something the
  CFD has verified at the design point.
- Nothing here invalidates the R-01/R-02 sizing work: drag at the 1.350 m body is
  still **56.58 N**, and that number depends only on geometry.