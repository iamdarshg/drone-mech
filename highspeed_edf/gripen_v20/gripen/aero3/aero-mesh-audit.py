"""
Audit gripen_aero_volume.msh BEFORE anyone tries to solve on it.

Pure streaming parse on the Windows side: no OpenFOAM, no WSL RAM, no solver.

Two parser facts that cost a run each:
  - Gmsh 4.1 node blocks are non-parametric: ALL tags first, THEN all coords.
  - an element block header carries the ENTITY tag, not the physical tag; the
    entity -> physical mapping lives in $Entities. Grouping by entity tag
    produced 8,797 pseudo-patches and flooded stdout.

Prints an aggregated report only. Exits non-zero if the mesh is unusable.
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
    if len(sys.argv) > 1:
        # An explicit path that does not exist is an ERROR. Falling back here
        # would grade a different mesh than the caller asked about.
        if not os.path.isfile(sys.argv[1]):
            raise SystemExit("mesh not found: %s" % sys.argv[1])
        return sys.argv[1]
    for cand in [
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
# full-scale closed aircraft solid, for the domain test
BODY = os.path.join(os.path.dirname(MESH), "s10_surface_voxel.stl")

WIDTH = {1: 2, 2: 3, 3: 4, 4: 4, 5: 8, 6: 6, 7: 5, 8: 3, 9: 6, 10: 9,
         11: 10, 12: 27, 13: 18, 14: 14, 15: 1, 16: 8, 17: 20, 18: 9,
         19: 12, 20: 9, 21: 9, 22: 2, 23: 3, 24: 4, 25: 4, 26: 6, 27: 5,
         28: 2, 29: 3, 30: 4, 31: 4}

with open(MESH, "rb") as fh:
    lines = fh.read().decode("ascii", "ignore").splitlines()

def find(tag, start=0):
    for i in range(start, len(lines)):
        if lines[i].strip() == tag:
            return i
    return -1

failures, warnings, notes = [], [], []

# ---- physical names ---------------------------------------------------------
i = find("$PhysicalNames")
phys = {}
if i < 0:
    failures.append("no $PhysicalNames")
else:
    n = int(lines[i + 1].strip())
    for j in range(n):
        _d, tag, name = lines[i + 2 + j].strip().split(" ", 2)
        phys[int(tag)] = name.strip('"')

# ---- entities: entity tag -> physical tags ----------------------------------
ent2phys, ent_dim = {}, {}
i = find("$Entities")
if i < 0:
    warnings.append("no $Entities: cannot resolve entity->physical tags, "
                    "so patch assignment is unknown")
else:
    p = i + 1
    p0, p1, p2, p3 = (int(x) for x in lines[p].split())
    p += 1
    for _ in range(p0):          # points: tag x y z numPhys phys...
        f = lines[p].split(); p += 1
        tag = int(f[0]); nph = int(f[4])
        ent_dim[tag] = 0
        if nph:
            ent2phys[tag] = [int(v) for v in f[5:5 + nph]]
    for _ in range(p1):          # curves
        f = lines[p].split(); p += 1
        tag = int(f[0]); nph = int(f[7])
        ent_dim[tag] = 1
        if nph:
            ent2phys[tag] = [int(v) for v in f[8:8 + nph]]
    for _ in range(p2):          # surfaces: tag minX minY minZ max.. numPhys phys.. numBounds bounds..
        f = lines[p].split(); p += 1
        tag = int(f[0]); nph = int(f[7])
        ent_dim[tag] = 2
        if nph:
            ent2phys[tag] = [int(v) for v in f[8:8 + nph]]
    for _ in range(p3):          # volumes
        f = lines[p].split(); p += 1
        tag = int(f[0]); nph = int(f[7])
        ent_dim[tag] = 3
        if nph:
            ent2phys[tag] = [int(v) for v in f[8:8 + nph]]
    print(f"entities: points {p0} curves {p1} surfaces {p2} volumes {p3}; "
          f"{len(ent2phys)} carry a physical tag")

# ---- nodes ------------------------------------------------------------------
i = find("$Nodes")
nb, n_nodes, min_n, max_n = (int(x) for x in lines[i + 1].split())
j = i + 2
node_id, node_xyz = [], []
for _ in range(nb):
    dim, etag, parametric, cnt = (int(x) for x in lines[j].split())
    j += 1
    if parametric:
        for _k in range(cnt):
            f = lines[j].split(); j += 1
            node_id.append(int(f[0])); node_xyz.append((float(f[1]), float(f[2]), float(f[3])))
    else:
        tags = [int(lines[j + _k]) for _k in range(cnt)]
        j += cnt
        for _k in range(cnt):
            f = lines[j].split(); j += 1
            node_id.append(tags[_k])
            node_xyz.append((float(f[0]), float(f[1]), float(f[2])))
nodes = np.array(node_xyz); ids = np.array(node_id, np.int64)
if len(nodes) != n_nodes:
    failures.append(f"node count declared {n_nodes}, parsed {len(nodes)}")
if not np.isfinite(nodes).all():
    failures.append("non-finite coordinates")

# ---- elements ---------------------------------------------------------------
i = find("$Elements")
eb, n_elems, min_e, max_e = (int(x) for x in lines[i + 1].split())
j = i + 2
tets, tris, per_phys, kinds = [], [], {}, {}
for _ in range(eb):
    dim, etag, etype, cnt = (int(x) for x in lines[j].split())
    j += 1
    w = WIDTH.get(etype)
    if w is None:
        failures.append(f"unsupported element type {etype}")
        break
    kinds[etype] = kinds.get(etype, 0) + cnt
    key = tuple(ent2phys.get(etag, [])) or ("<no physical tag>",)
    per_phys[(dim, key)] = per_phys.get((dim, key), 0) + cnt
    for _k in range(cnt):
        f = lines[j].split(); j += 1
        conn = [int(v) for v in f[1:1 + w]]
        if etype == 4:
            tets.append(conn)
        elif etype == 2:
            tris.append(conn)
tets = np.array(tets, np.int64)
tris = np.array(tris, np.int64) if tris else np.zeros((0, 3), np.int64)
if len(tets) == 0:
    print("FAIL no tetrahedra"); sys.exit(1)

order = np.argsort(ids); ids_s = ids[order]
pos = np.searchsorted(ids_s, tets.ravel())
if not np.array_equal(ids_s[np.clip(pos, 0, len(ids_s) - 1)], tets.ravel()):
    failures.append("element references a missing node tag")
p = nodes[order[pos].reshape(tets.shape)]

print(f"mesh: {len(nodes):,} nodes, {len(tets):,} tets, {len(tris):,} tris, "
      f"types {kinds}")

# ---- per-patch census (aggregated) -----------------------------------------
print("patches by physical group:")
for (dim, key), cnt in sorted(per_phys.items(), key=lambda kv: -kv[1])[:8]:
    names = "/".join(phys.get(k, f"tag{k}") if isinstance(k, int) else k for k in key)
    print(f"  dim {dim}  {names:28s} {cnt:>8,}")
untagged = sum(c for (d, k), c in per_phys.items() if k == ("<no physical tag>",))
if untagged:
    warnings.append(f"{untagged:,} elements carry no physical tag (invisible to gmshToFoam)")

# ---- volume ----------------------------------------------------------------
a = p[:, 1] - p[:, 0]; b = p[:, 2] - p[:, 0]; c = p[:, 3] - p[:, 0]
vol = np.einsum("ij,ij->i", a, np.cross(b, c)) / 6.0
n_neg = int((vol < 0).sum()); n_zero = int((np.abs(vol) < 1e-14).sum())
tot = float(vol.sum())
print(f"tet volume: total {tot:.4f} m3  negative {n_neg}  degenerate {n_zero}")
if n_neg:
    failures.append(f"{n_neg} inverted tets")
if n_zero:
    warnings.append(f"{n_zero} degenerate (zero-volume) tets")

# ---- THE domain test: does the fluid EXCLUDE the aircraft? -----------------
# Getting this backwards is easy and I did it once: the fluid SHOULD be very
# close to the bounding box, because it is box MINUS airframe. An earlier
# version of this file asserted fluid < 99% of the box and therefore reported a
# defect on a correct mesh. The real test is that the shortfall equals the
# airframe's own enclosed volume, measured from the closed aircraft patch -
# which aero-domain-audit.py does properly. Here we only check the ordering.
lo, hi = nodes.min(axis=0), nodes.max(axis=0)
box = float(np.prod(hi - lo))
print(f"bounds {np.round(hi-lo,4)} m  box volume {box:.4f} m3")
frac = tot / box
print(f"fluid/box = {frac:.6f}  displaced {box-tot:.4f} m3 "
      f"(this should be the airframe, not zero)")
if tot >= box:
    failures.append(f"fluid volume {tot:.4f} m3 >= box {box:.4f} m3: impossible")
elif frac < 0.90:
    failures.append(
        f"fluid is only {frac*100:.1f}% of the box: far more than an airframe is "
        f"missing, so material was deleted from the domain, not just the body")
elif box - tot < 1e-6:
    failures.append("nothing is excluded from the box: the aircraft solid was "
                    "not carved out, this is a block, not an external-aero domain")
notes.append(f"domain fill ratio {frac:.6f}, displaced {box-tot:.5f} m3")

# ---- boundary --------------------------------------------------------------
fk = np.sort(np.concatenate([tets[:, [0, 1, 2]], tets[:, [0, 1, 3]],
                             tets[:, [0, 2, 3]], tets[:, [1, 2, 3]]]), axis=1)
uniq, counts = np.unique(fk, axis=0, return_counts=True)
n_bnd = int((counts == 1).sum()); n_bad = int((counts > 2).sum())
print(f"faces: {len(uniq):,} unique, {n_bnd:,} boundary, {n_bad:,} non-manifold")
if n_bad:
    failures.append(f"{n_bad:,} faces shared by >2 cells")

print()
for f in failures:
    print("  FAIL", f)
for w in warnings:
    print("  WARN", w)
print(f"\n{'FAIL' if failures else 'PASS'} mesh audit")
sys.exit(1 if failures else 0)
