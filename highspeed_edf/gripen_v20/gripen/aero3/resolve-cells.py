#!/usr/bin/env python3
"""Resolve the real identity of the two smallest cells.

The earlier attempt indexed the connectivity array by position (cid-1) and got a
1.4e-9 m3 cell for "202471", while the mesh's actual minimum is 7.896505e-15.
So gmsh element tags are NOT position-sequential. This resolves it properly:
find the smallest cells by value, then print both their ARRAY POSITION and their
GMSH TAG, and state which one checkMesh's number refers to.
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
tag = etags_list[ti].astype(np.int64)
conn = enodes_list[ti].reshape(-1, 4).astype(np.int64)

print(f"tets: {len(conn)}")
print(f"gmsh tags: first 5 = {tag[:5]}, last 3 = {tag[-3:]}")
print(f"tags are 1..N sequential: {np.array_equal(tag, np.arange(1, len(conn) + 1))}")

P = np.zeros((len(conn), 4, 3))
for k in range(4):
    P[:, k, :] = np.array([nodemap[int(i)] for i in conn[:, k]])

a, b, c, d = P[:, 0], P[:, 1], P[:, 2], P[:, 3]
V = np.abs(np.einsum("ij,ij->i", np.cross(b - a, c - a), d - a) / 6.0)
median = np.median(V)
print(f"median volume: {median:.6e} m3")
print(f"min volume:    {V.min():.6e} m3")

order = np.argsort(V)
print(f"\nthe 8 smallest cells (position, gmsh tag, volume, x smaller than median):")
for r in range(8):
    i = int(order[r])
    e = P[i]
    edges = np.array([np.linalg.norm(e[p] - e[q])
                      for p in range(4) for q in range(p + 1, 4)])
    print(f"  pos {i:6d}  tag {tag[i]:6d}  V {V[i]:.6e}  {median / V[i]:9.4g}x  "
          f"shortest {edges.min()*1e6:9.3f} um  centroid {np.round(e.mean(axis=0), 3)}")

print(f"\ncells with volume < median/1e3: {(V < median / 1e3).sum()}")
print(f"cells with any edge < 10 um:    "
      f"{sum(1 for i in range(len(conn)) if min(np.linalg.norm(P[i, p] - P[i, q]) for p in range(4) for q in range(p + 1, 4)) < 1e-5)}")
gmsh.finalize()
