"""What is the aircraft surface doing at (-0.134, -0.040, 0.116)?

msh-singularity.py found the potentialFoam blow-up sits on a local pinch: six
cells within 1.7 mm of that point have volumes 7.4e-13 to 2.3e-12 m3, ranked 3rd
to 8th smallest in the whole 307,169-cell mesh, while the two smallest cells
(202471, 195590) are elsewhere entirely (x ~ +0.62 and +0.74).

So this is a SECOND, separate defect. The question is what produced it. Candidates:

  * local over-refinement - the marching-cubes + classifySurfaces (curve 0.3 /
    surface 1.0) split the surface into many tiny triangles at a sharp feature
  * a genuine physical feature - a probe, hinge, or intake lip that is only a few
    millimetres across, in which case the mesh is right and the pitch is wrong
  * a surface self-touch - two sheets meeting almost tangentially, which
    marching cubes resolves as a row of slivers

The measurement: all aircraft triangles within 5 mm, their count, area
distribution, and the local surface's "thickness" via the spread of the normal
directions. A physical feature has consistent normals; a pinch or a self-touch has
wildly varying ones.
"""
import gmsh
import numpy as np

MSH = r"D:\ep-audit-evidence\gripen\aero3\gripen_aero_volume.msh"
P = np.array([-0.1338, -0.0398, 0.1156])
RADII = (0.002, 0.005, 0.010)

gmsh.initialize()
gmsh.option.setNumber("General.Terminal", 0)
gmsh.open(MSH)

ntags, ncoords, _ = gmsh.model.mesh.getNodes()
xyz = ncoords.reshape(-1, 3)
tag2idx = {int(t): i for i, t in enumerate(ntags)}

ents = gmsh.model.getEntitiesForPhysicalGroup(2, 2)
tris = []
for ent in ents:
    types, _, nodes = gmsh.model.mesh.getElements(2, ent)
    for et, ns in zip(types, nodes):
        if et == 2:
            tris.append(ns.reshape(-1, 3))
tris = np.vstack(tris).astype(np.int64)
vidx = np.array([tag2idx[int(t)] for t in tris.ravel()], dtype=np.int64).reshape(-1, 3)
v0, v1, v2 = xyz[vidx[:, 0]], xyz[vidx[:, 1]], xyz[vidx[:, 2]]

cent = (v0 + v1 + v2) / 3.0
area = 0.5 * np.linalg.norm(np.cross(v1 - v0, v2 - v0), axis=1)
nrm = np.cross(v1 - v0, v2 - v0)
nl = np.linalg.norm(nrm, axis=1)
good = nl > 0
unit = np.zeros_like(nrm)
unit[good] = nrm[good] / nl[good, None]

d = np.linalg.norm(cent - P, axis=1)
print(f"aircraft triangles: {len(tris)}   median area {np.median(area):.4e} m2")
print(f"median edge length over the whole surface: "
      f"{np.median(np.linalg.norm(v1 - v0, axis=1)) * 1000:.3f} mm\n")

for R in RADII:
    sel = d < R
    k = int(sel.sum())
    if k == 0:
        print(f"within {R*1000:.0f} mm: no triangles")
        continue
    a = area[sel]
    u = unit[sel & good]
    # consistency of direction: 1.0 = all parallel, 0.0 = isotropic
    if len(u) > 1:
        m = u.mean(axis=0)
        coherence = float(np.linalg.norm(m))     # |mean unit vector|
    else:
        coherence = 1.0
    print(f"within {R*1000:.0f} mm: {k:6d} triangles, "
          f"area total {a.sum()*1e6:9.4f} mm2, min {a.min()*1e6:.6f} "
          f"median {np.median(a)*1e6:.4f} max {a.max()*1e6:.4f} mm2, "
          f"normal coherence {coherence:.3f}")

# The smallest triangles on the whole surface: are they clustered here?
order = np.argsort(area)
print("\nsmallest 10 aircraft triangles overall:")
print(f"{'rank':>5} {'area mm2':>11} {'x':>9} {'y':>9} {'z':>9} {'dist mm':>9}")
for r, i in enumerate(order[:10]):
    print(f"{r+1:5d} {area[i]*1e6:11.6f} {cent[i,0]:9.4f} {cent[i,1]:9.4f} "
          f"{cent[i,2]:9.4f} {d[i]*1000:9.3f}")

within5 = int((d < 0.005).sum())
frac = within5 / len(tris)
print(f"\ntriangles within 5 mm: {within5} = {frac*100:.3f} % of the surface")
sel5 = d < 0.005
if within5:
    print(f"their share of the total surface area: "
          f"{area[sel5].sum()/area.sum()*100:.4f} %")
    print(f"their largest triangle is {area[sel5].max()*1e6:.5f} mm2 "
          f"(global median {np.median(area)*1e6:.5f} mm2)")

gmsh.finalize()
