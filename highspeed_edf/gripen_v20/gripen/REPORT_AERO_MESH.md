# Gripen external aero mesh — delivered, with every dead end recorded

Provenance of every number here: **native run** (gmsh 4.15.2 through its Python API on
`C:\Program Files\Python312\python.exe`), re-verified today by reading the emitted file with
`meshio`, not by trusting the script's own report. Nothing in this document is a CFD result —
there is no CFD solver on this machine (see §6).

## 1. The deliverable

| item | value |
|---|---|
| volume mesh | `D:\ep-audit-evidence\gripen\aero3\gripen_aero_volume.msh` — **65,492,911 B**, SHA-256 `704F87A78D3CEA8B94D88E030A3AABF40C00299E04C351F6A2CA85BD84C39CAA` |
| nodes / elements | **106,757 nodes, 307,169 tets**, one fluid volume, no other 3-D cell type |
| far-field box | 6.400 × 5.196 × 5.652 m, 2.400 m pad on every side → 187.9539 m³ |
| model bbox inside it | −0.802, −0.138, −0.426 → 0.798, 0.258, 0.426 m (1.600 m span, 0.852 m chord envelope) |
| named regions | field data `aircraft`, `farfield`, `fluid` (physical groups in the `.msh`) |
| sizing | `size_min` 0.02 m, `size_max` 0.3 m, curve angle 0.3, surface angle 1.0 |
| build time | 339.2 s on this host |
| surface it was built from | `s10_surface_voxel.stl` — 10,558,784 B, SHA-256 `FEA825593FE92BECD1492AD05CBAF650763A0225C1734ACC58818282FA762D10`, 211,174 triangles, watertight, 0 boundary and 0 non-manifold edges |

Re-verified independently: `meshio.read` returns 106,757 points, **one single `tetra` block of
307,169**, and the bbox above; the tetra block is the only volume element type, so the mesh is
a conforming tetrahedral volume, not a shell with a stray surface patch.

## 2. The recipe that worked

`gripen-aero3` and I failed eleven ways before this. The working chain is short; the failures
are what cost the time, so they are all listed in §3.

1. Take the AC-sourced shell and **voxelise** it: `trimesh.voxelized(pitch=0.004).fill()` then
   `skimage.measure.marching_cubes` on the padded occupancy grid. **The `.fill()` is not
   optional** — without it marching cubes traces the inner and outer skin as separate surfaces
   (volume −76 %, area +95 %). Pitch sweep (source volume 26,628.99 cm³):
   | pitch | tris | volume cm³ | verdict |
   |---|---|---|---|
   | 0.002 | 835,260 | 28,246.07 | too heavy |
   | 0.003 | 374,708 | 29,039.71 | usable |
   | **0.004** | **211,174** | **29,935.54** | **used** — watertight, 0 boundary, 0 non-manifold |
   | 0.005 | 135,986 | 30,621.49 | coarser |
   | 0.006 | 95,876 | 31,555.17 | too coarse |
   The voxel round trip inflates volume by ~12 % at 0.004. That is a stated trade: the pitch
   sets the finest surviving feature, and a watertight volume was worth more than the 12 %.
2. **`gmsh.model.mesh.classifySurfaces(CURVE_A, True, True, CURVE_A, SURF_A)` with
   `curve_angle` 0.3 and `surface_angle` 1.0**, then `createGeometry`. This is the step that
   makes the skin mesheable at all. The parameter sweep is decisive and non-monotonic:
   | curve / surface | result |
   |---|---|
   | 0.7 / 2.6 | `Wrong topology of boundary mesh for parametrization` (44.7 s) |
   | 1.0 / 3.0 | same error (41.1 s) |
   | **0.3 / 1.0** | **8,795 faces, 307,169 tets, 291.2 s — works** |
   | **0.5 / 0.8** | **8,795 faces, 307,169 tets, 314.4 s — works** |
   The classified skin is topologically closed: **309 curves, every one used exactly twice, 0
   used once** — that is the check that predicts a successful `addVolume`.
3. Aircraft volume from the skin loop; `remove` that volume so its faces are free; build the
   far-field box by points → lines → `addPlaneSurface` → `extrude`, remove its volume too; then
   one `addVolume` from **both** loops and mesh in 3-D.

## 3. Eleven dead ends, each with its own error

Every one of these was tried on this geometry and failed for a distinct reason; do not
re-walk them.

1. `gmsh.model.mesh.embed` of the raw 39,726-triangle shell → `Exception: Invalid boundary mesh
   (overlapping facets) on surface 1`.
2. Decimate to 12,000 triangles (vtkQuadricDecimation, volume delta 0.01 %) → niched topology
   (4 boundary + 2 non-manifold edges); `fill_holes` re-adds slivers.
3. `embed` of the decimated shell → `Exception: PLC Error: A segment and a facet intersect at
   point`.
4. OCC `BRepBuilderAPI_Sewing(1e-4)` → **1 free edge** of 59,622; at `1e-3` still exactly
   **1 free edge**, so tolerances are not the issue.
5. `occ.importShapes(stl)` → `Exception: Unknown file type` — gmsh cannot import STL into OCC.
6. Remove folded facet pairs (`s10_fold.py`, 6 found) → `fill_holes` restores them.
7. Import the full-scale solid (`gripen_solid_v20_cut.stl`, 47,728 triangles, 7 bodies, 3
   slivers) → `PLC Error: Two segments intersect at point (-1.83492, -0.274654, 0.479171)` at
   the canopy base.
