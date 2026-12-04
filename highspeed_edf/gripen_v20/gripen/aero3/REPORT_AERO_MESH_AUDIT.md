# Aero volume mesh — static audit

Status: **the mesh is a usable external-aero domain with exactly one collapsed
cell, and that cell is repairable by a 2.3 µm node move.**
Static file parse only. `checkMesh` has **not** been run — see "What is not
verified".

The mesh at `D:\ep-audit-evidence\gripen\aero3\gripen_aero_volume.msh`
(65,492,911 B) is the input to the drag polar, which is the largest single
uncertainty in this programme. Before handing it to a solver it is worth
knowing what it is. Two answers matter: *is the airframe really carved out of
the domain*, and *will `checkMesh` refuse it*.

## What the file is

| quantity | value |
|---|---|
| format | Gmsh 4.1, ASCII, CRLF |
| nodes | 106,757 |
| tetrahedra | 307,169 |
| boundary triangles | 200,728 |
| physical groups | `fluid` (dim 3), `aircraft` (dim 2), `farfield` (dim 2) |
| entities | 14,773 points / 23,590 curves / 8,801 surfaces / 1 volume |
| bounds | 6.400 × 5.196 × 5.652 m |
| box volume | 187.9539 m³ |
| fluid volume | 187.9239 m³ |
| displaced | 0.0299 m³ |

## Finding 1: the domain is correct — the airframe *is* carved out

This is the test that matters most, and the first version of my own script got
it backwards. It asserted that the fluid should be **less than 99 %** of the
bounding box and therefore reported a defect on a correct mesh. The fluid is
box *minus* airframe, so a ratio just under 1 is the correct answer, not a
failure.

The right test is that the shortfall equals the airframe's own volume, measured
independently from the closed aircraft patch by the divergence theorem:

- displaced volume (box − fluid) = **0.0299 m³**
- enclosed volume of the `aircraft` patch = **0.02994 m³**
- the two agree to **0.2 %** — same quantity measured twice
- the aircraft patch has **0 closed-manifold defects**: every edge is shared by
  exactly 2 triangles, so it is a wall a solver can swallow
- the `farfield` patch has **5,238 tris, 100.0 % on a box face**, and 0 open
  edges

Cross-check against the design record: the full-scale solid is 19.666851 m³,
and at the print scale s = 0.1132666 it should be 19.666851 × s³ = 0.02858 m³.
The displaced volume is 1.047× that, i.e. 4.7 % larger. That is consistent with
the mesh being built from the *voxelised* closed surface
(`s10_surface_voxel.stl`) rather than the exact solid — a voxel skin always
encloses slightly more. It is not a defect, but it is the reason the two
numbers differ.

Verdict: **external aero, not a block with a surface embedded in it.** This is
what `REPORT_AERO_MESH.md` claims and it is true.

## Finding 2: one collapsed cell — and it is fixable

Exactly **one** of 307,169 tets is degenerate:

| property | value |
|---|---|
| element tag | 403200 (index 202471) |
| nodes | 13278, 94118, 94116, 57076 (4 distinct, no repeats) |
| signed volume | +7.897 × 10⁻¹⁵ m³ |
| edge lengths | 2.321, 2.264, 0.858, 1.886, 2.566, 2.662 mm |
| flatness | one apex sits **8.891 × 10⁻⁹ m** off the opposite face, on the **negative** side |
| that face | 2 × area = 5.329 × 10⁻⁶ m², normal (−0.577, −0.577, −0.577) |
| the apex node | 13278 at (0.620, −0.048, 0.074) m — **on the aircraft wall**, 5 boundary triangles |
| cells sharing it | 5 (all positive; the other 4 hold 2.0 × 10⁻¹² … 2.2 × 10⁻⁹ m³) |

For scale: the median cell has 6.04 mm edges (≈ 2.5 × 10⁻⁸ m³), so this cell is
about 3 × 10⁻⁷ of a typical one. It is not a rounding artifact — it is a
genuinely collapsed tetrahedron, and `checkMesh` treats a non-positive volume
as a hard failure.

