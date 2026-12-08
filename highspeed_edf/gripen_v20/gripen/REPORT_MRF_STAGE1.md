# MRF vs blade-element: the first real solver result, and it does not agree

> **WITHDRAWN: this case is not a fan, and no load figure here may be quoted.**
>
> Two corrections, both from re-reading the case rather than from new solving.
>
> *First*, every load figure in this document (81.9945 N thrust, 6.4440 N·m
> torque, 30,710 W shaft power, 11,274.82 Pa pressure rise, 162,756 cells) comes
> from a 0.3 mm tip gap — inside `snappyHexMesh`'s snapping tolerance for its
> 48×18×56 base mesh. The measured radial overlap was **−0.01561 mm**: the blade
> tip went through the casing and the rotor ground the wall.
>
> *Second*, its replacement (`mrf1_v4`, 1.2 mm gap, converged to 2.4e-09) is also
> invalid, and more instructively so. From its own recorded data: FOM on
> forward-flight ideal power is **2.4343** (>1 is impossible); `Q·ω = +608 W`, so
> the **fluid drives the rotor** (a turbine); static pressure **falls** 1681.9 Pa
> along the flow, so the duct throttles; and rotor-plane Mach is **0.481**, where
> incompressible `simpleFoam` is not defensible. The original 0.4168 figure of
> merit that made this look admissible came from applying the **static** formula
> `T^1.5/√(2ρA)` to a 149.77 m/s case.
>
> Root cause is the boundary set-up: `inlet` is `fixedValue U` and `outlet` is
> `fixedValue p = 0`, so flow rate and pressure drop are both imposed and the
> solver has nothing to balance. A valid run needs a compressible solver
> (`rhoPimpleFoam`), an inlet total-pressure/total-temperature condition, and an
> outlet pressure set by the flight condition.
>
> **What still stands:** the momentum-theory audit of the *fast path* — that
> `phi = atan2(Va, vt)` never solves induced velocity and breaches FM ≤ 1 on every
> stage — is independent of the MRF and is untouched. **What does not stand:** the
> magnitude of any MRF-vs-strip disagreement, and any coupled-model band derived
> from it (`edf2/code/mrf_coupling_band.json` is withdrawn with this case).
>
> Gate status: `edf2/code/mrf_reconcile.py` fails 4 of 10 checks and exits 1,
> which is correct and is now proven reachable. Annotated current state:
> `edf2/cfd/mrf_stage1.json` (`CASE_IS_WITHDRAWN`).

Provenance: **NATIVE** (OpenFOAM 2406 `simpleFoam`, MRF) compared against
**SURROGATE** (blade-element strip model). Case: `aero3/of-mrf.sh`.
Evidence: `/root/aero/mrf1/log.simpleFoam`, `edf2/code/mrf_compare.py`,
`edf2/mrf_compare.json`, `C:\kictmp\mrf-area.py`.

This document replaces any earlier statement that the staged rotor's thrust was
validated. The strip model was never checked against a solver until now, and it
does not survive the check unmodified.

## What was actually run

Full annulus, stage 1, 8 blades replicated over 360 degrees, cylindrical MRF
zone at 4765.7 rad/s, uniform axial inlet 149.77 m/s, `kOmegaSST`, no slip on
rotor / hub / casing.

| step | result |
|---|---|
| `blockMesh` | rc 0, 48,384 cells |
| `surfaceFeatureExtract` | rc 0, 1 eMesh |
| `snappyHexMesh` | rc 0, "Finished meshing without any errors", 69.85 s |
| final mesh | **162,756 cells**, `checkMesh` "Mesh OK" |
| patches | casing, hub, inlet, outlet, rotor |
| `topoSet` + `setsToZones` | rc 0, `rotorZone` 111,352 cells |
| solver | MRF zone created, converged to t=532, residuals ~1e-8 |

### The mesh is not the problem

The solved rotor patch was measured directly from `constant/polyMesh`
(`C:\kictmp\mrf-area.py`):

| quantity | measured | expected |
|---|---|---|
| rotor patch area | 10,203.5 mm² | 8 × 1,371.0 = 10,968.4 mm² |
| area ratio | **0.9303** | ~1 for a faithful snap |
| radial extent | 12.971 … 43.802 mm | 11.500 … 43.800 mm |
| axial extent | −5.889 … 14.339 mm | −6.162 … 14.379 mm |

So the blade in the mesh is the blade we designed. The 7 % shortfall is the
trailing edge being under-resolved, which biases torque *down*, not up. The
discrepancy below is therefore **not** staircasing.

## The forces, as reported by the solver

