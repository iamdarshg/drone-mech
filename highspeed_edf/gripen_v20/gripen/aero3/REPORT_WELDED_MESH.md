# The six slivers: repaired, and the repair does NOT fix the starting field

Status: **the sliver singularity is eliminated and verified. It was not the cause of
the missing freestream.** Two separate defects have now been separated by
measurement instead of argument.

Everything below is measured output. The scripts that produce it are
`msh-weld.py`, `u-field-audit.py`, `u-localise.py`, `msh-singularity.py`,
`msh-lattice.py`, `msh-sliver-cause.py` in this directory.

---

## 1. Why this experiment existed

`REPORT_SLIVER_SINGULARITY.md` established that six needle cells, all with a
shortest edge of exactly 3.199 um, sit within 1.7 mm of a single point on the
aircraft surface. A separate check had already found that `potentialFoam`'s
output field carries a maximum cell speed of 2.98e7 m/s and puts only 25 cells
of 307,169 within 10 % of the claimed 83.9 m/s freestream.

The hypothesis was that the slivers were poisoning the potential solve. That
hypothesis is testable in one step: remove the slivers without changing anything
else, re-run, re-measure.

## 2. The repair, and why it is not a geometry change

The obvious repair is to merge the two nearly-coincident vertices. That is
wrong here: the cells containing them would degenerate, and deleting those cells
leaves a cavity in a conformal mesh.

Instead `msh-weld.py` moves **one interior node** — tag 100355, used by 16 cells
— by 0.40 mm along a direction resolved away from its near partner and also away
from the sliver apex. The wetted surface does not move: for all six slivers one
edge endpoint lies on the aircraft surface and the other does not, so the moved
node is never a surface node.

Verified by re-loading the written file from disk, not by trusting the in-memory
model:

| quantity | before | after |
|---|---|---|
| shortest edge anywhere | 3.199 um | **206.908 um** |
| cells with any edge < 10 um | 6 | **0** |
| total volume | — | +2.842171e-14 m3 (**+0.00000 %**) |
| inverted cells | 0 | 0 |
| cells | 307,169 | 307,169 |

Awkward part worth recording: the first verdict criterion required the *global*
minimum cell volume to exceed 1e-12 m3, so it printed `REPAIR FAILED` on a
correct repair, because the two flat cells (202471, 195590) are a different
defect that a node move cannot touch. Conflating two defects in one assertion
manufactures a false negative. The criterion now is
`slivers_gone and volume_kept and no_negative`.

Output: `D:\ep-audit-evidence\gripen\aero3\gripen_aero_volume_welded.msh`,
62,931,561 bytes.

The written mesh was then compared against its input record by record
(`msh-compare.py`): identical element counts (307,169 tet4, 200,728 tri3),
106,757 nodes, 8,802 blocks, the same three physical groups with the same tags
and names. Only node coordinates differ, as intended.

Two of my own parser bugs were found while making that comparison, both of the
"zero population reports success" family that this programme has hit before:

* the first version parsed 0 tetrahedra and 0 triangles and **exited 0**
  reporting "structure identical";
* the second crashed on `ValueError: invalid literal for int() with base 10:
  '-0.8019999861717224'` because gmsh 4.1 `$Entities` lines carry *float*
  bounding boxes — points have the tag at field 0 and nPhysical at 4, while
  curves/surfaces/volumes put nPhysical at 7.

## 3. Result: the catastrophic cell is gone, the missing freestream is not

`potentialFoam` on the welded mesh (`log.potentialFoam` in
`/root/aero/gripen_welded`), measured by `u-field-audit.py` against the file it
wrote:

| quantity | original mesh | welded mesh |
|---|---|---|
| \|U\| min | 2.917964e-06 | 3.647225e-07 |
| \|U\| p01 | 7.917541e-02 | 4.057430e-02 |
| \|U\| median | 1.550085 | **7.709921e-01** |
| \|U\| p99 | 1.302788e+01 | 7.939306e+00 |
| \|U\| max | **2.981794e+07** | **1.133933e+03** |
| cells < 1 m/s | 72,218 (23.5 %) | 228,192 (**74.3 %**) |
| cells within 10 % of 83.9 m/s | 25 (0.0 %) | 37 (0.0 %) |

Read it as two facts, because it is two facts:

1. **The repair worked on its own target.** The peak cell speed fell by a factor
   of 26,000. The 3.2 um needles were genuinely what generated it. That is a
   real, verified improvement and the mesh is better for it.
