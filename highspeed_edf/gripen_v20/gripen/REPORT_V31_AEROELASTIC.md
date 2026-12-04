# v31 - the aileron cannot fly at 360 km/h, and the horn cannot be bonded to the skin

Provenance: **analytical from measured inputs**, no FEA, no unsteady aerodynamics, no tunnel or flight
data. Every input is measured on this host and named. Two things are deliberately **not** computed and
the reasons are in the text.

## 1. Torsional divergence, bounded both ways

Measured: aileron span 1.407 m, mean chord 0.564 m, printed wall **0.877 mm**, PLA G 1.3 GPa, hinge
moment 5.0102 kg.cm at 15 deg / 360 km/h (x1.5 = 7.5153 kg.cm requirement).

The surface is driven at **one spanwise station** (the horn) and is free elsewhere, so the stiffness
resisting twist is the surface's own box torsion over the distance from the horn to the tips. Both
interpretations of that length are computed because the answer depends on it:

| cantilever interpretation | k (N.m/rad) | f_theta (Hz) | twist at design load | divergence (km/h) | vs 360 km/h |
|---|---|---|---|---|---|
| half span 0.70 m (tip-to-horn, realistic) | 628.6 | 38.3 | **0.07 deg** | **139** | 0.39x |
| 0.60 m | 733.4 | 41.5 | 0.06 deg | 150 | 0.42x |
| 0.80 m | 550.0 | 35.9 | 0.08 deg | 130 | 0.36x |
| full span 1.407 m (optimistic, root-fixed) | 312.7 | 27.1 | 0.14 deg | **98** | 0.27x |

**Torsional divergence falls between 98 and 150 km/h against a 360 km/h design point.** The surface does
not merely lack margin; it fails below design speed at **every** interpretation of the cantilever length.

Making the existing slab stiff enough would need a **5.89 mm** (at 0.70 m) to **11.83 mm** (at full span)
uniform wall, which a single-wall print cannot provide. The fix is geometric, not thicker:

| closed box: skin | depth | J (m^4) | f_theta | divergence | surface mass |
|---|---|---|---|---|---|
| 0.877 mm | 30 mm | 1.71e-7 | 15.9 Hz | 100 km/h | 0.696 kg |
| 0.877 mm | 50 mm | 5.16e-7 | 22.4 Hz | 176 km/h | 0.757 kg |
| 1.5 mm | 50 mm | 5.79e-7 | 25.3 Hz | 181 km/h | 1.578 kg |
| 2.0 mm | 50 mm | 1.43e-6 | 38.1 Hz | 285 km/h | 1.717 kg |
| **1.5 mm** | **80 mm** | **2.36e-6** | **53.0 Hz** | **366 km/h** | **1.452 kg** |
| 2.0 mm | 80 mm | 3.14e-6 | 53.0 Hz | 422 km/h | 1.936 kg |

The first configuration that clears 360 km/h is a **1.5 mm closed box 80 mm deep**, at **1.452 kg** for
the surface against a 0.708 kg baseline - **+0.744 kg per aileron**, +1.49 kg for the pair, on a 2.80 kg
aircraft. That is the price of the design speed and it has not been in any mass budget.

## 2. The horn bond fails by an order of magnitude

Rod force at the design case is **61.42 N** applied **3.3 mm** above the skin, so the bond sees
**202.69 N.mm** of peel.

| effective width | bending stress | SF vs 41 MPa interlayer |
|---|---|---|
| 20 mm | 79.1 MPa | 0.52 |
| 30 mm | 52.7 MPa | 0.78 |
| 50 mm | 31.6 MPa | 1.30 |

And the shear-lag width for a printed interlayer is **2.118 mm**, over which the same moment gives
**746 MPa, SF 0.055**. A bond cannot average over a width it cannot transfer shear across, so the
shear-lag reading is the one that governs: **a horn bonded to the bare 0.877 mm skin fails by roughly
18x**.

Sizing rule that does work: an integrally printed **solid-infill pad 30 mm wide and 1.22 mm thick** under
the footprint, plus the boss. Even then the margin rests on an **assumed 0.6 GPa interlayer shear
modulus**; the true peak depends on infill pattern and layer adhesion, neither of which is measured. This
is a sizing rule, not a certified margin.

## 3. What is deliberately not computed: flutter

A quasi-steady 2-DOF state-space model was built and then **rejected**. It shows the torsion mode
unstable at 0.1 m/s and a "flutter boundary" near 15 m/s - both artefacts of having no aerodynamic lag.
Shipping either number would be worse than shipping none. The defensible statements are the divergence
bound above and the frequency ratio (torsion 38.3 Hz against an estimated wing bending mode of 1.58 Hz,
a ratio of 17x, comfortably clear of the 1.4x criterion). A real flutter boundary needs Theodorsen
aerodynamics and a finite-element eigen solution; neither is available in this environment.

**Free play is a stability issue, not a slop issue.** For a dead-zone gap of the same order as the
oscillation amplitude the effective torsional stiffness falls as `(1 - gap/amp)^2`:

| surface slop | stiffness fraction | f_theta | divergence |
|---|---|---|---|
| 0 deg | 1.00 | 38.3 Hz | 139 km/h |
| 0.5 deg | 0.25 | 19.2 Hz | 70 km/h |
| **1.43 deg** | **0.00** | **0** | **0** |
| 2.87 deg | 0.00 | 0 | 0 |
| 4.30 deg | 0.00 | 0 | 0 |

The measured printed-pin slop at 0.10-0.15 mm per pin is **2.87-4.30 deg**, which is past the point where
the surface has any torsional stiffness in a small oscillation at all. **Drill and ream to 0.05 mm or
bush the holes**; this is a flight-safety item, not a precision preference.

## 4. The honest summary

- The aileron **cannot be flown to 360 km/h** in its current printed form; divergence is 98-150 km/h.
- The horn **cannot be bonded** to the 0.877 mm skin; the shear-lag margin is 0.055.
- Both have concrete geometric fixes (closed box; integral pad + boss) whose mass cost is **+1.49 kg**
  for the pair of ailerons, which no existing mass budget carries.
- Flutter is **not** closed and cannot be closed in this environment.

All four are new since v30 and all four are consequences of the geometry, not of the analysis method.
## 5. Independent recomputation

Both headline results were re-derived by a different route, because a divergence speed and an
unfavourable bond margin are exactly what a unit or sign slip would produce in the same direction twice.

Divergence was recomputed by **integrating the twist**: apply 1 N.m at the hinge, get
`theta = M L / GJ`, then solve `q S c CL_a e theta = M` for the dynamic pressure. Results identical to
the spring formulation to the last digit: 98 / 139 / 150 / 130 km/h at L = 1.407 / 0.704 / 0.600 / 0.800 m.
The bond stresses were recomputed from `Z = W t^2 / 6` with no helper functions: 746.5 / 79.1 / 52.7 /
31.6 MPa at W = 2.118 / 20 / 30 / 50 mm, giving SF 0.055 / 0.519 / 0.778 / 1.297 - identical.

So the two failures are not artefacts of the method. They are what this geometry does at 360 km/h.
## 6. Errata: three of my own numbers were wrong, and the conclusion survives them

Re-deriving §1 from the measured 9-station table (rather than the uniform box I used) exposed three
errors of mine. They are corrected here rather than quietly patched, because two of them made the
surface look *better* than it is and one made the fix look *cheaper* than it is.

1. **I_theta used the plate's radius of gyration about its own centre (c/4) instead of about the
   hinge.** That understated the inertia 8.5x and overstated the torsion frequency 2.9x. The correct
   baseline is **f_theta 16.5 Hz, not 38.3 Hz**.
2. **The surface mass was 0.708 kg by assumption; the measured one-sided planform is
   1.407 x 0.5644 = 0.7941 m2** (`planform_proj_m2_full` = 1.588 is the mirror double count), so the
   0.877 mm shell is **0.864 kg**. Related trap: in the first re-derivation I used air density 1.2
   where the shell density 1240 belongs and got 0.0017 kg and 305 Hz - a wrong answer that looks
   plausible if you only read the frequency.
3. **The "closed box costs +1.49 kg for the pair" table multiplied a skin area, not a perimeter**,
   so the box masses were ~2.4x too low.

Integrating the compliance `k = 1 / integral(dz/GJ)` over the measured chord and depth, with J bounded
by the full measured section and by 0.35c x 0.06c:

| model | k (N.m/rad) | f_theta | divergence |
|---|---|---|---|
| full measured chord x depth | 649.9 | 13.4 Hz | **141 km/h** |
| 0.35c x 0.06c | 295.1 | 9.0 Hz | **95 km/h** |

**So divergence is 95-141 km/h, not 98-150, and the conclusion is unchanged: the surface cannot be
flown at 360 km/h.** What the corrected mass changes is the price:

- thickening the wall alone to reach 360 km/h needs **3.74 mm** and takes the aileron from 0.864 to
  **7.815 kg** (+6.95 kg) - obviously impossible.
- the **cheapest closed box that clears 360 km/h is 0.8 mm skin x 80 mm deep at 1.799 kg per
  aileron, i.e. +0.935 kg each, +1.87 kg for the pair - 66.7 % of a 2.804 kg airframe.**

That is not a wall-thickness change. It is a structural redesign of the wing trailing edge, and its
cost is comparable to the whole aircraft's mass budget. The alternative is to lower the design speed,
and the aileron's own limit of **95-141 km/h** is far below the **~302 km/h** the propulsion study
already found was the best this EDF class can do - so the two limits compound: the airframe's printed
surfaces cap the aircraft *below* the speed the fan can reach.

One more correction of the same kind: the torsion-to-wing frequency ratio in §3 was **17.15x** using
the inflated 38.3 Hz. With the correct 16.5 Hz it is **10.5x** (against an estimated wing bending mode
of 1.58 Hz). Still clear of the 1.4x criterion, but the smaller figure is the true one.

See `controls/aileron_stiffening.json` and `controls/aileron_torsion_measured.json`; both produced by
`aileron5.py` / `aileron6.py`.