# First solver run on the Gripen aero mesh — negative result

Status: **the solver starts, advances, and diverges.** Not converged, no CL/CD,
no polar. This file records what was tried and what it does and does not
establish, because "the CFD failed" is not a useful conclusion without saying
how.

Work was stopped partway through by the machine owner needing the box for
their own work (WSL was shut down mid-investigation). Nothing here claims more
than was measured.

## What ran

Case `/root/aero/gripen_case` in WSL `Ubuntu2404`, built by
`C:\kictmp\of-convert.sh` (gmshToFoam) + `C:\kictmp\of-solve.sh` /
`of-solve2.sh`. Geometry: the audited `gripen_aero_volume.msh` (307,169 tets).

Freestream: 83.9 m/s (≈302 km/h, the calibrated best case), ρ 1.225,
ν 1.5e-5, so Re on the 0.402 m MAC ≈ 2.3 × 10⁶. `simpleFoam`, one rank,
kOmegaSST with wall functions.

## Result

| attempt | setup | outcome |
|---|---|---|
| 1 | uniform freestream init, linearUpwind, relaxation U 0.9 / p 0.7 | reached t = 22, then diverged — sum of forces **5.56 × 10²⁰ N**, `k` bounded at min −0.103 |
| 2 | potentialFoam init (failed, see below), first-order upwind, relaxation U 0.5 / p 0.3 / k,ω 0.4, k₀ 1e-3 | reached t = 120, then diverged harder — sum of forces **1.18 × 10⁵³ N**, 77 bounding-`k` events, max k 1.49 × 10⁶ |

Both runs advanced time normally and then lost it. The `k` bound being hit 77
times says the turbulence field is being destroyed and recreated each step
rather than blended — the classic signature of a momentum equation that is
already wrong at the first solve.

## What this establishes, and what it does not

**Establishes:** the mesh converts cleanly (`gmshToFoam` rc 0, 307,169 tets,
both patches intact, no `defaultFaces`), the case dictionaries parse, all five
turbulence fields construct, and `simpleFoam` runs — so the toolchain is not
blocked. It also establishes that a *plausible* setup does not converge on this
mesh.

**Does not establish** that the mesh is at fault. Two things are confounded and
must be separated before any claim is made:

1. **The mesh is genuinely poor — but not invalid.** `checkMesh
   -allGeometry -allTopology` splits cleanly, and the split matters:
   - *Passing* are all the checks that decide whether the mesh is a mesh at
     all: boundary openness 5.23e-19 / 7.20e-18 / −3.38e-18, face area
     1.72e-09 to 0.1275, cell volumes 7.91e-15 to 0.01348 totalling 187.92394 m³,
     face pyramids, coupled point location, face tets, all angles in faces, all
     face flatness, concave cells. So the domain is watertight, closed, and
     volume-positive.
   - *Failing* are quality metrics: max aspect ratio 4464.2 on 2 cells, max
     skewness 6.611 with 283 highly skew faces, 109,455 cells with determinant
     < 0.001, 26,574 faces with interpolation weight < 0.05, 205 faces with
     volume ratio < 0.01. Average non-orthogonality is 40.547° with a max of
     87.807°.

   The 109,455 determinant cells are 35.6% of the mesh and are overwhelmingly
   the thin voxel-derived wall slabs, whose Jacobian is small by construction
   while their volume stays positive — a discretisation-accuracy caveat near the
   wall, not a defect that invalidates the geometry. That is the honest reading:
   this mesh can be solved on, and a drag polar taken from it carries real
   discretisation error, but "the mesh is broken" would be wrong.

   `simpleFoam` on a tetrahedral mesh at 40.5° average non-orthogonality
   typically *needs* `nNonOrthogonalCorrectors` ≥ 2 and a decent boundary layer;
   attempt 2 used 3 correctors and still diverged, which is a warning sign but
   not proof.
2. **The setup is naive.** A uniform 83.9 m/s start in a 187 m³ box, wall
   functions on a voxel-derived surface whose first-cell height was never
   designed for a y⁺ target, and `potentialFoam` never actually succeeded — so
   attempt 2 did not get the solenoidal start it was supposed to have.

## The unread failure

`potentialFoam` returned rc 1 with a `FOAM FATAL IO ERROR` whose text was
truncated in the console output before I read it. That is the single most
promising loose end: attempt 2's improved initialisation never ran, so it
diverged from the same kind of bad start as attempt 1, only with gentler
relaxation. **A solver run without a working initialisation is not a test of
the mesh.** Before blaming geometry, that error needs reading.

## A trap worth recording: the wall patch type

`gmshToFoam` maps every 2-D physical group to type `patch`. A no-slip wall has to
be `wall`, or every wall function aborts at construction with

    Invalid wall function specification
    Patch type for patch aircraft must be wall
    Current patch type is patch

from `nutWallFunctionFvPatchScalarField::checkType()`. The fix is a property of
the *case*, not the mesh — the `.msh` carries geometry, not patch types — so
`constant/polyMesh/boundary` was edited to retype `aircraft` and only
`aircraft`, leaving `farfield` a patch. That edit is now part of the case as it
stands.

**It fixed nothing about convergence, and I nearly recorded that it did.** After
retyping, plain `checkMesh` reported 2 failing checks against the earlier 5,
which looks like progress. It is an artefact of the flags: the earlier run used
`-allGeometry -allTopology`, which switches on the determinant,
interpolation-weight and volume-ratio checks. Re-run side by side with identical
flags, the answer is 2 with default flags and 5 with the full set, **before and
after the retype, identical failures both times**. Comparing `checkMesh` runs
with different flags manufactures an improvement; always compare like with like.

`checkMesh` also exits 0 while printing `Failed 5 mesh checks`, verified twice
deliberately. Any pipeline gating on the exit code passes this mesh silently —
the gate has to grep for `Failed [0-9]+ mesh checks` or `Mesh OK`.

## What a next attempt should do, in order

1. Read the `potentialFoam` FATAL and fix it — most likely its `system/`
   dict or a missing `phi`. Until the field is solenoidal at t = 0, nothing
   downstream is diagnostic.
2. Compute actual y⁺ on the `aircraft` wall (`yPlus` function object) before
   choosing wall functions. A voxel skin has no designed first-cell height; if
   y⁺ is in the tens-of-thousands range the wall functions are being applied
   outside their validity and the divergence is expected.
3. Only then blame the mesh. The honest ranking of causes is
   *initialisation* > *y⁺ / wall treatment* > *non-orthogonality*, and the
   audit has evidence for the third but not yet for the first two.

## Why this is still worth having

The programme's dragon is the 480 km/h claim, which currently rests on a
buildup with a calibrated fan efficiency and an admitted absence of any CL/CD.
This run does not improve that number. It removes a false comfort — that
"there is a mesh, so CFD is nearly done" — and replaces it with a specific,
fixable list. That is less satisfying and more useful.

## Provenance

Native run, this host, 2026-12-04. Nothing in this file is extrapolated.
Solver logs live in the case on the WSL volume
(`/root/aero/gripen_case/log.simpleFoam`, `log.simpleFoam2`,
`log.potentialFoam`) and were **not** copied out before the distro was shut
down; they may not survive. The numbers above were read from the live console
output, so they are the observed values, but they cannot currently be
re-inspected in place.

The run was then stopped by the machine owner, who needed the box for their own
work and shut WSL down mid-investigation. That is why the diagnosis stops at an
open question rather than a conclusion.
