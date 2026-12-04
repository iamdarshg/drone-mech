"""Is the aircraft patch a closed, consistently wound surface?

checkMesh's "boundary openness" test only inspects the OUTER domain boundary. If
the aircraft surface has a hole, gmsh still happily meshes a valid fluid volume
(the gap simply joins the aircraft region to the fluid), checkMesh reports the
domain closed and passes, and simpleFoam then drives flow through the breach -
which looks exactly like what is happening (continuity sum local 4336 m3/s at
t=2, 147 bounding-k events).

Two measurements settle it:
  1. every edge of the aircraft surface must be shared by exactly 2 triangles
  2. the enclosed volume by the divergence theorem must be ~0.028579 m3
     (the printed solid at scale 0.1132666^3 = 19.666851 * 0.00145290)
Winding matters for (2), so it is also a winding check.
"""
import gmsh
import numpy as np

MSH = r"D:\ep-audit-evidence\gripen\aero3\gripen_aero_volume.msh"
EXPECT_VOL = 0.028579

gmsh.initialize()
gmsh.option.setNumber("General.Terminal", 0)
gmsh.open(MSH)

# node tags and coordinates
ntags, ncoords, _ = gmsh.model.mesh.getNodes()
ntags = ntags.astype(np.int64)
xyz = ncoords.reshape(-1, 3)
tag2idx = {int(t): i for i, t in enumerate(ntags)}

# aircraft = dim 2, physical tag 2
ents = gmsh.model.getEntitiesForPhysicalGroup(2, 2)
tris = []
for ent in ents:
    types, _, nodes = gmsh.model.mesh.getElements(2, ent)
    for et, ns in zip(types, nodes):
        if et != 2:
            continue
        tris.append(ns.reshape(-1, 3))
tris = np.vstack(tris).astype(np.int64)
print(f"aircraft triangles: {len(tris)}  (checkMesh reported 195490 as startFace, "
      f"so this should be the same order)")
print(f"entities on the aircraft group: {len(ents)}")

# map global node tags -> local index array
vidx = np.array([tag2idx[int(t)] for t in tris.ravel()], dtype=np.int64).reshape(-1, 3)

# --- 1. closedness: every edge exactly twice ---
e = np.vstack([vidx[:, [0, 1]], vidx[:, [1, 2]], vidx[:, [2, 0]]])
e.sort(axis=1)
key = e[:, 0].astype(np.int64) * (len(xyz) + 1) + e[:, 1]
uniq, counts = np.unique(key, return_counts=True)
bad = counts != 2
print("\nedge multiplicity:")
print(f"  unique edges      : {len(uniq)}")
print(f"  edges seen once   : {int((counts == 1).sum())}   <- holes/boundary")
print(f"  edges seen twice  : {int((counts == 2).sum())}   <- correct")
print(f"  edges seen 3+     : {int((counts >= 3).sum())}   <- non-manifold")

if (counts == 1).any():
    once = uniq[counts == 1]
    a = once // (len(xyz) + 1)
    b = once % (len(xyz) + 1)
    pa, pb = xyz[a], xyz[b]
    L = np.linalg.norm(pa - pb, axis=1)
    print(f"  boundary edge length: min {L.min()*1000:.4f} max {L.max()*1000:.4f} mm")
    print(f"  sample vertices (m): {pa[0]}, {pb[0]}")

# --- 2. enclosed volume (divergence theorem), and area ---
p0, p1, p2 = xyz[vidx[:, 0]], xyz[vidx[:, 1]], xyz[vidx[:, 2]]
vol6 = np.einsum("ij,ij->i", p0, np.cross(p1, p2))
vol = vol6.sum() / 6.0
area = 0.5 * np.linalg.norm(np.cross(p1 - p0, p2 - p0), axis=1).sum()
print("\nenclosed volume by divergence theorem:")
print(f"  signed volume  = {vol:+.6f} m3")
print(f"  expected       = {EXPECT_VOL:+.6f} m3  (solid at s=0.1132666)")
print(f"  ratio          = {vol / EXPECT_VOL:+.4f}   (should be +1.0000)")
print(f"  wetted area    = {area:.4f} m2")

# per-triangle orientation sanity: degenerate triangles
tri_area = 0.5 * np.linalg.norm(np.cross(p1 - p0, p2 - p0), axis=1)
print(f"\ntriangle areas: min {tri_area.min():.3e} max {tri_area.max():.3e} m2")
print(f"  triangles below 1e-12 m2: {int((tri_area < 1e-12).sum())}")

gmsh.finalize()