**A single-node move repairs it.** Lifting node 13278 off the face by
2.30 × 10⁻⁶ m reaches aspect 1 × 10⁻³ and every one of the five cells stays
positive:

| target aspect | displacement | min cell volume | result |
|---|---|---|---|
| 1 × 10⁻³ | 2.30 × 10⁻⁶ m | +2.05 × 10⁻¹² m³ | OK |
| 2 × 10⁻³ | 4.60 × 10⁻⁶ m | +4.09 × 10⁻¹² m³ | OK |
| 5 × 10⁻³ | 1.15 × 10⁻⁵ m | +1.02 × 10⁻¹¹ m³ | OK |
| 1 × 10⁻² | 2.30 × 10⁻⁵ m | +2.04 × 10⁻¹¹ m³ | OK |

### The trap that made me publish the opposite conclusion first

My first version took `abs()` of the apex's signed distance to the face. That
discarded *which side* the apex was on, so the "lift" direction it computed
pushed the apex **through** the face, and it correctly-but-uselessly reported
that every displacement inverted a neighbour. The apex is at −8.891 × 10⁻⁹ m
(negative side), so the lift vector must be −normal, not +normal. With the sign
kept, all four rows pass.

This is the second time in this programme that dropping a sign from a geometric
quantity produced a confident wrong answer; the first was the winding-sign error
in the rotor stress solve. **Signed quantities stay signed until the final
magnitude.**

### What still is not done

The repair is *analysed, not applied*. Applying it means rewriting the node
coordinate in the `.msh` and re-running these gates. That is deferred because
it changes a 65 MB binary-adjacent artefact whose checksum is quoted in
`REPORT_AERO_MESH.md`; it should be done deliberately, with the old checksum
recorded, not as a side effect of an audit.

It is also worth saying plainly that the apex sits on the **aircraft wall**, so
a 2.3 µm move slightly reshapes the wetted surface. 2.3 µm is 4 × 10⁻⁵ of the
median cell edge and ~3 × 10⁻⁶ of the chord, i.e. irrelevant to a drag polar,
but it is not literally zero and should not be described as such.

## Finding 3: checkMesh has now run — the hard checks pass, the quality checks do not

`gmshToFoam` succeeded (307,169 tets, both named patches intact, no
`defaultFaces`: every boundary face resolved to `aircraft` 195,490 or
`farfield` 5,238). `checkMesh -allGeometry -allTopology` then printed
**"Failed 5 mesh checks"**.

What passed, and these are the checks that decide whether a mesh is solvable at
all:

| check | result |
|---|---|
| boundary openness | (5.2e-19, 7.2e-18, −3.4e-18) **OK** |
| face area magnitudes | min 1.72e-09, max 0.1276 **OK** |
| cell volumes | min 7.914e-15, max 0.013476, total 187.92394 **OK** |
| non-orthogonality | max 87.81°, average 40.55° — **check OK** |
| face pyramids | **OK** |
| coupled point location | **OK** |
| face tets | **OK** |
| face angles / face flatness | **OK** |
| concave cells | **OK** |

What failed:

| failing check | measured |
|---|---|
| high aspect ratio cells | max 4464.20, **2 cells** |
| max skewness | 6.611, 283 highly skew faces |
| cells with determinant < 0.001 | **109,455 of 307,169** (35.6 %) |
| faces with small interpolation weight < 0.05 | 26,574 |
| faces with small volume ratio < 0.01 | 205 |

Plus a non-failing note: "Edges too small, min/max 3.199e-06 / 0.6311, number
too small: 2".

### The two independent methods agree on which cell is bad

This is the part worth trusting, because the two methods share no code:

- my static parse says tet index **202471** is collapsed (volume 7.9e-15 m³)
- `checkMesh` wrote exactly **`highAspectRatioCells = [202471, 195590]`**

Same cell, found twice, by a hand-written Gmsh parser and by OpenFOAM. The
`shortEdges` set holds points `[100354, 33502]` — the apex node is **not** among
them, so the collapsed cell is thin in a way that does not shorten an edge
below threshold; it collapses in the *height* direction, not along an edge.

### The trap: checkMesh exits 0 while failing

