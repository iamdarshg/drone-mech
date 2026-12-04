# Solver runs on the Gripen aero mesh — the mesh is at fault

Status: **the case runs, the initialisation now works, and the solve diverges in
both RANS and laminar.** No CL, no CD, no polar. But the cause has been narrowed
to the mesh/discretisation rather than the setup or the turbulence model, and
that is a different and more useful conclusion than the one this file carried an
hour ago.

Supersedes the earlier version of this file, which said the dominant open cause
was initialisation. That was right at the time and is now settled: the
initialisation was fixed, and the divergence survived.

## What was fixed: the `potentialFoam` failure

The earlier version of this file called this "the unread failure" and named it
the single most promising loose end. It has now been read:

    --> FOAM FATAL IO ERROR: (openfoam-2406 patch=260127)
    Entry 'Phi' not found in dictionary "system/fvSolution/solvers"
    file: system/fvSolution/solvers at line 4 to 5.

Cause: **mine**. Rewriting `system/fvSolution` for the stabilised attempt only
covered `p`, `U`, `k`, `omega`. `potentialFoam` solves for a velocity potential
`Phi` and needs its own solver entry plus a `potentialFlow` block; without them it
aborts before doing any work. The mesh was never implicated.

With a `Phi` entry and `potentialFlow { nNonOrthogonalCorrectors 10; }` it runs to
a genuine solution:

    GAMG: Solving for Phi, Initial residual = 1,          Final residual = 9.79e-09, No Iterations 22
    GAMG: Solving for Phi, Initial residual = 0.3754,     Final residual = 8.18e-09, No Iterations 21
    ... converging residuals down to 1.107e-03 then 4.34e-03 ...
    Continuity error = 5.7036892e-07
    Interpolated velocity error = 1.1238279e-09
    ExecutionTime = 11.12 s

It wrote `0/phi` (7.31 MB) and a fully non-uniform `0/U` (307,169 vectors,
11.21 MB). So the run below starts from a solenoidal field — the thing attempt 2
was supposed to have and never did.

## Run 3: from the solenoidal start, still diverges

`simpleFoam`, first-order `Gauss upwind` for `div(phi,U)`, relaxation U 0.5 /
p 0.3 / (k,omega) 0.4, `nNonOrthogonalCorrectors 3`, kOmegaSST with wall
functions, 300 steps, rc 0.

It reaches `Time = 300` and diverges while doing it:

| | value |
|---|---|
| sum of forces at the end | `(2.8962314e+127, 3.2006152e+127, 4.1299755e+127)` |
| then | `(-4.4242089e+132, -4.4242163e+132, -4.4242888e+132)` |
| `bounding k` events | 147 |
| Ux initial residual | oscillates 0.332 → 0.0287 → 0.263 → 0.00957 → 0.316 → 0.0156 |

The Ux residual is the diagnostic worth reading: it alternates high/low on a
two-step cycle (0.33 / 0.029 / 0.26 / 0.0096 / 0.32 / 0.016). That odd-even
decoupling is the classic signature of a pressure-velocity coupling that is not
closing, not of a slow convergence. The pressure equation also degenerates:
`Solving for p, Initial residual = 7.92e-09 ... No Iterations 0` immediately on
several consecutive correctors, i.e. the p system is already "solved" at machine
precision while the velocity field is wrong.

## The decisive A/B: laminar diverges identically

If the turbulence closure were at fault, switching it off would change the
failure. It does not.

| t | RANS continuity, sum local | laminar continuity, sum local |
|---|---|---|
| 1 | 11.224936 | 11.226208 |
| 2 | **4336.4323** | **4336.5451** |
| 3 | 1297.065 | 1297.0983 |
| 4 | — | 1398.9334 |
| 5 | — | 157831.79 |

Same mesh, same boundary conditions, `simulationType laminar`, 80 steps, rc 0.
At t=2 the two agree to **0.0026 %**. By t=80 laminar has reached forces of
`(3.3192679e+39, -3.3304327e+39, 2.918128e+39)` — a different exponent than RANS
but the same collapse, and it starts from the same first-step error.

**This rules out** the turbulence model, the wall functions, and y⁺ as the cause
of the divergence. Those remain relevant to accuracy once a solution exists;
they are not why there is no solution.

## What is left: the mesh, or the farfield boundary set

Two candidates survive, and the audit has direct evidence for the first.

1. **Mesh quality.** `checkMesh -allGeometry -allTopology` passes every check
   that decides whether the domain is a mesh at all — boundary openness
   5.2292805e-19, cell volumes 7.9137149e-15 to 0.013475576 m³ totalling
   187.92394 m³, face pyramids, face tets, all angles, flatness, concave cells —
   and fails only quality metrics: **109,455 cells (35.6 %) with determinant
   < 0.001**, 26,574 faces with interpolation weight < 0.05, 205 faces with volume
   ratio < 0.01, **average non-orthogonality 40.547°** with 25,833 faces over 70°
   and 283 skew faces at max skewness 6.611, and 2 cells at aspect 4464.2.
   A face with interpolation weight below 0.05 means its owner and neighbour
   centroids are practically coplanar with the face — the interpolation is
   effectively one-sided, and on 26,574 faces that alone can poison the pressure
   equation. Thirty-six per cent near-degenerate cells is not a marginal mesh.
2. **The farfield boundary set.** `U` is `inletOutlet` with `inletValue
   uniform (83.9 0 0)`, `p` is `freestreamPressure`, `k`/`omega` are
   `inletOutlet`. After `potentialFoam` the stored farfield `U` values are *not*
   uniform 83.9 — the file mixes `(83.9 0 0)` with values of magnitude 0.19 to
   4.66 m/s. That is a real oddity worth one test, though it cannot be the whole
   story because attempt 1 diverged from a uniform 83.9 field too.

