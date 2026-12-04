"""Does the sliver sit on a voxel grid node?

msh-surface-pinch.py cleared the surface: the 6 triangles within 2 mm of the
singularity have normal coherence 0.958 (near-perfectly parallel) and areas
1.39-3.82 mm2, i.e. LARGER than the global median of 1.78 mm2. The surface is
smooth and well-formed there. So the defect is purely volumetric.

The 6 slivers have volumes 7.4e-13 to 2.3e-12 m3. Given a surface triangle of
~1.78e-6 m2, volume 7.4e-13 m3 implies a thickness of 3*V/A = 1.25e-6 m = 1.25 um
across a 2 mm base. That is a film, not a cell.

The recipe (HANDOFF §2) is a voxel isosurface: trimesh.voxelized(pitch).fill()
then marching cubes at 0.004. Marching cubes degenerates exactly when the
isosurface passes through - or within a rounding error of - a lattice NODE: the
marching configuration is then ambiguous and it emits near-degenerate polygons.
If the sliver's coordinates are within a few um of multiples of 0.004 m, the
cause is the lattice, it will recur anywhere the surface crosses a node inside the
model, and the fix is a half-pitch origin shift rather than a mesh repair.

This measures it, with a control: the two SMALLEST cells in the mesh (202471 at
x=0.620 and 195590 at x=0.739) are elsewhere, so the same test is applied to them
and to a random sample of ordinary cells from the same surface region.
"""
import gmsh
import numpy as np

MSH = r"D:\ep-audit-evidence\gripen\aero3\gripen_aero_volume.msh"
PITCH = 0.004
CLUSTER = np.array([-0.1338, -0.0398, 0.1156])

gmsh.initialize()
gmsh.option.setNumber("General.Terminal", 0)
gmsh.open(MSH)

ntags, ncoords, _ = gmsh.model.mesh.getNodes()
xyz = ncoords.reshape(-1, 3)
tag2idx = {int(t): i for i, t in enumerate(ntags)}

types, _, nodes = gmsh.model.mesh.getElements(3)
tets = None
for et, ns in zip(types, nodes):
    if et == 4:
        tets = ns.reshape(-1, 4).astype(np.int64)
        break
vidx = np.array([tag2idx[int(t)] for t in tets.ravel()], dtype=np.int64).reshape(-1, 4)
p = xyz[vidx]

a, b, c, d = p[:, 0], p[:, 1], p[:, 2], p[:, 3]
vol = np.abs(np.einsum("ij,ij->i", b - a, np.cross(c - a, d - a))) / 6.0
cent = p.mean(axis=1)


def node_residual(points):
    """Distance from each coordinate to the nearest multiple of PITCH.

    A value near 0 means the point lies ON a lattice plane (or node, if all three
    are near 0). Reported as the max over the three axes so a point on any plane
    is caught, plus the count of axes within a tolerance.
    """
    q = points / PITCH
    frac = q - np.round(q)                 # -0.5..0.5
    dist = np.abs(frac) * PITCH            # metres to the nearest plane, per axis
    return dist


def report(name, idx):
    pts = p[idx].reshape(-1, 3)
    dist = node_residual(pts)
    per_axis_max_um = dist.max(axis=0) * 1e6
    # how many vertices lie within 20 um of a lattice plane, per axis
    near = (dist < 20e-6)
    print(f"\n{name}")
    print(f"  cell volume          : {vol[idx]:.4e} m3")
    print(f"  max |dist to lattice plane| per axis (um): "
          f"x {per_axis_max_um[0]:8.2f}  y {per_axis_max_um[1]:8.2f}  z {per_axis_max_um[2]:8.2f}")
    for ax, nm in enumerate("xyz"):
        k = int(near[:, ax].sum())
        tot = len(pts)
        print(f"    {nm}: {k}/{tot} vertices within 20 um of a plane "
              f"(min gap {dist[:, ax].min()*1e6:.3f} um)")
    return dist


# --- the six sliver cells in the cluster ---
order = np.argsort(vol)
cluster_ids = [i for i in order[:12]
               if np.linalg.norm(cent[i] - CLUSTER) < 0.05]
print(f"sliver cells within 50 mm of the potentialFoam singularity: {cluster_ids}")

resid = []
for i in cluster_ids:
    report(f"cell {i}", i)

# --- controls: the two smallest cells elsewhere, plus ordinary cells near them ---
print("\n" + "=" * 70)
print("CONTROL A: the two globally smallest cells (both far from the singularity)")
for i in (202471, 195590):
    report(f"cell {i} at ({cent[i,0]:.3f},{cent[i,1]:.3f},{cent[i,2]:.3f})", i)

print("\n" + "=" * 70)
print("CONTROL B: 8 ordinary cells from the same surface region as the cluster")
rng = np.random.default_rng(42)
near_cluster = np.where(np.linalg.norm(cent - CLUSTER, axis=1) < 0.02)[0]
typical = [i for i in near_cluster if vol[i] > 1e-10]
pick = rng.choice(typical, size=min(8, len(typical)), replace=False)
print(f"  ({len(near_cluster)} cells within 20 mm; {len(typical)} of them are not slivers)")
mins = []
for i in pick:
    dist = node_residual(p[i])
    mins.append(dist.min(axis=0).min())
print(f"  smallest gap to a lattice plane across those 8 cells: "
      f"{min(mins)*1e6:.3f} um")

# --- headline test on the single worst cluster cell ---
i0 = cluster_ids[0]
dist0 = node_residual(p[i0])
print("\n" + "=" * 70)
print(f"HEADLINE: cell {i0}, the cell carrying the 2.98e7 m/s blow-up")
for ax, nm in enumerate("xyz"):
    q = (p[i0][:, ax] / PITCH)
    print(f"  {nm}: vertices at pitch-units {np.round(q, 4)} "
          f"-> gaps to nearest plane {np.round(dist0[:, ax]*1e6, 3)} um")

all_axes = dist0.min(axis=1)          # per-vertex, closest plane on any axis
print(f"\n  closest any vertex comes to any lattice plane: "
      f"{all_axes.min()*1e6:.4f} um")
print(f"  PITCH is {PITCH*1000:.1f} mm; a half-pitch shift would move every")
print(f"  vertex {PITCH/2*1000:.1f} mm away from a plane, which is {PITCH/2/(all_axes.min() or 1e-30):,.0f}x "
      f"its current clearance")

gmsh.finalize()