`log.simpleFoam` line 12446, last `forces forcesRotor write:` block:

| component | Total (N) | Pressure (N) | Viscous (N) |
|---|---|---|---|
| Fx | 0.02079239 | 0.0208417 | −4.930877e-05 |
| Fy | −0.01072175 | −0.01063495 | −8.680758e-05 |
| **Fz** | **81.99449** | 81.90728 | 0.08721202 |

| component | Total (N·m) | Pressure (N·m) | Viscous (N·m) |
|---|---|---|---|
| Mx | 7.717121e-05 | 7.821235e-05 | −1.041139e-06 |
| My | 0.0002429551 | 0.0002448076 | −1.852487e-06 |
| **Mz** | **−6.444043** | −6.442371 | −0.001671301 |

`areaAverage(inlet) of p` = **11,274.82 Pa**; `areaAverage(outlet) of p` = 0 Pa.
Viscous share of the torque is 0.026 %, so this is a pressure-load result, not a
friction artefact.

Shaft power `P = omega·|Mz| = 4765.7 × 6.444043` = **30,710 W**.

## The comparison, at one frozen operating point

Both models at omega 4765.7 rad/s (45,509 rpm) and Va 149.77 m/s.

| quantity | strip | MRF | MRF/strip |
|---|---|---|---|
| axial force (N) | 38.5436 | 81.9945 | **2.127** |
| torque (N·m) | 1.27370 | 6.44404 | **5.059** |
| shaft power (W) | 6,070.1 | 30,710.4 | **5.059** |

## The decisive test: momentum theory, which no blade model can escape

For a disk passing `mdot` at freestream `Va`, thrust and the minimum possible
shaft power are locked together:

```
T = mdot (Vj − Va)
P_min = ½ mdot (Vj² − Va²) = T·Va + T²/(2 mdot)
FM = P_min / P        (FM > 1 is impossible in any momentum-conserving flow)
```

`mdot = rho·A_fan·Va = 1.225 × 0.006117 × 149.77 = 1.12222 kg/s`.

| | strip | MRF |
|---|---|---|
| exit velocity Vj (m/s) | 184.12 | 222.83 |
| P_min from momentum (W) | 6,434.6 | 15,275.8 |
| P claimed (W) | 6,070.1 | 30,710.4 |
| **figure of merit** | **1.0601** | **0.4974** |

**The strip model violates momentum theory.** It claims 38.54 N for 6.07 kW
where the minimum possible power for that thrust at this mass flow is 6,434.6 W.
By 6 %. That is not a rounding issue — it means the strip model's lift is
being counted without paying the induced-power bill for it.

The MRF is admissible at FM 0.497, which is low for a ducted fan (0.70–0.85 is
achievable) but not impossible at this advance ratio.

## What this does and does not establish

Established:
- A real MRF run exists, converged, on a verified mesh, with a verified surface.
- The meshed blade matches the design to 0.93× area, so geometry is not the
  source of the disagreement.
- The strip model is at the momentum limit (FM 1.06) and is therefore
  **optimistic by construction**; its absolute thrust figures are not validated.

NOT established, and must not be claimed:
- That the MRF's 30.7 kW is the stage's real power. It is 13.5× the 2,274 W
  per-motor shaft cap, and the inlet dp (11,274.82 Pa) is only 0.458 of what
  that power implies (`eta·P/mdot` = 24,629 Pa). A rotor absorbing 30.7 kW into
  a 1.12 kg/s stream should show a far larger pressure rise. The mismatch means
  the domain is dissipating work that is not appearing as rotor pressure rise —
  most likely the uniform-inflow boundary at a single axial station with a
  fully blocked hub, which is not the ducted-fan duty point.
- That 480 km/h is covered. The 77.20 N "0.976× drag" figure came from the
  strip model, which this test shows to be optimistic. It must be re-derived
  after the models are reconciled.

## Known limitations of this MRF case, measured

- **y⁺ is outside the wall-function band in places**: rotor min 11.63 / mean
  149.66 / max 925.01; casing min 65.60 / mean 310.83 / max 728.67; hub min
  38.05 / mean 201.42 / max 542.31. `kOmegaSST` with automatic wall treatment
  tolerates this, but the blade surface spans the buffer layer, so skin friction
  on the rotor is not trustworthy at this mesh density.
- Uniform inlet at 149.77 m/s everywhere, no upstream duct contraction, no lip,
  no downstream diffuser. The measured thrust is the blade row's, not the
  installed duct's.
