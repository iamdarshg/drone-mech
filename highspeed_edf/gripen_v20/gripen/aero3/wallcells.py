#!/usr/bin/env python3
"""Measure the aircraft mesh's first cell layer, and estimate y+ there.

Answers two questions never measured in this programme:
 1. Are checkMesh's 109,452 small-determinant cells the WALL cells?
 2. What is y+ on the aircraft wall, given the real first-cell thickness?

Uses the gmsh API, not a hand-written parser. A hand parser was attempted three
times and desynchronised every time: this file's $Nodes puts each node's tag on
one line and its coordinates on the next, so a line reader desyncs, and $Entities
lines carry float bounding boxes so an integer reader desyncs there too.

Aircraft triangles are identified by NODE MEMBERSHIP of the aircraft physical
group (the body and the farfield box share no nodes), and the split is checked
against the known 195490 / 5238 counts so a mis-split fails loudly.
"""
import numpy as np
import gmsh

MSH = r"D:\ep-audit-evidence\gripen\aero3\gripen_aero_volume_flatfix.msh"
NU = 1.5e-5
V_INF = 83.9
EXPECT_TET, EXPECT_TRI = 307169, 200728
EXPECT_AIR_TRI, EXPECT_FAR_TRI = 195490, 5238

gmsh.initialize()
gmsh.option.setNumber("General.Terminal", 0)
gmsh.open(MSH)

nodeTags, coords, _ = gmsh.model.mesh.getNodes()
nodeTags = np.asarray(nodeTags, np.int64)
XYZ = np.asarray(coords, float).reshape(-1, 3)
print(f"nodes {len(nodeTags)}")

idx = {int(t): k for k, t in enumerate(nodeTags)}

etypes, etags, enodes = gmsh.model.mesh.getElements(dim=-1)
etypes = list(etypes)
pos = {int(t): k for k, t in enumerate(etypes)}
tetN = np.asarray(enodes[pos[4]], np.int64).reshape(-1, 4)
triN = np.asarray(enodes[pos[2]], np.int64).reshape(-1, 3)
print(f"tets {len(tetN)}  triangles {len(triN)}")
if (len(tetN), len(triN)) != (EXPECT_TET, EXPECT_TRI):
    print(f"FAIL counts != {(EXPECT_TET, EXPECT_TRI)}")
    raise SystemExit(2)

groups = list(gmsh.model.getPhysicalGroups())
names = {(int(d), int(t)): gmsh.model.getPhysicalName(int(d), int(t))
         for d, t in groups}
print(f"physical groups: {names}")

air_tag = next(t for (d, t), nm in names.items() if nm == "aircraft")
air_nodes, _ = gmsh.model.mesh.getNodesForPhysicalGroup(2, int(air_tag))
air_nodes = set(int(v) for v in air_nodes)
print(f"aircraft physical tag {air_tag}, {len(air_nodes)} nodes")

T = np.array([[idx[int(v)] for v in row] for row in tetN], np.int64)
TR = np.array([[idx[int(v)] for v in row] for row in triN], np.int64)
rawTR = triN
gmsh.finalize()

air_mask = np.array([all(int(v) in air_nodes for v in row) for row in rawTR], bool)
n_air = int(air_mask.sum())
n_far = int((~air_mask).sum())
print(f"aircraft tris {n_air}  farfield tris {n_far}")
if (n_air, n_far) != (EXPECT_AIR_TRI, EXPECT_FAR_TRI):
    print(f"FAIL split {(n_air, n_far)} != {(EXPECT_AIR_TRI, EXPECT_FAR_TRI)}")
    raise SystemExit(3)
TR_air = TR[air_mask]

p0, p1, p2, p3 = (XYZ[T[:, k]] for k in range(4))
V = np.einsum("ij,ij->i", p1 - p0, np.cross(p2 - p0, p3 - p0)) / 6.0
Vabs = np.abs(V)
A = np.empty((len(T), 4), float)
for k, (a, b, c) in enumerate([
        (T[:, 1], T[:, 2], T[:, 3]), (T[:, 0], T[:, 3], T[:, 2]),
        (T[:, 0], T[:, 1], T[:, 3]), (T[:, 0], T[:, 2], T[:, 1])]):
    A[:, k] = 0.5 * np.linalg.norm(np.cross(XYZ[b] - XYZ[a], XYZ[c] - XYZ[a]), axis=1)
