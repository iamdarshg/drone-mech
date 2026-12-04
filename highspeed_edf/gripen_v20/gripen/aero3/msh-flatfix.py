"""Repair the two flat (coplanar) cells, minimally and verifiably.

Two distinct defects live in this mesh and they must not be confused:

  A. six needle tets with a 3.2 um edge  -> fixed by msh-weld.py (surface unchanged)
  B. two wafer tets whose four points are coplanar to measurable precision
        index 202471: V 7.896505e-15, edges 0.858-2.662 mm
        index 195590: V 1.250981e-14, edges 1.886-3.266 mm
     Their edges are ordinary; the THICKNESS collapsed. 3V/A of each one's largest
     face is 0.000 um. Both largest-face normals are (0.577, 0.577, 0.577) - the
     cube diagonal, i.e. the marching-cubes gradient direction at a voxel corner.

This script repairs B. Method, and why it is the only open one:

  delete  - opens a hole in the fluid; the patch face count stops matching.
  merge   - collapses the wafer to a plane; neighbours degenerate.
  MOVE    - lift the apex off the opposite face along its normal until the cell
            has a target aspect. Conformal, minimal, and every cell sharing the
            moved node is re-checked. repair-analysis.py proved the move keeps
            every neighbour positive at all four target aspects (1e-3 .. 1e-2).

The apex of each wafer sits on the aircraft wall, so the move reshapes the wetted
surface by ~2.3 um = 4e-5 of the median cell edge. That is irrelevant to a polar
but it is not zero, and it is reported rather than hidden.

Identity warning, which cost a wrong reading once: checkMesh's cell numbers are
0-based POSITIONS in the element list. The mesh file's $Elements tags are NOT
those numbers (tags run 200729..507897, not sequential), so `tag - 1` indexing
silently returns a healthy cell. This script addresses cells by recomputing volume
and matching by value, then asserts the position matches what the report claims.
"""
import sys
import numpy as np
import gmsh

SRC = (sys.argv[1] if len(sys.argv) > 1
       else r"D:\ep-audit-evidence\gripen\aero3\gripen_aero_volume_welded.msh")
DST = (sys.argv[2] if len(sys.argv) > 2
       else r"D:\ep-audit-evidence\gripen\aero3\gripen_aero_volume_flatfix.msh")

# The two cells, identified by the volume the report quotes. Matching by VALUE
# rather than by position or tag is what makes the identification checkable.
TARGETS = [
    dict(pos=202471, vol=7.896505e-15),
    dict(pos=195590, vol=1.250981e-14),
]
TARGET_ASPECT = 1e-3          # apex height / sqrt(face area)


def tet_vol(p):
    a, b, c, d = p[:, 0], p[:, 1], p[:, 2], p[:, 3]
    return np.abs(np.einsum("ij,ij->i", b - a, np.cross(c - a, d - a))) / 6.0


gmsh.initialize()
gmsh.option.setNumber("General.Terminal", 0)
gmsh.open(SRC)
ntags, ncoords, _ = gmsh.model.mesh.getNodes()
tags_n = np.asarray(ntags, dtype=np.int64)
xyz = ncoords.reshape(-1, 3).copy()
tag2idx = {int(t): i for i, t in enumerate(tags_n)}

etypes, etags_l, enodes_l = gmsh.model.mesh.getElements(3)
ti = list(etypes).index(4)
tets = enodes_l[ti].reshape(-1, 4).astype(np.int64)
vol = tet_vol(xyz[[tag2idx[int(t)] for t in tets.ravel()]].reshape(-1, 4, 3))
print(f"cells {len(tets)}  nodes {len(tags_n)}  min V {vol.min():.6e}  "
      f"median {np.median(vol):.6e}")

# which node tags are on the aircraft surface (physical group 2, tag 2)
surf_tags = set()
for ent in gmsh.model.getEntitiesForPhysicalGroup(2, 2):
    t2, _, n2 = gmsh.model.mesh.getElements(2, ent)
    for et, ns in zip(t2, n2):
        if et == 2:
            surf_tags.update(int(t) for t in ns)
print(f"aircraft surface nodes: {len(surf_tags)}")

node_use = {}
for ci in range(len(tets)):
    for t in tets[ci]:
        node_use[int(t)] = node_use.get(int(t), 0) + 1