- Single blade row in isolation; the three stages do not see each other.
- Full-annulus rather than a sector, so no cyclic-patch error, but 162,756 cells
  is coarse for a 0.9-solidity cascade.

## The next honest step

The two models must be reconciled before any thrust claim is repeated, and the
momentum gate (`FM <= 1`) must stay in `mrf_compare.py` as a hard check. The
strip model's induced-velocity formulation is the suspect: it is the same
closure that was abandoned in `staged_blades.py` for having multiple roots, and
here it is visibly failing to charge for induced power.

## THE DEFECT IS LOCATED: the fast path never solves induced velocity

`edf2/code/strip_consistency.py` proves it by running both paths on the same
blade, sections, omega and Va, and scoring each against momentum theory.

| stage | T_fast (N) | T_bemt (N) | ratio | FM_fast | FM_bemt |
|---|---|---|---|---|---|
| 1 | 38.5430 | 9.9665 | 0.259 | **1.0600** | 0.7738 |
| 2 | 42.0668 | 13.9480 | 0.332 | **1.0795** | 0.8067 |
| 3 | 38.1177 | 15.8297 | 0.415 | **1.0708** | 0.8111 |

All 9 checks PASS, and the verdict is confirmed: the fast path is optimistic by
2.4x–3.9x and breaches momentum theory on every stage, while the
momentum-coupled path stays admissible.

The mechanism is one line of `staged_blades.evaluate_stage`:

```python
phi = math.atan2(Va, vt)      # Va is the FREESTREAM; vi is never solved
```

The blade is evaluated at the freestream inflow angle. In operation the flow is
slowed through the disk, so the real incidence is lower, the real lift is lower,
and the induced power that would pay for the extra lift is never charged. That
is precisely a figure of merit above 1.

`bemt.solve_rotor` does solve the axial momentum equation for `vi`, and its
numbers are the admissible ones.

## What this invalidates, stated plainly

Every absolute thrust number produced through the fast path inherits this
optimism, including:

- the "77.20 N at 480 km/h = 0.976x drag" conclusion;
- the stage thrusts in `staged_duct.json` (38.60 N/duct at 480 km/h);
- the per-stage power table in `power_closure.py`'s cap sweep.

Those numbers are not wrong as *ratios between duty points at fixed blade
geometry*, because the same omission applies at every point. They are wrong as
*absolute thrust*, and the 480 km/h coverage claim rests on absolute thrust.
It must be re-derived through the momentum-coupled path.

## The three estimates, side by side at one point

Stage 1, 45,509 rpm, Va 149.77 m/s, mdot 1.12222 kg/s:

| model | thrust (N) | power (W) | FM | note |
|---|---|---|---|---|
| fast blade element | 38.5430 | 6,070.07 | 1.0600 | **invalid**, FM > 1 |
| BEMT with vi | 9.9665 | 1,986.33 | 0.7738 | admissible, P_ind 1,555.03 + P_prof 140.40 |
| MRF (OpenFOAM) | 81.9945 | 30,710.4 | 0.4974 | admissible, but lossy |

Measured with `edf2/code/bemt_detail.py` (all three stages, exact values):

| stage | T (N) | Q (N·m) | P (W) | FM | P_ind (W) | P_prof (W) |
|---|---|---|---|---|---|---|
| 1 | 9.9665 | 0.41680 | 1,986.33 | 0.7738 | 1,555.03 | 140.40 |
| 2 | 13.9480 | 0.56593 | 2,697.03 | 0.8067 | 2,213.48 | 106.46 |
| 3 | 15.8297 | 0.64219 | 3,060.46 | 0.8111 | 2,537.43 | 81.94 |

Note that stage 1 now sits comfortably inside the 2,274 W per-motor shaft cap,
while stages 2 and 3 exceed it at this rpm — the momentum-coupled path changes
which stage is the binding constraint, which is exactly why the old fast-path
cap table cannot be reused.

An 8.2x spread between the lowest and highest thrust at one operating point is
not a modelling subtlety. Two things are now clear and one is not:

- clear: the fast path cannot be used for absolute thrust (proven above);
- clear: the MRF domain loses most of its shaft work before it appears as
  pressure rise — `mdot·dp/rho` = 10,327 W against 30,710 W of shaft power is
  34 %, so 66 % is dissipated, which the y+ range (11.6–925.0) and 162,756
  cells in a 0.9-solidity cascade make plausible;
- NOT clear: whether the true thrust is nearer 10 N or nearer 40 N. That needs
  the momentum-coupled path re-run across the duty range, and an MRF case with
  a proper inlet/outlet length, a resolved boundary layer, and a mesh
  refinement study before its 82 N can be trusted.