The cheap discriminating test, **not yet run** because the memory gate is
currently in its critical tier: solve the *empty* box (no aircraft, same BCs,
same mesh family). If an empty box diverges, the fault is the boundary set. If it
converges, the fault is the aircraft surface mesh and its 35.6 % determinant
cells.

## Two things the geometry audit now rules out

Also established in this round, by measuring rather than assuming:

- **Orientation is right.** The aircraft physical group spans x −0.802..0.798
  (1600.00 mm), y −0.138..0.258 (396.00 mm), z −0.426..0.426 (852.00 mm). The
  longest airframe axis is x at 1600 mm, which is the 1596.19 mm fuselage
  **length**; the 849.95 mm print extent is the **span** and it lies along z. So
  the freestream `(83.9 0 0)` does run nose-to-tail. A broadside freestream would
  have explained everything and would have been my error; it is not the case.
- **The aircraft surface is watertight and consistently wound.** All 195,490
  triangles were read back through gmsh: 293,235 unique edges, **0 seen once**
  (no holes), **0 seen three or more times** (no non-manifold junctions), signed
  volume by the divergence theorem **+0.029936 m³** against an expected
  +0.028579 m³ (ratio +1.0475, so the winding is outward and consistent), 0
  triangles below 1e-12 m².

That +4.75 % volume is unexplained and possibly the marching-cubes surface being
slightly inflated, or the expectation using a slightly different scale. It does
not affect the divergence question but it should not be quoted as agreement.

There is also a wetted-area disagreement that nobody has reconciled, and there
are now **three** numbers for it: **1.4496 m²** measured here off the mesh's own
triangles, **1.5868 m²** used in the CD0 build-up, and **1.6719 m²** quoted in
HANDOFF §1 from vtkMassProperties. These may not all be the same quantity (the
1.6719 figure is attached to the *printed shell*, which has an inner surface too),
but until that is settled the wetted-area basis of CD0 is uncertain by up to
15 %, and CD0 feeds drag, power, thrust and the whole 480 km/h verdict. That is
a larger error bar than the 10 % allowance the build-up applies.

## What a next attempt should do, in order

1. **Open the memory gate first.** The A/B by itself needs ~1.0 GB inside WSL and
   the host was at 1.56 GiB free (resource-guard tier `critical`, zero new jobs).
   Nothing below should start until `gate.ps1` reports room.
2. **Empty-box test.** Same mesh family, same BCs, aircraft surface removed. One
   run, ~80 steps. This is the measurement that decides mesh vs boundary
   conditions, and it is the only cheap test left.
3. If it is the mesh: the rebuild has a specific target, not a wish — the
   0.004 m marching-cubes isosurface cannot produce a wall-normal prism layer,
   so the wall cells are thin slivers by construction. Either add a prism/boundary
   layer, or accept a coarser cut and move to a cell-centred scheme that tolerates
   low interpolation weights. Cutting the 2 collapsed cells is a separate and much
   smaller job (tet 202471, V 7.897e-15 m³, repairable by a 2.3 µm single-node
   move along −normal — analysed but **not applied**).
4. Only after a converging solution exists does y⁺ and wall-treatment accuracy
   become the question. It is not the question now.

## Traps recorded here so they cost someone else nothing

**The wall patch type.** `gmshToFoam` maps every 2-D physical group to `patch`. A
no-slip wall has to be `wall`, or every wall function aborts at construction:

    Invalid wall function specification
    Patch type for patch aircraft must be wall
    Current patch type is patch

from `nutWallFunctionFvPatchScalarField::checkType()`. The fix belongs in the
case (`constant/polyMesh/boundary`), not the mesh — the `.msh` carries geometry,
not patch types.

**It fixed nothing, and I nearly recorded that it did.** After retyping, plain
`checkMesh` reported 2 failing checks against the earlier 5, which looks like
progress. It is purely the flags: the earlier run used `-allGeometry
-allTopology`, which switches on the determinant, interpolation-weight and
volume-ratio checks. Side by side with identical flags it is **2 with default and
5 with the full set, before and after the retype, identical failures both
times.** Comparing `checkMesh` runs with different flags manufactures an
improvement.

**`checkMesh` exits 0 while printing `Failed 5 mesh checks`** — verified twice
deliberately. A pipeline gating on the exit code passes this mesh silently; the
gate has to grep for `Failed [0-9]+ mesh checks` or `Mesh OK`.

**`simpleFoam` exits 0 while diverging.** Run 3 returned rc 0 having reached
`Time = 300` with forces at 1e132. Reaching the end time is not convergence, and
the exit code says nothing. Any gate here must read the forces or the residuals.

## Provenance

Native run, this host, 2026-12-04. Nothing here is extrapolated.

Logs, all in `/root/aero/gripen_case` on the WSL volume and all read back after
the distro was restarted: `log.checkMesh`, `log.gmshToFoam`, `log.potentialFoam`
(the failed one, 1,770 B), `log.potentialFoam2` (the successful one),
`log.simpleFoam` (attempt 1), `log.simpleFoam2` (attempt 2, 199 KB),
`log.simpleFoam3` (run 3, from the solenoidal start), `log.laminar` (the A/B).

Each run was bounded before launch: `ulimit -v` (~0.9–1.1 GB), a `timeout` wall
cap, a free-RAM floor checked immediately beforehand, and a step cap. The WSL
distro itself is capped at 2,345 MB, and a neighbouring session's `simpleFoam`
was live in `/root/aero/of3` for part of this work, so the RAM floor was also
protecting someone else's run.

The machine owner interrupted this work once ("Sorry I killed wsl I had to work
on something") and WSL was shut down mid-investigation; every number above was
re-read from the surviving logs after restart, not from scrollback.