moved = {}
print()
for spec in TARGETS:
    pos, want = spec["pos"], spec["vol"]
    # 1. confirm the position label is honest
    got = vol[pos]
    if abs(got - want) / want > 1e-3:
        print(f"FAIL position {pos} has V {got:.6e}, expected {want:.6e}; "
              f"the position label does not match the value")
        raise SystemExit(2)

    e = xyz[[tag2idx[int(t)] for t in tets[pos]]]
    # 2. find the apex: the vertex furthest from the face of the other three
    best = None
    for omit in range(4):
        idx = [q for q in range(4) if q != omit]
        q = e[idx]
        nrm = np.cross(q[1] - q[0], q[2] - q[0])
        a2 = np.linalg.norm(nrm)
        if a2 == 0:
            continue
        hs = float(np.dot(e[omit] - q[0], nrm / a2))
        if best is None or a2 > best[1]:
            best = (abs(hs), a2, omit, nrm / a2, hs)
    h, a2, apex_local, nrm, h_signed = best
    apex_tag = int(tets[pos, apex_local])
    # signed: lift must move the apex AWAY from the face, never through it
    lift = nrm if h_signed >= 0 else -nrm
    need = TARGET_ASPECT * np.sqrt(a2)
    delta = need - h

    share = np.where((tets == apex_tag).any(axis=1))[0].tolist()
    print(f"cell pos {pos}: apex node {apex_tag} at {np.round(e[apex_local], 6).tolist()}")
    print(f"  V {got:.6e}  height {h*1e6:.3f} um  face area {a2/2:.6e} m2  "
          f"signed {h_signed:+.3e}")
    print(f"  on aircraft surface: {apex_tag in surf_tags}  "
          f"cells sharing node: {len(share)}  current aspect {h/np.sqrt(a2):.3e}")
    print(f"  move {delta*1e6:.3f} um along {np.round(lift,4).tolist()} -> "
          f"aspect {TARGET_ASPECT:.0e}")

    if apex_tag in moved:
        print(f"  note: node already moved by an earlier target; skipping")
        continue

    # 3. re-check EVERY cell that shares the node, before committing
    newp = xyz[[tag2idx[int(t)] for t in tets[share].ravel()]].reshape(-1, 4, 3)
    for k, cell in enumerate(share):
        m = np.where(tets[cell] == apex_tag)[0][0]
        newp[k, m] = newp[k, m] + lift * delta
    nv = tet_vol(newp)
    worst = float(nv.min())
    print(f"  neighbours after move: min volume {worst:+.6e} m3  "
          f"(was {vol[share].min():+.6e})  {'OK' if worst > 0 else 'INVERTS A NEIGHBOUR'}")
    if worst <= 0:
        print(f"FAIL the move inverts a neighbour; refusing")
        raise SystemExit(1)
    moved[apex_tag] = (xyz[tag2idx[apex_tag]] + lift * delta, delta, pos,
                       apex_tag in surf_tags)

print(f"\nmoving {len(moved)} nodes")
for t, (newp, d, pos, ons) in moved.items():
    print(f"  node {t}: {d*1e6:.3f} um  for cell pos {pos}  on surface={ons}")
    gmsh.model.mesh.setNode(t, newp.tolist(), [])
gmsh.write(DST)
gmsh.finalize()
print(f"wrote {DST}")

# --- prove it by reloading what was written -------------------------------------
gmsh.initialize()
gmsh.option.setNumber("General.Terminal", 0)
gmsh.open(DST)
n2, c2, _ = gmsh.model.mesh.getNodes()
xyz2 = c2.reshape(-1, 3)
map2 = {int(t): i for i, t in enumerate(np.asarray(n2, dtype=np.int64))}
ty2, _, en2 = gmsh.model.mesh.getElements(3)
tets2 = en2[list(ty2).index(4)].reshape(-1, 4).astype(np.int64)
v2 = tet_vol(xyz2[[map2[int(t)] for t in tets2.ravel()]].reshape(-1, 4, 3))

print(f"\n=== reloaded from disk ===")
print(f"  cells            : {len(tets2)}  (was {len(tets)})")
print(f"  min volume       : {v2.min():.6e}  (was {vol.min():.6e})")
print(f"  below 1e-12      : {int((v2 < 1e-12).sum())}  (was {int((vol < 1e-12).sum())})")
print(f"  below median/1e3 : {int((v2 < np.median(v2)/1e3).sum())}")
print(f"  total volume     : {v2.sum():.6f}  (was {vol.sum():.6f})")
dv = v2.sum() - vol.sum()
print(f"  volume change    : {dv:+.6e} m3 = {dv/vol.sum()*100:+.8f} %")
print(f"  no inverted cells: {bool((v2 > 0).all())}")

# the two targets must now be real tets
ok_flat = True
for spec in TARGETS:
    pos = spec["pos"]
    e = xyz2[[map2[int(t)] for t in tets2[pos]]]
    best = None
    for omit in range(4):
        idx = [q for q in range(4) if q != omit]
        q = e[idx]
        nrm = np.cross(q[1] - q[0], q[2] - q[0])
        a2 = np.linalg.norm(nrm)
        if a2 and (best is None or a2 > best[1]):
            best = (abs(float(np.dot(e[omit] - q[0], nrm / a2))), a2)
    h, a2 = best
    asp = h / np.sqrt(a2)
    print(f"  cell pos {pos}: V {v2[pos]:.6e}  height {h*1e6:.3f} um  aspect {asp:.3e}")
    if asp < 0.5 * TARGET_ASPECT:
        ok_flat = False

surf_moved = sum(1 for _, _, _, ons in moved.values() if ons)
print(f"\nVERDICT: {'REPAIR VALID' if (ok_flat and (v2 > 0).all()) else 'REPAIR FAILED'}")
if not (ok_flat and (v2 > 0).all()):
    raise SystemExit(1)
if surf_moved:
    dmax = max(d for _, d, _, ons in moved.values() if ons)
    print(f"CAVEAT: {surf_moved} of {len(moved)} moved nodes lie on the aircraft wall, so")
    print(f"  the wetted surface shifts by up to {dmax*1e6:.2f} um at those points,")
    print(f"  which is {dmax/np.cbrt(np.median(vol)):.2e} of the median cell edge.")
    print(f"  Report this with any drag number derived from the mesh.")
raise SystemExit(0)
