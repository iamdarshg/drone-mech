"""Is the potentialFoam singularity sitting on a degenerate mesh cell?

u-localise.py put all ten of the runaway velocity cells within ~4 mm of ONE point
on the aircraft surface, (-0.1338, -0.0398, 0.1156). Only 109 of 307,169 cells
exceed 1e3 m/s and every one is there. That is not a boundary-condition pattern -
a bad farfield treatment would smear over a face - it is a local surface feature.

Hypothesis: the marching-cubes isosurface pinched at that point, leaving a tet
with a tiny volume, and potentialFoam's gradient blows up across it. checkMesh
reported min cell volume 7.9137149e-15 m3 and 2 cells at aspect 4464.2.

This measures it: compute every tet's volume from the mesh, find the smallest,
and report how close they are to the singularity. If a degenerate cell sits
within a millimetre of (-0.1338, -0.0398, 0.1156), the two findings are connected
and the mesh has a local defect there, separate from the global 35.6 %
determinant problem.
"""
import gmsh
import numpy as np

MSH = r"D:\ep-audit-evidence\gripen\aero3\gripen_aero_volume.msh"
SING = np.array([-0.1338, -0.0398, 0.1156])

gmsh.initialize()
gmsh.option.setNumber("General.Terminal", 0)
gmsh.open(MSH)

ntags, ncoords, _ = gmsh.model.mesh.getNodes()
xyz = ncoords.reshape(-1, 3)
tag2idx = {int(t): i for i, t in enumerate(ntags)}

# the single 3-D entity is the fluid block
types, tet_tags, nodes = gmsh.model.mesh.getElements(3)
tets = None
for et, ns in zip(types, nodes):
    if et == 4:                     # 4-node tetrahedron
        tets = ns.reshape(-1, 4).astype(np.int64)
        break
if tets is None:
    raise SystemExit("no 4-node tets found")

print(f"tets: {len(tets)}")

# gmsh node tags -> coordinate index
vidx = np.array([tag2idx[int(t)] for t in tets.ravel()], dtype=np.int64).reshape(-1, 4)
p = xyz[vidx]                       # (n, 4, 3)

# signed volume of each tet, then magnitude
a, b, c, d = p[:, 0], p[:, 1], p[:, 2], p[:, 3]
vol = np.abs(np.einsum("ij,ij->i", b - a, np.cross(c - a, d - a))) / 6.0
cent = p.mean(axis=1)

order = np.argsort(vol)
print(f"\nsmallest 12 cells by volume:")
print(f"{'cell':>8} {'volume m3':>13} {'aspect-ish':>12} {'x':>9} {'y':>9} {'z':>9} {'dist to sing mm':>16}")
for i in order[:12]:
    # crude aspect proxy: longest edge over (volume^(1/3))
    e = max(np.linalg.norm(p[i, j] - p[i, k]) for j in range(4) for k in range(j + 1, 4))
    aspect = e / (vol[i] ** (1.0 / 3.0))
    dist = np.linalg.norm(cent[i] - SING) * 1000.0
    print(f"{i:8d} {vol[i]:13.4e} {aspect:12.1f} "
          f"{cent[i,0]:9.4f} {cent[i,1]:9.4f} {cent[i,2]:9.4f} {dist:16.3f}")

print(f"\nglobal: min volume {vol.min():.4e}  max {vol.max():.4e}  total {vol.sum():.6f} m3")
print(f"cells below 1e-12 m3: {int((vol < 1e-12).sum())}")
print(f"cells below 1e-11 m3: {int((vol < 1e-11).sum())}")
print(f"cells below 1e-10 m3: {int((vol < 1e-10).sum())}")

d = np.linalg.norm(cent - SING, axis=1) * 1000.0
near = np.argsort(d)[:5]
print(f"\n5 cells nearest the singularity:")
for i in near:
    print(f"  cell {i:8d}  volume {vol[i]:.4e} m3  {d[i]:8.3f} mm away")

# Is the singularity cell itself a degenerate one?
i0 = int(np.argmin(d))
rank = int(np.where(order == i0)[0][0])
print(f"\nthe nearest cell to the singularity is {d[i0]:.3f} mm away, "
      f"volume {vol[i0]:.4e} m3, and ranks {rank + 1} of {len(tets)} by volume")

if vol[i0] < 1e-11:
    print("\nVERDICT: the potential-flow blow-up sits on a near-degenerate cell.")
    print("  The mesh has a LOCAL pinch at (-0.134, -0.040, 0.116) on the aircraft")
    print("  surface, separate from the global 35.6 % determinant problem, and that")
    print("  single bad cell is enough to make the whole initial field unusable.")
    raise SystemExit(0)
print("\nVERDICT: the nearest cell is not degenerate, so the singularity is not")
print("  explained by cell volume alone - check the surface triangles there next.")
raise SystemExit(1)

gmsh.finalize()