2. **It did not produce a freestream.** 37 cells out of 307,169 lie within 10 %
   of 83.9 m/s — statistically nothing — and the median actually *fell*, with
   74 % of the domain now below 1 m/s. A field that is nearly at rest everywhere
   is not an external-aero starting condition.

`u-field-audit.py` returns exit 1, "NOT a freestream", in both cases. So the
sliver hypothesis is **refuted as an explanation**, not merely unsupported.

## 4. The boundary-condition A/B, and why it measured nothing

Three arms were run on the same mesh with different farfield treatments:

| arm | U farfield | p farfield | Continuity | Interp. velocity |
|---|---|---|---|---|
| inletOutlet | `inletOutlet` | `freestreamPressure` | 5.4885387e-07 | 2.013055e-09 |
| freestream | `freestream` | `freestreamPressure` | 5.4885387e-07 | 2.013055e-09 |
| fsfixedp | `freestream` | `fixedValue` | 5.4885387e-07 | 2.013055e-09 |

Identical to eight significant figures, and the written `0/U` files are
identical too (min 5.802071e-08, p01 7.701998e-02, median 1.538215, p99
1.174133e+01, max 2.615726e+03, 74,104 cells below 1 m/s in all three).

Identical output from three different input decks is not a physical result. It
means the thing being varied is not an input. Reading
`applications/solvers/basic/potentialFoam/potentialFoam.C` says exactly that:

```
#include "createFields.H"
MRF.makeRelative(phi);
adjustPhi(phi, U, p);
while (potentialFlow.correctNonOrthogonal())
{
    fvScalarMatrix PhiEqn
    (
        fvm::laplacian(dimensionedScalar("1", dimless, 1), Phi)
     == fvc::div(phi)
    );
    PhiEqn.setReference(PhiRefCell, PhiRefValue);
    PhiEqn.solve();
    if (potentialFlow.finalNonOrthogonalIter())
    {
        phi -= PhiEqn.flux();
    }
}
U = fvc::reconstruct(phi);
U.correctBoundaryConditions();
```

`U` is constructed at the end from `phi` and written out. The solve is driven by
**`phi`**, and `createPhi.H` says where `phi` comes from: *"Generated from p (if
present) or U if not present"*.

## 5. The open defect, stated precisely

The case directory inherited a `0/phi` written by the earlier poisoned run. If
that file is present, `potentialFoam` reads it as the starting flux instead of
deriving a fresh one, so every subsequent run — welded mesh or not, any
boundary condition — starts from the same bad field and converges to a different
bad field.

That is why the three arms are identical: they shared the same `0/phi`. It is
also the standing explanation for the welded run's unchanged verdict.

The next experiment is therefore one line of file management, not another
physics case: **delete `0/phi` (and any `0/Phi`) so the potential is regenerated
from a clean `U`, then re-measure with `u-field-audit.py`.** Until that is done,
no statement about this mesh's suitability for external aero can be made either
way — including any statement that the mesh is at fault.

## 6. What is now established, and what is not

Established by measurement:

* the six 3.2 um slivers are real, are located at one surface point, and are
  caused by two unmerged marching-cubes vertices;
* they can be removed by moving one interior node 0.40 mm, with no surface
  displacement, no cell count change, and no volume change beyond 2.8e-14 m3;
* removing them cuts the peak spurious cell speed from 2.98e7 to 1.13e3 m/s;
* `potentialFoam`'s `U` boundary conditions cannot steer the solve, because `U`
  is an output field;
* the starting field on both meshes is not a freestream.

Not established:

* whether the mesh is fit for a drag polar (the starting-field question comes
  first and is unresolved);
* y+ on the aircraft wall — never measured;
* the cause of the two flat cells 202471 and 195590, which survive this repair
  and are unrelated to the slivers;
* any CL or CD for this airframe.

## Provenance

`gripen_aero_volume_welded.msh` produced on the Windows side by gmsh 4.10.0.
`potentialFoam` run inside WSL Ubuntu 24.04, OpenFOAM 2406, single rank, in
`/root/aero/gripen_welded`. Logs saved to `C:\kictmp\u_dump\` as `welded_U`,
`arm_inletOutlet_U`, `arm_freestream_U`, `arm_fsfixedp_U` and `0_U`; every number
in §3 and §4 was re-measured from those files with `u-field-audit.py`, not
recalled from console output.
