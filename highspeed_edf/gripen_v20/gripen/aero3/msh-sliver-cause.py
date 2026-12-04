"""The lattice test failed; the vertex data it printed points at the real cause.

msh-lattice.py was meant to show that sliver cells sit on the 4 mm voxel lattice
and ordinary cells do not. It did not: CONTROL B found ordinary cells within
20 mm of the cluster touching a lattice plane to 0.000 um, and CONTROL A's two
global-minimum cells also touch at 0.000 um. So lattice alignment is not what
distinguishes a sliver, and that hypothesis is dead. Good - it was cheap.

But the raw vertex dump it printed for cell 105586 shows the actual pattern:

    x: pitch-units [-33.5066 -33.      -33.3333 -33.3326]
    z: pitch-units [ 28.5778  29.       29.      29.0003 ]

Two vertices share x = -33.3333 / -33.3326 (differing in the 4th decimal = 0.4 um)
and two share z = 29.0000 / 29.0003 (1.2 um apart). So this cell has vertices that
are nearly COINCIDENT: a tet whose base is a sub-micron edge, which fully explains
a volume of 7.4e-13 m3 without needing any lattice story.

This measures the real discriminator: the shortest edge and the near-coincident
vertex-pair count of each cell, for the slivers and for controls.
"""
import gmsh
import numpy as np

MSH = r"D:\ep-audit-evidence\gripen\aero3\gripen_aero_volume.msh"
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

# all six edges of every tet
EDGES = [(0, 1), (0, 2), (0, 3), (1, 2), (1, 3), (2, 3)]
E = np.stack([np.linalg.norm(p[:, i] - p[:, j], axis=1) for i, j in EDGES], axis=1)
shortest = E.min(axis=1)
longest = E.max(axis=1)


def describe(label, ids):
    ids = np.atleast_1d(np.asarray(ids, dtype=int))
    print(f"\n{label}  ({len(ids)} cells)")
    print(f"  {'cell':>8} {'volume':>11} {'minEdge mm':>11} {'maxEdge mm':>11} "
          f"{'edge ratio':>11} {'aspect':>8}")
    for i in ids:
        print(f"  {i:8d} {vol[i]:11.3e} {shortest[i]*1e3:11.4f} "
              f"{longest[i]*1e3:11.4f} {longest[i]/shortest[i]:11.1f} "
              f"{longest[i]/(vol[i]**(1/3)):8.1f}")
    return shortest[ids], longest[ids]


# the six sliver cells in the cluster
cluster_ids = [105586, 84486, 214834, 214836, 214840, 214838]
s_sl, l_sl = describe("SLIVERS near the potentialFoam singularity", cluster_ids)

# controls: globally smallest cells elsewhere
s_a, l_a = describe("CONTROL A: globally smallest cells, far away", [202471, 195590])

# controls: ordinary cells from the same 20 mm neighbourhood
rng = np.random.default_rng(7)
near = np.where(np.linalg.norm(cent - CLUSTER, axis=1) < 0.02)[0]
typical = np.array([i for i in near if vol[i] > 1e-10])
pick = rng.choice(typical, size=10, replace=False)
s_b, l_b = describe("CONTROL B: ordinary cells within 20 mm", pick)

# global distribution for context
print("\nglobal edge-length distribution over all 307169 cells:")
print(f"  shortest-edge min  {shortest.min()*1e3:.6f} mm")
print(f"  shortest-edge p01   {np.percentile(shortest,1)*1e3:.6f} mm")
print(f"  shortest-edge p50   {np.percentile(shortest,50)*1e3:.6f} mm")
print(f"  cells with shortest edge < 10 um: {int((shortest < 10e-6).sum())}")
print(f"  cells with shortest edge <  1 um: {int((shortest < 1e-6).sum())}")

print("\nconclusion:")
ratio_sl = (l_sl / s_sl)
ratio_b = (l_b / s_b)
print(f"  sliver edge ratio  min {ratio_sl.min():.1f} median {np.median(ratio_sl):.1f}")
print(f"  ordinary edge ratio min {ratio_b.min():.1f} median {np.median(ratio_b):.1f}")
print(f"  sliver min edge    {s_sl.min()*1e3:.4f} mm;  ordinary min edge {s_b.min()*1e3:.4f} mm")
if s_sl.min() < 0.1 * s_b.min():
    print("  -> slivers are distinguished by a sub-100-um edge, NOT by lattice alignment.")
    print("     The marching-cubes surface has two vertices that nearly coincide, so the")
    print("     cell wedged between them is a film. Fixing the lattice would not help;")
    print("     the surface needs welding at a tighter tolerance there.")
else:
    print("  -> slivers are NOT distinguished by edge length; look elsewhere.")

gmsh.finalize()
