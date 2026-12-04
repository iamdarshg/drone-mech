"""
One-degenerate-tet hunt in gripen_aero_volume.msh.

The audit reports exactly one zero-volume tet. A single bad cell can make a
solver abort on the first checkMesh, so "1 out of 307,169" is not a rounding
detail - it is either removable or it is a hole in the surface.

Answers:
  - where is it, and what are its four nodes?
  - are those four nodes distinct, or is a node repeated (a genuinely collapsed
    cell sitting inside a face)?
  - if distinct, how close to coplanar are they (the real question: a sliver
    is fine, a collapsed triangle is not)?
  - is it adjacent to anything, and does removing it open the boundary?

Exit 0 if the mesh has no degenerate cell, 1 if it does and it is not a
harmless collapse inside a face, 2 if it cannot be parsed.
"""
import os
import sys
import numpy as np

def _resolve_mesh():
    """argv[1] > $GRIPEN_AERO_MESH > beside this script > the recorded build path.

    The mesh is 65 MB and is not committed; a checkout that wants to run these
    gates must either place gripen_aero_volume.msh beside the script or point
    $GRIPEN_AERO_MESH at it. Failing loudly is deliberate - a gate that silently
    grades a different mesh than you think is worse than no gate.
    """
    here = os.path.dirname(os.path.abspath(__file__))
    for cand in ([sys.argv[1]] if len(sys.argv) > 1 else []) + [
        os.environ.get("GRIPEN_AERO_MESH", ""),
        os.path.join(here, "gripen_aero_volume.msh"),
        r"D:\ep-audit-evidence\gripen\aero3\gripen_aero_volume.msh",
    ]:
        if cand and os.path.isfile(cand):
            return cand
    raise SystemExit(
        "cannot find gripen_aero_volume.msh; pass it as argv[1], set "
        "$GRIPEN_AERO_MESH, or place it beside this script")


MESH = _resolve_mesh()

WIDTH = {1: 2, 2: 3, 3: 4, 4: 4, 5: 8, 6: 6, 7: 5, 8: 3, 9: 6, 10: 9,
         11: 10, 12: 27, 13: 18, 14: 14, 15: 1, 16: 8, 17: 20, 18: 9,
         19: 12, 20: 9, 21: 9, 22: 2, 23: 3, 24: 4, 25: 4, 26: 6, 27: 5,
         28: 2, 29: 3, 30: 4, 31: 4}

with open(MESH, "rb") as fh:
    lines = fh.read().decode("ascii", "ignore").splitlines()

def find(tag):
    for i, ln in enumerate(lines):
        if ln.strip() == tag:
            return i
    return -1

i = find("$Nodes")
nb, n_nodes, _a, _b = (int(x) for x in lines[i + 1].split())
j = i + 2
nid, nxyz = [], []
for _ in range(nb):
    _d, _e, par, cnt = (int(x) for x in lines[j].split()); j += 1
    if par:
        for _k in range(cnt):
            f = lines[j].split(); j += 1
            nid.append(int(f[0])); nxyz.append((float(f[1]), float(f[2]), float(f[3])))
    else:
        tags = [int(lines[j + _k]) for _k in range(cnt)]; j += cnt
        for _k in range(cnt):
            f = lines[j].split(); j += 1
            nid.append(tags[_k])
            nxyz.append((float(f[0]), float(f[1]), float(f[2])))
nodes = np.array(nxyz); ids = np.array(nid, np.int64)
order = np.argsort(ids); ids_s = ids[order]

i = find("$Elements")
eb, n_elems, _a, _b = (int(x) for x in lines[i + 1].split())
j = i + 2
tet_tags, tets = [], []
for _ in range(eb):
    _d, _e, etype, cnt = (int(x) for x in lines[j].split()); j += 1
    w = WIDTH[etype]
    for _k in range(cnt):
        f = lines[j].split(); j += 1
        if etype == 4:
            tet_tags.append(int(f[0]))
            tets.append([int(v) for v in f[1:5]])
tets = np.array(tets, np.int64)
tet_tags = np.array(tet_tags, np.int64)

pos = np.searchsorted(ids_s, tets.ravel())
pos = np.clip(pos, 0, len(ids_s) - 1)
if not np.array_equal(ids_s[pos], tets.ravel()):
    print("FAIL element references a missing node tag"); sys.exit(2)
p = nodes[order[pos].reshape(tets.shape)]

a = p[:, 1] - p[:, 0]; b = p[:, 2] - p[:, 0]; c = p[:, 3] - p[:, 0]
cr = np.cross(b, c)
vol = np.einsum("ij,ij->i", a, cr) / 6.0

bad = np.where(np.abs(vol) < 1e-14)[0]
print(f"tets {len(tets):,}  degenerate (|V| < 1e-14 m3) {len(bad)}")
if len(bad) == 0:
    print("PASS no degenerate tets")
    sys.exit(0)

# scale reference: what is a 'small' tet here?
e = np.stack([np.linalg.norm(p[:, 0] - p[:, 1], axis=1),
              np.linalg.norm(p[:, 1] - p[:, 2], axis=1),
              np.linalg.norm(p[:, 2] - p[:, 0], axis=1),
              np.linalg.norm(p[:, 0] - p[:, 3], axis=1),
              np.linalg.norm(p[:, 1] - p[:, 3], axis=1),
              np.linalg.norm(p[:, 2] - p[:, 3], axis=1)], axis=1)
print(f"edge length median {np.median(e):.6g} m, min {e.min():.3e} m")

for k in bad:
    conn = tets[k]
    print(f"\n=== degenerate tet index {k}  tag {tet_tags[k]}")
    print(f"    nodes {conn.tolist()}")
    print(f"    distinct nodes {len(set(conn.tolist()))} of 4")
    xyz = p[k]
    print("    coordinates:")
    for n_, row in zip(conn, xyz):
        print(f"      {n_:>7d}  {row[0]:+.6f} {row[1]:+.6f} {row[2]:+.6f}")
    el = e[k]
    print(f"    its edges: {np.round(el,9).tolist()}")
    print(f"    signed volume {vol[k]:+.6e} m3")
    # coplanarity: the unit normal of the largest sub-triangle vs the 4th point
    best = None
    for omit in range(4):
        idx = [q for q in range(4) if q != omit]
        q = xyz[idx]
        nrm = np.cross(q[1] - q[0], q[2] - q[0])
        area2 = np.linalg.norm(nrm)
        if area2 > 0:
            h = abs(np.dot(xyz[omit] - q[0], nrm / area2))
            if best is None or area2 > best[1]:
                best = (h, area2, omit)
    if best:
        h, area2, omit = best
        print(f"    flattest measure: apex {omit} is {h:.3e} m off the opposite "
              f"face (face 2*area {area2:.3e} m2, "
              f"aspect h/sqrt(area2) {h/np.sqrt(area2):.3e})")
    # is this tet's node set duplicated by a neighbour?
    key = np.sort(conn)
    dup = np.where((np.sort(tets, axis=1) == key).all(axis=1))[0]
    print(f"    other tets with the same node set: {len(dup)-1}")

print()
print("FAIL mesh contains a degenerate tet (see above); checkMesh would flag it")
sys.exit(1)