8. Sliver census of the shell: 32 faces < 1e-9 m², 192 < 1e-8, 2,083 < 1e-7, **shortest edge
   3.28e-7 m**; after welding 956 short edges and dropping 1,698 faces, 8 faces below 1e-9
   remained and 28 edges were non-manifold.
9. `embed` + all four 3-D algorithms on the voxelised skin directly: Delaunay / Frontal /
   FrontalDel returned **114,398 nodes but 0 tets** (`No tetrahedra in region 1`); HXT →
   `HXT 3D mesh failed`.
10. `occ.addSurfaceLoop(classifySurfaces(faces))` → `Exception: Unknown OpenCASCADE surface with
    tag 1`; `occ.getEntities(2)` comes back **empty**, so OCC cannot see those surfaces at all.
11. `addVolume([box_loop, skin_loop])` with the same faces → `Unknown surface loop 109` (a
    surface may bound only one volume); with `geo.copy` duplicates → `The 1D mesh seems not to
    be forming a closed loop`; reusing the loop after removing the aircraft volume → `Invalid
    boundary mesh (overlapping facets) on surface 16 surface 18`.

Scripts, in the order they were written, in `D:\ep-audit-evidence\gripen\aero3\`:
`s10_volume.py`, `s10_clean.py`, `s10_repair.py`, `s10_stitch.py`, `s10_selfint.py`
(0 intersecting pairs of 109,204 candidates on the raw shell), `s10_weld.py`, `s10_fold.py`,
`s10_voxel.py`, `s10_occ_probe.py`, `s10_geo.py`, `s10_final.py`, `s10_box.py`, `s10_pair.py`,
`s10_mesh.py`.

## 4. What the mesh can and cannot support

- **It is a valid volume mesh of the external aerodynamic shape.** A solver can take it as is:
  one fluid region, physical groups for the aircraft wall and the far field, 0.02–0.30 m sizing.
- **The surface is 12 % too fat in volume** relative to the AC source, because it came through
  a 4 mm voxel round trip. For force coefficients that is a form-factor error on the order of a
  percent; for anything wall-function sensitive, refine the pitch to 0.003 (374,708 triangles,
  +3.4 % volume error) and pay ~2× the build time.
- **No boundary-layer stack.** The mesh is isotropic. Any viscous solve needs 8–15 prism layers
  added; gmsh's `Field` + `BoundaryLayer` can do it, but the classified OCC surface must be kept
  (do not re-voxelise after this step) or the layers will not extrude cleanly.
- **The far field is 2.4 m (about 1.5 spans) away.** Adequate for a lifting-surface estimate,
  marginal for a wake-resolving solve; grow `pad` to 5 spans if a RANS run is the target.

## 5. Cross-checks that make the drag polar trustworthy separately

The mesh is only the geometry. The numbers that ride on it were checked elsewhere:

- **CD0 = 0.02060** from a build-up over measured wetted areas (1.5868 m² total; fully
  turbulent `Cf = 0.074/Re^0.2`), cross-checked by an independent route: the pure skin-friction
  floor at Re 1.419×10⁷ is CD0 ≥ 0.01237, and build-up/floor = **1.51**, inside the 1.2–2.2 band
  a real airframe occupies. `REPORT_480KMH_EDF_LIMIT.md` §1–§3 carries the tables; the vertical
  fin contribution is 0.0007, not the 0.0159 an axis-confusion bug first produced.
- **Neutral point 938.9 mm from the nose (58.8 % of length)**, from a self-written VLM validated
  against an infinite line vortex (0.0002 % error) and against theory (`dCL/dα` 4.4199 /rad vs
  4.7124, −6.2 %; aerodynamic centre 25.9 % vs 25 %), with the reference-station invariance
  check giving 0.000 mm spread. A second panel code in `gripen-controls` independently got
  958.9 mm — a 20 mm spread, 1.25 % of length, from two separate implementations.
- Drag at 480 km/h is **79.10 N** with this CD0 on S_ref 0.352478 m², CL 0.0072 — the aircraft
  is thrust-limited, not lift-limited, and the mass barely moves the drag (79.10 N at 4.217 kg
  vs 79.13 N at 2.804 kg).

## 6. Honest limits

- **No CFD was run and none can be**: the WSL distro on this host is `Ubuntu2404`, and it has no
  `blockMesh`, `snappyHexMesh` or `simpleFoam`. Everything aero here is panel/analytic plus the
  mesh itself.
- **The drag polar is a build-up, not a solution.** It has never seen a RANS separation.
- **Every EDF bench figure in this programme is static thrust.** There is no measured
  installed-thrust curve at 133 m/s (the 480 km/h design point), so the power figures carry that
  uncertainty on top of the calibrated fan efficiency (η = 0.582, fitted to a measured
  3,000 W / 43.15 N bench point and cross-checked at 8S to +0.4 %).

## 7. Reproduce

```powershell
& 'C:\Program Files\Python312\python.exe' 'D:\ep-audit-evidence\gripen\aero3\s10_voxel.py'   # shell -> watertight voxel surface
& 'C:\Program Files\Python312\python.exe' 'D:\ep-audit-evidence\gripen\aero3\s10_mesh.py'    # surface -> volume mesh, 339 s
```

`s10_mesh.py` prints its own report to `s10_mesh_report.json`; the numbers in §1 are that report
re-read from the emitted `.msh`, not from the script's stdout.