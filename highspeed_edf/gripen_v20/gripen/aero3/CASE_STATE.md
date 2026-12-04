# State of the OpenFOAM case, and what to run next

Written 2026-12-04 after run 3 and the laminar A/B. Read this before touching the
case: several files were edited in place during the investigation and are **not**
in a clean default state.

## Where the case lives

`/root/aero/gripen_case` inside the WSL distro **`Ubuntu2404`** (exactly that
name — `Ubuntu24.04` returns `WSL_E_DISTRO_NOT_FOUND`).

Source mesh: `D:\ep-audit-evidence\gripen\aero3\gripen_aero_volume.msh`
(65,492,911 B, 307,169 tets). It is **not** in the repo — the repo carries the
scripts and reports, not the 65 MB binary.

Rebuild from scratch:

    source /usr/lib/openfoam/openfoam2406/etc/bashrc
    gmshToFoam /root/aero/gripen_aero_volume.msh
    # then retype the aircraft patch (see below) before any solver run

Scripts used, all in `C:\kictmp\`: `of-convert.sh` (gmshToFoam + the control
dictionaries, written inline because this apt install ships **no** `tutorials/`
directory), `of-walltype.sh`, `of-potential.sh`, `of-solve.sh`, `of-solve2.sh`,
`of-solve3.sh`, `of-laminar.sh`, `of-bc.sh`, `of-cmp.sh`, `of-tail.sh`,
`of-sets.sh`, `of-fatallog.sh`.

## Files that are NOT in default state

| file | state | why |
|---|---|---|
| `constant/polyMesh/boundary` | `aircraft` retyped `patch` → `wall` | required, or every wall function aborts. **This one is correct and should stay.** |
| `system/fvSolution` | rewritten; now has `Phi` + `potentialFlow` | my earlier rewrite dropped `Phi` and broke `potentialFoam`. Current file works for both. |
| `system/controlDict` | `endTime 80`, `writeInterval 100` | left over from the laminar A/B step cap. **Restore before any real run.** |
| `system/fvSchemes` | `div(phi,U) Gauss upwind` | downgraded from `linearUpwind grad(U)` for stability testing. Restore for accuracy once it converges. |
| `0/U` | **non-uniform, written by potentialFoam** | 307,169 vectors, no longer `uniform (83.9 0 0)`. This is desirable (it is the solenoidal start) but it is not the original. |
| `0/phi` | exists, 7.31 MB, from potentialFoam | fine. |
| `constant/turbulenceProperties` | back to `RAS kOmegaSST` | the laminar A/B script restores it; verified restored. |
| `0/k`, `0/omega` | `internalField uniform 1e-3` / `uniform 10` | lowered from 1.0 for stability. Restore for a physical run. |

Logs kept: `log.checkMesh`, `log.gmshToFoam`, `log.potentialFoam` (the failed
one), `log.potentialFoam2` (successful), `log.simpleFoam`, `log.simpleFoam2`,
`log.simpleFoam3`, `log.laminar`. Every number in
`REPORT_FIRST_SOLVER_RUN.md` came from these.

Verified on disk at time of writing, not recalled:

- `system/controlDict` line 9 `writeInterval 100;` and line 28, the forces
  function object's own `writeInterval 100;`. These are **different dictionaries**
  and both are intended — the duplicate-key check flags the name twice, which is
  correct and not a defect. The top-level one means "never write mid-run: a
  killed run must not look finished"; the forces one is the same intent for the
  function object.
- `constant/polyMesh/boundary` line 21 `aircraft` → line 23 `type wall`, line 28
  `farfield` → line 30 `type patch`, with `nFaces 195490 / startFace 513974` and
  `nFaces 5238 / startFace 709464`. Both patches carry `physicalType patch`, which
  is the gmsh group type and is not the same field as `type`; do not "fix" it.
- `constant/turbulenceProperties` is `simulationType RAS` with `RASModel
  kOmegaSST`, i.e. the laminar A/B restored it correctly.
- `system/fvSolution` contains exactly one `Phi` occurrence, the solver entry.

A filtered view of these files is misleading: `grep 'endTime|writeInterval'`
appears to show a duplicate and an `awk` scoped to `^aircraft` shows nothing
because the patch name is indented by four spaces. Read the numbered raw text.

## What is proven

- The mesh converts, both patches are intact, no `defaultFaces`.
- `checkMesh` passes every watertightness/geometry check and fails 5 quality
  checks (35.6 % determinant cells, 26,574 low interpolation weights, 205 low
  volume ratios, average non-orthogonality 40.547°, 2 cells at aspect 4464).
- The aircraft surface is closed and consistently wound (195,490 tris, 0 edges
  seen once, 0 non-manifold, signed volume +0.029936 m³).
- The freestream is aligned with the fuselage (1600 mm extent in x = length).
- `potentialFoam` works and produces a genuinely solenoidal field.
- **Both RANS and laminar diverge from that field, identically at t = 2**
  (4336.4323 vs 4336.5451). Turbulence is therefore not the cause.

## The next measurement — the empty-box test

This is the only cheap test left, and it discriminates the two surviving causes.
It has **not** been run: the memory gate was at 1.25–1.56 GiB free
(`D:\CodeProjects\dsh-resource-guard\gate.ps1`, tier `critical`, zero new jobs).
Do not start it under that gate.

    # 1. check the gate first, and stop if tier is critical
    pwsh -File D:\CodeProjects\dsh-resource-guard\gate.ps1

    # 2. inside the distro: duplicate the case, delete the aircraft surface,
    #    remesh the resulting box, run the same BCs
    cp -r /root/aero/gripen_case /root/aero/empty_box
    #    -> remove physical group 2 (aircraft) from the .geo before meshing,
    #       so the farfield box is the only surface.

Interpretation, decided in advance so the result cannot be rationalised after
the fact:

- **Empty box diverges** → the farfield boundary set is wrong (`inletOutlet` on
  a box whose outflow face is not known a priori, `freestreamPressure` on all
  six faces at once). Fix the BCs, not the mesh.
- **Empty box converges** → the surface mesh is at fault, and specifically the
  35.6 % determinant cells and 26,574 low-weight faces that a 0.004 m
  marching-cubes isosurface produces at the wall. Fix by adding a boundary layer
  or cutting coarser.

A third outcome is possible and must be reported as such rather than forced into
either: the empty box converges *and* the aircraft case converges with looser
relaxation, meaning the mesh is marginal rather than wrong.

## One detail worth checking on the way

After `potentialFoam`, the stored farfield `U` on the `farfield` patch is a mix of
`(83.9 0 0)` and vectors of magnitude 0.19–4.66 m/s. `inletOutlet` re-imposes
`inletValue` wherever flow enters, so this may be harmless, but it is not what a
uniform freestream looks like and it deserves one look in the empty-box run —
if the empty box also shows non-uniform farfield `U`, the `inletOutlet` choice is
suspect there too.
