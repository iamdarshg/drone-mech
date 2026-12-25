#!/usr/bin/env python3
"""Probe the converged wall-resolved SA CFD surface: pressure, force check, shell segmentation."""
import json, os
import numpy as np
import pyvista as pv

OUT = r"D:\ep-audit-evidence\fsi-round60"
VTP = os.path.join(OUT, "cfd", "airframe_sa800.vtp")
os.makedirs(OUT, exist_ok=True)

mesh = pv.read(VTP)
print(mesh)
pts = np.asarray(mesh.points, dtype=np.float64)
print("bbox min", pts.min(0), "max", pts.max(0))
print("arrays:", list(mesh.point_data.keys()), list(mesh.cell_data.keys()))

# triangulate
tri = mesh.triangulate()
p_pts = np.asarray(mesh.point_data["p"], dtype=np.float64).ravel()
U = np.asarray(mesh.point_data["U"], dtype=np.float64)
tris = tri.faces.reshape(-1, 4)[:, 1:4].astype(np.int64)
print("tris", tris.shape, "p range", p_pts.min(), p_pts.max(), "U range", U.min(), U.max())
# p is a point field; triangle face value = vertex mean (linear interpolation)
p = p_pts[tris].mean(axis=1)

v0 = pts[tris[:, 0]]; v1 = pts[tris[:, 1]]; v2 = pts[tris[:, 2]]
n = np.cross(v1 - v0, v2 - v0)
area = 0.5 * np.linalg.norm(n, axis=1)
nhat = n / np.linalg.norm(n, axis=1)[:, None]
# check orientation: signed volume
vol = np.sum(np.einsum('ij,ij->i', v0, np.cross(v1, v2))) / 6.0
print("signed volume (orientation check):", vol)

Fp = np.sum((p * area)[:, None] * nhat, axis=0)
print("pressure force (p*n*dA):", Fp)
print("  note: mesh normals point INTO solid (signed vol negative), so force on body = -Fp")
print("  -> -Fp =", -Fp)

# connected components via welded vertices
key = np.round(pts / 1e-6).astype(np.int64)
uk, inv = np.unique(key, axis=0, return_inverse=True)
print("welded verts", len(uk), "of", len(pts))
parent = np.arange(len(uk))
def find(a):
    while parent[a] != a:
        parent[a] = parent[parent[a]]
        a = parent[a]
    return a
for t in tris:
    a, b, c = inv[t]
    ra, rb, rc = find(a), find(b), find(c)
    if rb != ra: parent[rb] = ra
    if rc != ra: parent[rc] = ra
roots = np.array([find(i) for i in range(len(uk))])
comp = roots[inv[tris[:, 0]]]
uniq, counts = np.unique(comp, return_counts=True)
print("components:", len(uniq))
recs = []
for ci in uniq:
    m = comp == ci
    verts = np.unique(tris[m])
    bb = np.stack([pts[verts].min(0), pts[verts].max(0)])
    F = np.sum(((p * area)[:, None] * nhat)[m], axis=0)
    recs.append(dict(id=int(ci), nfaces=int(m.sum()), nverts=int(len(verts)),
                     area=float(area[m].sum()), bbox=bb.tolist(),
                     force=F.tolist(), ext=float((bb[1]-bb[0]).max())))
recs.sort(key=lambda r: -r["area"])
for r in recs:
    print("comp %4d faces %5d area %8.5f m2  ext %6.3f  bbox [%s]  F [%s]" % (
        r["id"], r["nfaces"], r["area"], r["ext"],
        " ".join("%6.3f..%6.3f" % (a, b) for a, b in zip(r["bbox"][0], r["bbox"][1])),
        " ".join("%7.2f" % v for v in r["force"])))

np.savez(os.path.join(OUT, "cfd_surface_800.npz"), pts=pts, tris=tris, p=p, U=U,
         area=area, nhat=nhat, comp_of_tri=comp)
json.dump(dict(vtp=VTP, bbox=[pts.min(0).tolist(), pts.max(0).tolist()],
               signed_volume_m3=float(vol),
               pressure_force_xyz=Fp.tolist(), components=recs),
          open(os.path.join(OUT, "cfd_surface_probe.json"), "w"), indent=1)

fp = os.path.join(OUT, "cfd", "force_sa.dat")
rows = [l.split() for l in open(fp) if not l.startswith("#") and len(l.split()) >= 10]
print("force rows", len(rows))
for row in rows:
    t = float(row[0])
    if t in (600, 700, 800, 900, 940, 950):
        print("t=%4g total=(%8.3f %8.3f %7.3f) pressure=(%8.3f %8.3f %7.3f) viscous=(%8.3f %6.3f %7.3f)" % tuple([t] + [float(x) for x in row[1:10]]))
# spread over last 10 samples
last = np.array([[float(x) for x in row[1:10]] for row in rows[-10:]])
print("last10 total_x mean %.3f spread %.3f" % (last[:, 0].mean(), last[:, 0].max() - last[:, 0].min()))
print("wrote", OUT)
