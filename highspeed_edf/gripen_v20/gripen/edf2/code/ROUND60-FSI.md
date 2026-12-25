# Round 60 — FSI / coupled aeroelastic workstream (C2, C3)

**Verdict: C2 UNKNOWN, C3 UNKNOWN.** No closed-loop CFD↔FEA coupling was completed.
This round produced a *one-way* static aeroelastic calculation (real OpenFOAM RANS pressure
→ flexible beam FE) plus a defensible statement of what is and is not evidenced.
`fsi_coupled.json` is deliberately **not** written.

## What actually ran

| stage | what | evidence |
|---|---|---|
| CFD | OpenFOAM-2406 `simpleFoam`, steady RANS, Spalart–Allmaras + `nutUSpaldingWallFunction`, 388,414 cells, 480 km/h (133.333 m/s), α = 0°, case `/root/aero/wr480_sa` | `round60_fsi_evidence/cfd/log.simpleFoam.sa`, `force_sa.dat`, `log.checkMesh` |
| mesh | `checkMesh`: 388,414 cells, max aspect 7.44, max non-orthogonality 54.68°, max skewness 2.35 — **Mesh OK** | `cfd/log.checkMesh` |
| wall data | 24,375 airframe wall faces at t=800 extracted with face areas, pressure, velocity (`wallextract.npz`) | `wallextract.npz`, `extract_walls.py`, `extract_loads.py` |
| structure | flexible coupled bending–torsion beam FE, 21 stations, Hermite bending + torsion, NACA shell section properties, printed PLA t=0.99 mm, E=3.5 GPa, G=E/2.7, ρ=1240 kg/m³ | `fsi_beam60b.py` / `fsi_beam60.py`, `fsi_beamdiv.py` |
| static response | CFD wing pressure mapped to 21 spanwise strips (forces + moments about the 45 %-chord elastic axis), beam static solve | `fsi_beam60b.json`, `fsi_beam60.json`, `round60_fsi_result.json` |

The FEA is a **beam/modal** model whose mass and stiffness come from measured geometry and material.
It is **not** a 3-D solid/shell CalculiX FE of the printed wing (no `ccx` run, no shell mesh).

## CFD result and its limits

- Forces at the final logged write: total **(82.500, −82.935, −3.914) N**; pressure (51.653, −83.220, −3.882) N; viscous (30.847, 0.285, −0.032) N.
- The log ends at iteration **953** without `End`; `endTime` was 2000, so the run was cut short. The residual control targets (p 1e-5, U 1e-6) were **not** met (final p 3.05e-5, Uz 2.19e-5).
- Force history is nevertheless flat: last-20-write range is 0.004 / 0.020 / 0.011 N, so the *force level* is steady even though the run did not reach its stop criterion.
- **y+ is not wall-resolved**: over the 24,375 airframe faces at t=800, y+ min 19.2, max 2,579, mean 734, median 741.5; 93.7 % of faces are above 300 and 14.8 % above 1,000. Skin friction and separation are wall-function estimates only.
- **Aero consistency is not closed.** At α = 0 the CFD gives a small *downforce*, CL = −0.0302, while the airframe characterisation predicts CL = +0.1093 at α = 0 (implied zero-lift angle differs by 2.90°). CFD drag 82.50 N is **46.5 % above** the 56.31 N adjudicated estimate. The structural load case is therefore conditioned on a CFD solution whose absolute force level is not reconciled with the airframe model.

## Structural response (one-way, static)

Two plausible planform sources were run because the geometry table and the CFD STL disagree:
the 1.596 m measured table scaled 0.8458 (`fsi_beam60.json`) and the planform measured directly
from the 1.35 m CFD wall faces (`fsi_beam60b.json`, primary).

| quantity | primary (CFD planform) | alternative (scaled table) |
|---|---|---|
| bending modes 1–4 (Hz) | 148.8 / 274.9 / 582.7 / 663.6 | 113.8 / 190.7 / 396.0 / 499.9 |
| tip deflection (mm) | 0.278 | 0.385 |
| tip twist (deg) | 0.224 | 0.321 |
| root bending (N·m per wing) | 2.82 | 3.04 |
| root torque (N·m per wing) | 5.74 | 6.26 |
| static divergence (m/s) | 542.8 (4.07 × 480 km/h) | 392.3 (2.94 × 480 km/h) |

- Both models say **static divergence is well above the 133.3 m/s design point**; divergence is not a near-term limit for the printed wing at 480 km/h. The 1.35–1.48× spread between the two planform sources is the honest uncertainty on that statement.
- The k-method gives a crossing candidate at 275.9 m/s / 145.0 Hz (primary) and 184.3 m/s / 110.6 Hz (alternative), but the residuals are ~83× and ~80× the module's own 1e-3 bar. **Flutter is unqualified** and must not be quoted as a margin.
- Tip deflection (0.28–0.39 mm, 0.22–0.32° twist) is tiny relative to the 284 mm semispan — the wing is stiffness-dominated at this load level.

## What is missing for C2/C3

1. **Closed-loop coupling**: deform the CFD mesh (`moveMesh`/`moveDynamicMesh` with `displacementLaplacian`, already staged in `/root/aero/fsi_test`) from the FE displacement, re-run CFD on the deflected wing, re-map loads, and iterate to convergence of tip deflection and generalized force. None of that ran; `/root/aero/fsi_test` has only `0/` and no time directory.
2. **3-D FEA**: a proper shell/solid FE of the printed wing, mode shapes from that FE, and pressure mapping onto its surface. The beam model is a reduced-order stand-in.
3. **Aero reconciliation**: resolve the 46.5 % drag excess and the α=0 downforce mismatch (mesh quality / wall function / wing-load distribution) before quoted loads can be treated as design loads.
4. **Flutter**: a qualified frequency-coalescence or time-domain run; the k-method candidates here are not converged.

## Honest claims for the envelope scoreboard

- **C2 (real OpenFOAM aeroelastic run)**: partial evidence only — real RANS load case + real flexible response, but no mesh motion / second CFD pass. **UNKNOWN.**
- **C3 (fully flexible FEA coupled to CFD)**: flexible beam FE response exists, not 3-D FEA and not coupled. **UNKNOWN.**
- Do **not** count `fsi_coupled.json`, `aeroelastic_cfd.json` or `aero_cfd.json` as passing artefacts; they are intentionally absent.

## Reproduce

```bash
cd edf2/code
python round60_fsi.py        # rebuilds round60_fsi_result.json from evidence/ + beam JSONs
python test_round60_fsi.py   # 55 checks, 0 failures
```

Raw CFD case (WSL): `/root/aero/wr480_sa`; wall extraction inputs in `round60_fsi_evidence/`.
