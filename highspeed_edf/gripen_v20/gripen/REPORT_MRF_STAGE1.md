# MRF vs blade-element: the first real solver result, and it does not agree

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