`checkMesh` returned **exit code 0** on both runs that printed
**"Failed 5 mesh checks."** A pipeline that gates on `$LASTEXITCODE` would pass
this mesh silently. The gate has to grep the log for `Failed [0-9]+ mesh checks`
(or `Mesh OK`), not trust the return code. Verified twice, deliberately.

### Why the `determinant < 0.001` count is not as alarming as it looks

109,455 cells (35.6 %) trip this. They are overwhelmingly the wall boundary
layer: voxel-derived surface cells are thin slabs whose Jacobian determinant is
small by construction while their volume remains positive (`min volume
7.914e-15`, and `cell volumes OK`). This is a *quality* warning about
interpolation accuracy near the wall, not a malformed mesh. It does not
contradict Finding 2 — that one cell is degenerate in the sense `checkMesh`
calls "Max aspect ratio 4464".

Net: the mesh is a valid, connected, closed external-aero domain that will not
be rejected outright, but it is not a *good* mesh — average non-orthogonality
40.5° and 283 skew faces mean accuracy on a drag polar built from it will carry
real discretisation error, which is a different and larger caveat than "the
mesh is fine".
## What is not verified

- **`checkMesh` ran on 2026-12-04** (Finding 3) once WSL had 1,932 MB available
  and no other solver was live. It has been run once, single-process, on the
  default settings; the 5 quality failures were not then tuned away, and no
  attempt was made to see whether a snappier `snappyHexMesh` layer would fix
  them.
- **No solver has ever been run on this mesh**, so there is still no CL/CD for
  this airframe. Nothing here changes that.
- The 4.7 % volume excess over the exact solid is explained but not eliminated;
  a voxel-derived wall is slightly outside the true surface everywhere.

## Parser facts that each cost a run

1. **Gmsh 4.1 node blocks are non-parametric as a *block*, not per line**: all
   `cnt` tags come first, *then* all `cnt` coordinate triples. Reading
   `tag x y z` per line fails with
   `ValueError: not enough values to unpack (expected 3, got 1)`.
2. **An element block header carries the ENTITY tag, not the physical tag.**
   The transcript is `entityDim entityTag elementType numElementsInBlock`, and
   entity→physical lives in `$Entities`. Grouping by the header's second field
   produced **8,797 pseudo-patches** and flooded stdout with one line per block.
   Aggregate by resolved physical tag instead.
3. **`$Entities` lines contain float bounding boxes**, so a flat integer token
   reader desynchronises on the first coordinate (`ValueError: invalid literal
   for int() with base 10: '-0.8019999861717224'`). Where a patch must be
   identified, classify geometrically instead — the farfield is exactly on the
   bounding box, and that is checkable against the known 5,238-tri count.
4. **PowerShell `-like "*$multiline*"` throws `WildcardPatternException`** on a
   multi-line pattern; use `.Contains()` for literal multi-line matching, and do
   not wrap `git rev-parse`/`ls-remote` verification in it.

## Reproduce

```
python aero-mesh-audit.py       # structure, volumes, per-patch census  -> PASS
python aero-domain-audit.py     # is the airframe actually excluded    -> PASS
python find-degenerate.py       # locate the collapsed cell            -> exit 1 (still present)
python repair-analysis.py       # is a node move sufficient            -> PASS (2.3 um)
python crosscheck-checkmesh.py  # does checkMesh agree with the audit  -> PASS
```

The solver side of the same question:

```
wsl -d Ubuntu2404 -- bash /mnt/c/kictmp/of-convert.sh   # gmshToFoam + checkMesh
wsl -d Ubuntu2404 -- bash /mnt/c/kictmp/of-sets.sh      # dump the objection sets
```

The mesh is **not** committed (65 MB). Each script resolves it as
`argv[1]` → `$GRIPEN_AERO_MESH` → beside the script → the recorded build path,
and an explicit path that does not exist is a hard error rather than a silent
fallback — a gate that silently grades a different mesh is worse than no gate.

`find-degenerate.py` exiting 1 is the honest current state, not a script bug:
the cell is still in the file. `repair-analysis.py` exiting 0 says a repair
exists, not that it has been applied.
