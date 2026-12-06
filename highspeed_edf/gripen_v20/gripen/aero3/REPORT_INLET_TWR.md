# REPORT_INLET_TWR — is the inlet area schedule reliable, and can a movable duct hit T/W targets?

Owner question (2026-12-05): *"make sure the inlet area variability is reliable"* and
*"another option to explore to hit the TWR targets is movable ducts similar to how the
F14 moved its wings but instead moved the duct into and out of the airstream based on
the speed regime we are at."*

Both are answerable with numbers the EDF study already produced. This report adds no new
physics; it audits what is there and does the arithmetic the report never did.

**Provenance.** Thrust is BEMT (`edf2/code/bemt.py`, annular momentum with Prandtl losses
and a 2-D section polar), imported unmodified. Drag is `perform.py`'s own level-flight
polar (S 0.483 m², CD0 0.030, AR 1.496). **No CFD exists for this airframe** — the aero3
volume mesh diverges and produced no CL/CD.

**Operating point discipline.** Every number below is at the **6S pack point,
40856.55 rpm** (Va 53.33 m/s, mdot 0.2783 kg/s, P_shaft 1968.06 W), which is what the
aircraft actually flies. Bench values (46000 rpm, Va 60.13, mdot 0.3138) appear only
where they are explicitly labelled, because `duct.py` computes its headline gain there.
An earlier draft of this report mixed the two and was wrong by 12 % throughout; the
verifier caught it.

Checks that licence the use of this model, against the project's own published numbers:

| check | model | project | error |
|---|---|---|---|
| rotor T at 6S | 23.737 N | 23.7121 N (`motor_results.json`) | +0.10 % |
| T_inst, bench, K=1.00 | 20.724 N | 20.7244 N (`duct_results.json`) | <0.001 % |
| T_inst, bench, K=0.55 | 24.969 N | 24.9694 N (`duct_results.json`) | <0.001 % |

---

## 1. The inlet area schedule is circular — and that answers "is it reliable"

`edf2/code/duct.py:75` computes the throat from the fan:

```python
a_throat_each = (A_FAN + vane_extra) / 2      # total entry = 1.00 or 1.30 Af
```

The "inlet area ratio 1.00 closed" quoted in `REPORT_EDF.md:216` is therefore **not a
measurement of the intake**. It is the fan annulus divided by two. The closed throat area
and the fan annulus are bit-identical to fifteen significant figures
(4259.693332984034896 mm² both). A ratio defined as 1.00 cannot be evidence that the
intake satisfies a "0.9–1.1" brief.

What *is* real:

- **The mechanism is well defined.** Closed throat 93.9 × 22.7 mm per side, open
  93.9 × 29.5 mm. Only the height moves, +6.8 mm (+29.96 %); the width is fixed at
  93.9 mm because it is the duct's own width. Four vanes at 55° give
  4 × 0.030 × 0.013 × sin 55° = **1277.9 mm²**, matching `vane_extra_mm2` 1277.877.
- **The mouth face does not quite multiply out.** 2 × 93.9 × 39.9 = 7493.22 mm², but the
  schedule quotes 7488.77 mm² — a 4.447 mm² (0.059 %) deficit unexplained anywhere.
  Almost certainly corner radii, but it is the dimension the schedule is anchored to.
- **Contraction is uniform and gentle**: −1.653 % over 560 mm, dA/dx a constant
  −0.1253 mm²/mm closed and −0.1629 open. Monotone, no diffuser, no separation risk.
- **Fan area has two definitions in one codebase.** `edf_common.A_EXPANDED` = π D²/4 =
  4790.6 mm² (full disk) but `bemt.py:160` uses `A_d = π(R² − r_hub²)` = 4259.7 mm²
  (annulus), ratio 1.1246. All A/A_fan ratios are annulus-based, so the ratios stand;
  only a raw "A_fan" figure depends on which one you read.

**Verdict.** The *variability* (22.7 → 29.5 mm, ×1.30) is mechanically sound and
reproducible. The *ratio against the fan* is defined rather than measured, so it carries
no independent information and should not be quoted as validating the 0.9–1.1 brief.
It is arithmetic dressed as a measurement.

## 2. Two further defects found while checking it

**(a) The diverter verdict tests the wrong thickness.** `duct_results.json:bl.verdict`
says `"diverter gap >= 3x laminar BL"` and passes 3.0 mm against 3 × 0.9148 = 2.744 mm.
But the same object carries `delta_turbulent = 2.8021 mm`, which is **1.07× the gap** —
the diverter sits inside its own boundary layer if the flow is turbulent. At
Re 245,329 over 90.6 mm it is turbulent. The verdict tests the case that cannot happen.

**(b) The "+20.5 %" is priced at the wrong operating point.** `duct.py:static_gain()`
calls `solve_rotor(..., blade.DESIGN["rpm"], ...)` and `blade.DESIGN["rpm"] = 46000.0`
— a bench voltage. Recomputed at both:

| operating point | T_inst closed | T_inst open | gain | T/W closed → open |
|---|---|---|---|---|
| bench 46000 rpm | 20.724 N | 24.969 N | +4.245 N (+20.48 %) | 0.714 → 0.861 |
| **6S pack 40856.6 rpm** | **16.316 N** | **19.655 N** | **+3.340 N (+20.47 %)** | **0.562 → 0.678** |

The percentage is identical (the loss term scales with T); the newton value is not, and
neither is the T/W it is added to. The repo also holds three different "bench" rpms:
`blade.DESIGN` 46000, `perform.py` 45800, `motor_results.json` 45800.

## 3. The report's own headline T/W is an uninstalled number

| quantity | thrust | T/W |
|---|---|---|
| rotor only — what `REPORT_EDF` calls "T/W 0.82" (mass 2.958 kg, W 29.008 N) | 23.712 N | 0.817 |
| installed, vanes closed, K=1.00 (6S) | 16.316 N | 0.562 |
| installed, vanes open, K=0.55 (6S) | 19.655 N | 0.678 |

One document gives 0.82 and 0.56 for the same aircraft because one has the inlet loss
switched on. Both come from `bemt.py:163`. Neither is 1.0.

## 4. The throat area is not the lever — the lip is

`bemt.py:160-163`:

```python
A_d = math.pi * (R * R - r_hub * r_hub)     # annulus
Va = mdot / (rho * A_valid)                 # set by the FAN
T_inst = T - duct_K * A_d * 0.5 * rho * Va * Va
```