Amax = A.max(axis=1)
h = np.where(Amax > 0, 3.0 * Vabs / Amax, np.nan)
print(f"\ncells {len(T)}  inverted {int((V < 0).sum())}  "
      f"total volume {Vabs.sum():.6f} m3  median volume {np.median(Vabs):.6e}")

node_tets = {}
for ci, c in enumerate(T):
    for v in c:
        node_tets.setdefault(int(v), []).append(ci)
wall = set()
for c in TR_air:
    s = set(node_tets.get(int(c[0]), []))
    s &= set(node_tets.get(int(c[1]), []))
    s &= set(node_tets.get(int(c[2]), []))
    wall |= s
wall = np.array(sorted(wall), np.int64)
is_wall = np.zeros(len(T), bool)
is_wall[wall] = True
print(f"wall-adjacent cells {len(wall)} ({100.0*len(wall)/len(T):.2f} %)  "
      f"interior {int((~is_wall).sum())}")

E = np.stack([np.linalg.norm(XYZ[T[:, a]] - XYZ[T[:, b]], axis=1)
              for a, b in ((0, 1), (0, 2), (0, 3), (1, 2), (1, 3), (2, 3))], 1)
emax = E.max(axis=1)
q = np.where(emax > 0, 6.0 * np.sqrt(2.0) * Vabs / emax ** 3, 0.0)

print("\nshape quality 6*sqrt(2)V/emax^3 (1.0 = regular tet)")
for p in (1, 5, 25, 50, 75, 95, 99):
    print(f"  p{p:3d}: {np.nanpercentile(q, p):.6e}")
print("\nthickness h = 3V/Amax [m]")
for p in (0.001, 1, 5, 25, 50, 75, 95, 99, 99.9):
    print(f"  p{p:6.3g}: {np.nanpercentile(h, p):.6e}")

print("\nWHERE is the degenerate population?")
for label, m in (("q < 1e-3", q < 1e-3), ("q < 1e-2", q < 1e-2),
                 ("h < 1e-5 m", np.nan_to_num(h) < 1e-5),
                 ("h < 1e-4 m", np.nan_to_num(h) < 1e-4),
                 ("h < 1e-3 m", np.nan_to_num(h) < 1e-3)):
    nw = int((m & is_wall).sum())
    print(f"  {label:12s} {int(m.sum()):7d} cells, wall {nw:7d} "
          f"({100.0*nw/max(1,int(m.sum())):5.1f} %), interior {int(m.sum())-nw:7d}")

hint, hw = h[~is_wall], h[wall]
print(f"\ninterior (n={len(hint)}): min {np.nanmin(hint):.6e} "
      f"p1 {np.nanpercentile(hint,1):.6e} p50 {np.nanmedian(hint):.6e}")
print(f"wall     (n={len(hw)}): min {np.nanmin(hw):.6e} "
      f"p1 {np.nanpercentile(hw,1):.6e} p50 {np.nanmedian(hw):.6e} "
      f"p90 {np.nanpercentile(hw,90):.6e}")

print(f"\ny+ on the aircraft wall (u_tau = V_inf sqrt(Cf/2), V_inf {V_INF})")
print(f"  {'Cf':>7} {'u_tau':>9} {'y+min':>9} {'y+p10':>9} {'y+med':>9} "
      f"{'y+p90':>9} {'y+max':>10}")
for Cf in (0.003, 0.0045, 0.006):
    ut = V_INF * np.sqrt(Cf / 2.0)
    print(f"  {Cf:7.4f} {ut:9.4f} {ut*np.nanmin(hw)/NU:9.2f} "
          f"{ut*np.nanpercentile(hw,10)/NU:9.2f} {ut*np.nanmedian(hw)/NU:9.2f} "
          f"{ut*np.nanpercentile(hw,90)/NU:9.2f} {ut*np.nanmax(hw)/NU:10.2f}")
print("  wall-function design window 30 < y+ < 300; wall-resolved target y+ ~ 1")
