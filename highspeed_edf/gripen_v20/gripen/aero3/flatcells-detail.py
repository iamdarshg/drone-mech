#!/usr/bin/env python3
"""Full geometry of the two flat cells, at their CORRECT positions.

Positions 202471 and 195590 (0-based, as checkMesh numbers them) are the two
smallest cells; the earlier attempt read 202470/195589 and got ordinary cells.
This prints every edge, the aspect ratio, the centroid, the distance to the
sliver cluster, and the thickness direction, so the report can be corrected.
"""
import numpy as np
import gmsh

MSH = r"D:\ep-audit-evidence\gripen\aero3\gripen_aero_volume_welded.msh"
gmsh.initialize()
gmsh.option.setNumber("General.Terminal", 0)
gmsh.open(MSH)
ents = gmsh.model.getEntities(3)
tags, coords, _ = gmsh.model.mesh.getNodes()
nodemap = {int(t): c for t, c in zip(tags, coords.reshape(-1, 3))}
etypes, etags_list, enodes_list = gmsh.model.mesh.getElements(3, ents[0][1])
ti = list(etypes).index(4)
conn = enodes_list[ti].reshape(-1, 4).astype(np.int64)

P = np.zeros((len(conn), 4, 3))
for k in range(4):
    P[:, k, :] = np.array([nodemap[int(i)] for i in conn[:, k]])
a, b, c, d = P[:, 0], P[:, 1], P[:, 2], P[:, 3]
V = np.abs(np.einsum("ij,ij->i", np.cross(b - a, c - a), d - a) / 6.0)
median = np.median(V)
SLIVER = np.array([-0.134, -0.040, 0.116])

PAIRS = [(0, 1), (0, 2), (0, 3), (1, 2), (1, 3), (2, 3)]
for pos in (202471, 195590):
    e = P[pos]
    edges = np.array([np.linalg.norm(e[p] - e[q]) * 1000 for p, q in PAIRS])
    # height = 3V/A of the largest face (standard aspect definition)
    best = None
    for f in ((0, 1, 2), (0, 1, 3), (0, 2, 3), (1, 2, 3)):
        tri = e[list(f)]
        area = 0.5 * np.linalg.norm(np.cross(tri[1] - tri[0], tri[2] - tri[0]))
        h = 3 * V[pos] / area if area > 0 else 0
        if best is None or h > best[0]:
            best = (h, f, area)
    h, face, area = best
    per_edges = [np.linalg.norm(e[face[i]] - e[face[(i + 1) % 3]]) * 1000
                 for i in range(3)]
    aspect = max(per_edges) / h if h > 0 else float("inf")
    cen = e.mean(axis=0)
    print(f"cell at position {pos}:")
    print(f"  volume     {V[pos]:.6e} m3   ({median / V[pos]:.4g}x below median {median:.6e})")
    print(f"  edges (mm) {np.sort(edges)}")
    print(f"  shortest   {edges.min()*1000:.1f} um   longest {edges.max():.3f} mm")
    print(f"  height     {h*1000:.3f} um  (3V/A of its largest face, area {area:.6e} m2)")
    print(f"  aspect     {aspect:.4g}   [max face edge / height]")
    print(f"  centroid   {cen}   dist to sliver cluster {np.linalg.norm(cen - SLIVER)*1000:.1f} mm")
    # which direction is the wafer thin in: normal of the largest face
    tri = e[list(face)]
    nrm = np.cross(tri[1] - tri[0], tri[2] - tri[0])
    nrm /= np.linalg.norm(nrm)
    print(f"  face normal {np.round(nrm, 3)}")
    print()
gmsh.finalize()