**The throat area does not appear.** The loss is charged on the fan annulus with a
coefficient `K` that is *assumed* (0.55 open, 1.00 closed — the report says so: "Those
two coefficients are ESTIMATES"). Enlarging the inlet can therefore only help through
the `K` you assign it. Measured, from their BEMT at 6S:

| K | entry quality | T_inst | T/W | gain vs K=1.00 |
|---|---|---|---|---|
| 1.00 | sharp-edged (report's closed) | 16.316 N | 0.562 | — |
| 0.55 | report's "vanes open" | 19.655 N | 0.678 | +3.340 N |
| 0.30 | well rounded | 21.510 N | 0.742 | +5.195 N |
| 0.122 | the K reaching T/W 1.0 at bench rpm | 22.831 N | 0.787 | +6.516 N |
| 0.08 | bellmouth | 23.143 N | 0.798 | +6.827 N |
| 0.05 | ideal, lossless | 23.366 N | 0.805 | +7.050 N |

**Per 0.1 of K at 6S: 0.742 N = 4.5 % of installed thrust.** The 30 % area change buys
3.340 N (K 1.00→0.55); a proper lip buys **6.827 N** (K 1.00→0.08) at the *same* throat
area — **2.04× more, for no mechanism at all.** At low speed the highest-value change on
this aircraft is a rounded intake lip, not a moving one.

## 5. Claim A — "10 % more area is probably not enough": right, for a bigger reason

Correct, but the binding constraint is power, not area. T/W = 1.0 at V₀ means
T = W = 29.008 N, and `P_ideal = T(V₀ + vi)`:

| V₀ | km/h | vi | P_ideal | P_shaft | × 6S install | × 12S install |
|---|---|---|---|---|---|---|
| 0 | 0 | 52.72 | 1529 W | 2663 W | 1.35× | 0.64× |
| 27.78 | 100 | 40.63 | 1984 W | 3455 W | 1.76× | 0.83× |
| 55.56 | 200 | 31.81 | 2534 W | 4413 W | 2.24× | 1.06× |
| **69.44** | **250** | **28.41** | **2838.5 W** | **4942.4 W** | **2.51×** | **1.19×** |
| 97.22 | 350 | 23.10 | 3490 W | 6077 W | 3.09× | 1.46× |

T/W = 1.0 at 250 km/h needs **4942 W of shaft power — 2.51× the 6S installation — and
that is independent of the drag estimate** (it is set by W and the fan's own Vj). The
inlet can recover at most the **7.421 N** it currently loses (31.3 % of rotor thrust at
K = 1.00), against a **2974 W** deficit — the recovered thrust is worth well under a
third of what the power gap needs.

The ceiling is worse than that table suggests: the fan's own V_max at 6S is **159 km/h**
(`performance.json`). With drag set to zero and a perfect inlet, 8.5 s of full power —
the motor's thermal budget to 100 °C — buys **168.8 km/h** (vanes closed) or
**203.3 km/h** (vanes open). 250 km/h is outside the 6S envelope by thrust alone.

**A correction to my own first pass.** I originally integrated a ground roll through
`perform.py`'s polar and the trajectory came out pinned at rest, because that polar is
level-flight only (`Cl = W/qS`) and asks for Cl 392 at 0.5 m/s. `REPORT_EDF:311` warns
about this explicitly. The integration was invalid and is not used; the bound above
deliberately ignores drag, making it an upper bound.

## 6. Claim B — "a smaller duct to reach higher exhaust speed": wrong mechanism, right instinct

Raising exhaust velocity does not create thrust. For a required T at given V₀,
`P_ideal = T(V₀ + Vj)/2` rises linearly with Vj:

| case | T required | Vj | P_ideal | P_shaft |
|---|---|---|---|---|
| hold 250 km/h | 42.96 N | 100 m/s | 3640 W | 6337 W |
| hold 250 km/h | 42.96 N | 130 m/s | 4284 W | 7459 W |
| hold 250 km/h | 42.96 N | 160 m/s | 4928 W | 8581 W |

Higher Vj is chosen only when mass flow is *capped* — a choked throat, M→1. Not this
machine: at design the throat sits at **Mach 0.157**, and choking needs the inlet shrunk
to **0.157 A_fan** (668 mm²). Between 1.0 and 0.5, shrinking the inlet only raises entry
loss, i.e. removes thrust.

**But the instinct has a real basis: capture-area matching.** An inlet should pass the
streamtube the fan needs, `A_c = mdot/(ρV₀)` (mdot 0.2783 kg/s at 6S):

| km/h | A_c | A_c/A_fan | A_in/A_c at 1.00 A_fan | spill area |
|---|---|---|---|---|
| 50 | 16 357 mm² | 3.840 | 0.26 | −12 097 mm² |
| 200 | 4 089 mm² | 0.960 | 1.04 | +170 mm² |
| 250 | 3 271 mm² | 0.768 | 1.30 | +988 mm² |
| 350 | 2 337 mm² | **0.549** | **1.82** | **+1 923 mm²** |

At 350 km/h a fixed 1.00 A_fan mouth is **1.82× oversized** and spills; at 50 km/h it is
3.84× too *small*, which is precisely why the vanes exist. **One fixed area cannot serve
both ends** — that is the sound engineering case for variable geometry, and it is a drag
argument, not a thrust argument. Recoverable spillage drag at 350 km/h: **3.34 / 5.01 /
6.68 N** at loss factors 0.30 / 0.45 / 0.60, i.e. **4.0 / 6.0 / 8.0 %** of the 84.0 N
total.

## 7. What movable geometry is worth, per regime

| regime | mechanism | effect | mass | net |
|---|---|---|---|---|
| low speed (0–150 km/h) | vanes open, K 1.00→0.55 | **+3.34 N thrust** | 45 g | +2.90 N, T/W 0.562→0.667 |
| low speed | translating lip, K 1.00→0.08 | **+6.83 N thrust** | 60 g | +6.24 N, T/W 0.562→0.782 |
| high speed (300–350 km/h) | smaller mouth, capture matched | **3.3–6.7 N drag** removed | 160 g | +5.26 N, T/W 0.562→0.757 |

Every mechanism is net-positive in thrust-minus-weight even after paying for its own
actuation mass. The idea is sound. It cannot cross 1.0, because at 6S **even a lossless
inlet reaches only T/W 0.805** — the rotor cannot make 29 N at 25.2 V, whatever the
intake does.

## 8. Where the deficit actually is

Not in the duct. In order of leverage:

1. **Voltage / rotor.** T/W 1.0 at rest is unreachable at 6S at any K (max 0.805). At
   bench rpm a bellmouth entry does it (1.023). The report's own answer — "the airframe
   has to lose 900 g or the fan has to spin at 12S" — is the right one. Even at 250 km/h
   the 6S fan's maximum possible T/W is **0.461**, for any drag.
2. **The lip.** +6.83 N for no mechanism, 2.04× the entire area change.
3. **Mass.** 900 g to shed; at 60.1 N/m² wing loading this airframe is carrying a wing
   that wants to fly at 62 km/h while being asked for 250. At 250 km/h it needs Cl 0.0203,
   16.5× below best-L/D, and L/D is **0.68** against 5.60 at best.
4. **Movable duct.** Real, worth 3–7 N, and the right answer to the *spillage* problem —
   just not to the T/W problem.

## 9. What would make this trustworthy

- **Measure CD0.** The 250 km/h verdict scales with it: 6S can hold 250 km/h only if
  **CD0 < 0.0093**, well below anything plausible for a printed airframe, so the verdict
  is robust — but every newton quoted above inherits the 0.030 estimate.
- **Measure K, or CFD the duct.** Everything in §4 is linear in an assumed constant; the
  2.04× lip advantage is a claim about *which* K you can reach, not about the arithmetic.
- **Run the report's own 10-minute bench test** (static with vanes open, expect +4.25 N at
  bench rpm / **+3.34 N at pack voltage**). Cheapest way to falsify K=0.55, and it must be
  done at pack voltage or it validates the wrong operating point.

## Files

| file | what it does |
|---|---|
| `inlet-area-audit.py` | recomputes every area in the schedule from its own dimensions; proves the closed throat is bit-identical to the fan annulus |
| `inlet-twr-test.py` | T/W bookkeeping, the power table, the Vj/energy identity, capture-area matching, mass cost |
| `cd0-sensitivity.py` | which conclusions survive a different CD0 and which do not |
| `bemt-operating-point.py` | reruns the project's BEMT at both operating points over a K sweep |
| `report-numbers.py` | single source for every number above, at the 6S point |
| `verify-inlet-report.py` | re-derives every table from source data and fails on mismatch |
