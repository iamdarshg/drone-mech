# The empty-box test: the BC set and solver config are sound, the mesh is not

Status: **the boundary set and solver configuration are eliminated as causes.**
An empty box with the same patch types, the same schemes, the same relaxation,
and no aircraft converges to a perfectly uniform stream. The aircraft case, on
the same config, diverges.

This is the first experiment in this programme that separates "my case is set up
wrong" from "the mesh is bad" instead of arguing about it.

Script: `of-emptybox.sh`. Case: `/root/aero/emptybox`.

---

## 1. What was still open before this

Every cheap explanation had already been removed by measurement or by reading
source, and each removal cost a wrong conclusion first:

| candidate | how it died |
|---|---|
| freestream across the wings, not the fuselage | measured bbox: 1600.00 mm in x = length, along the stream |
| surface not watertight / wrong winding | measured: 293,235 unique edges, 0 seen once, 0 non-manifold, signed volume +1.0475 of expected |
| the six 3.2 um sliver cells | repaired; peak cell speed fell 26,000x and no freestream appeared |
| U's boundary conditions | three farfield arms byte-identical, because `potentialFoam` writes `U = fvc::reconstruct(phi)` |
| an inherited `0/phi` poisoning the solve | dead on reading `createFields.H`: `phi` is `NO_READ` and `U`'s internal field is overwritten with `Zero` before the solve |

What had never been tested is the plainest question available: **can this case
sustain a uniform stream at all, with nothing in the middle?** Until that is
answered, every aircraft-specific conclusion is built on an unknown.

## 2. The test

A single `blockMesh` box with the same bounding box as the aircraft domain
(−3.202 … 3.198 × −2.538 … 2.658 × −2.826 … 2.826, 40×32×36 = 46,080 cells), one
`farfield` patch holding all six outer faces — the same patch structure the
`gmshToFoam` case has.

Copied verbatim from the aircraft case so the only difference is the mesh:
`system/fvSchemes`, `system/fvSolution`, `constant/transportProperties`,
`constant/turbulenceProperties`. The field types are the same too:
`inletOutlet` on U/k/omega, `freestreamPressure` on p. There are no walls, so no
wall functions.

`controlDict` is run 1's configuration exactly — `linearUpwind grad(U)`,
relaxation U 0.9 / p 0.7, endTime 200 — because that is the run that diverged at
t = 22 on the aircraft mesh. Like for like.

## 3. Result

`blockMesh` rc 0, 46,080 cells. `checkMesh`: **`Mesh OK.`** with non-orthogonality
max 0, average 0.

`simpleFoam` ran all 200 iterations, rc 0, no `bounding k`, no FATAL:

| | t = 1 | t = 200 |
|---|---|---|
| continuity `sum local` | 2.9501169e-14 | 4.8239166e-14 |
| continuity `cumulative` | −1.6669903e-17 | 2.8943508e-14 |
| execution time | 1.53 s | 232.35 s |

And the field is exactly right — `u-field-audit.py` on `200/U`:

```
cells           : 46080
|U| min         : 8.390000e+01 m/s
|U| median      : 8.390000e+01
|U| max         : 8.390000e+01 m/s
cells < 1 m/s           : 0 (0.0 %)
cells within 10% of 83.9: 46080 (100.0 %)
VERDICT: the field carries the freestream; the start is usable.   (exit 0)
```

That is the first exit 0 this gate has ever produced. The first cell of the raw
file reads `(83.9 -1.0244083e-15 2.070419e-15)` — uniform to machine precision
after 200 iterations.

Compare the aircraft case on the same config: it reached t = 22 before the sum of
forces hit 5.56e20 N, and its best field ever put **37 of 307,169 cells (0.012 %)**
within 10 % of 83.9 m/s.

## 4. What this proves, and what it does not

Proves:

* the boundary-condition set is viable for this domain shape — `inletOutlet` on
  all six faces of a box, which I had listed as a candidate cause, does not by
  itself prevent a uniform stream;
* `fvSchemes`, `fvSolution`, relaxation factors, `transportProperties` and the
  `kOmegaSST` configuration all work;
* the solver is installed and functioning correctly;
* therefore the failure is **in the aircraft mesh**, not in how the case
  surrounding it is configured.

Does not prove — and this matters, because the honest version of this result is
narrower than "the mesh is bad":

* **which** mesh property breaks it. The empty box differs from the aircraft
  case in three ways at once: it has no surface, it has 46,080 cells instead of
  307,169, and it has zero non-orthogonality instead of an average of 40.547°
  with 109,455 cells below determinant 0.001. The test eliminates the case
  configuration; it does not rank the mesh defects.
* that the mesh is unusable. It says a mesh of *this* quality on *this* config
  diverges. A coarser cut, a different scheme, or a boundary layer could all
  change the answer, and none has been tried.

## 5. Where the cause now stands

The remaining candidates are all properties of the aircraft mesh, in descending
order of how much evidence points at them:

1. **non-orthogonality 40.547° average with 26,574 faces at interpolation weight
   < 0.05** — the empty box had zero of either and converged in one pass. Skewed
   face interpolation is the classic mechanism for a pressure-velocity coupling
   that does not close, which is exactly the odd-even residual alternation
   measured on the aircraft case (0.332 → 0.029 → 0.263 → 0.0096 → 0.316).
2. **109,455 cells (35.6 %) with determinant < 0.001** — thin voxel-wall slabs.
   These are what a marching-cubes isosurface produces; the case has no prism
   layer, so there is no wall-normal resolution to resolve the gradient.
3. **the two flat cells** 202471 and 195590 (V 7.9e-15, 1.25e-14 m³) — analysed,
   repairable by a 2.3 µm move, still not applied.

The next honest step is (1): an A/B on the aircraft mesh with
`nNonOrthogonalCorrectors` raised, and/or a corrected-snappy/extended scheme, to
see whether the divergence tracks non-orthogonality or persists without it. If it
persists, the mesh needs a rebuild with a prism layer, and that is a different
and much larger job.

## 6. Provenance

`blockMesh` and `simpleFoam` run inside WSL Ubuntu 24.04, OpenFOAM 2406,
single rank, `/root/aero/emptybox`, with a MemAvailable floor of 500 MB enforced
before starting (1,532 MB available at launch). `200/U` copied to
`C:\kictmp\u_dump\emptybox_U` and re-measured with `aero3/u-field-audit.py`
(exit 0) — the numbers above are read from that file, not from console scrollback.
Logs: `log.blockMesh`, `log.checkMesh`, `log.simpleFoam` in the case directory.
