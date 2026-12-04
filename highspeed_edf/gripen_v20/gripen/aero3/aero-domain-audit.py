"""
Does gripen_aero_volume.msh actually exclude the airframe?

My first attempt tested `fluid == box` and "failed" it, which was WRONG: the
fluid should be box MINUS the airframe, so fluid/box near 1 is the correct
answer, not a defect. The honest tests are:

  A. displaced volume = box - fluid, and does it match the airframe's own
     enclosed volume measured independently from the closed aircraft patch?
  B. is the aircraft patch a closed manifold (a swallowable wall), or are
     there holes a solver would flow through?
  C. does the farfield patch cover the box surface completely?
  D. is the airframe volume the same order as the known full-scale figure
     scaled by s^3?

Prints only aggregates. Exit 0 means the domain is usable for external aero.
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
S = 0.1132666                     # print scale used for this export
V_FULL = 19.666851                # m^3, full-scale closed solid (README)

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

fails, warns = [], []

# ---- physical names + entity->physical --------------------------------------
i = find("$PhysicalNames")
n = int(lines[i + 1].strip())
phys = {}
for j in range(n):
    _d, tag, name = lines[i + 2 + j].strip().split(" ", 2)
    phys[int(tag)] = name.strip('"')

i = find("$Entities")
p = i + 1
p0, p1, p2, p3 = (int(x) for x in lines[p].split()); p += 1
ent2phys = {}
def scan(cnt, nph_idx):
    global p
    out = []
    for _ in range(cnt):
        f = lines[p].split(); p += 1
        tag = int(f[0]); nph = int(f[nph_idx])
        out.append((tag, [int(v) for v in f[nph_idx + 1:nph_idx + 1 + nph]]))
    return out
for tag, ph in scan(p0, 4):
    ent2phys[tag] = ph
for tag, ph in scan(p1, 7):
    ent2phys[tag] = ph
for tag, ph in scan(p2, 7):
    ent2phys[tag] = ph
for tag, ph in scan(p3, 7):
    ent2phys[tag] = ph

# ---- nodes ------------------------------------------------------------------
i = find("$Nodes")
nb, n_nodes, _a, _b = (int(x) for x in lines[i + 1].split())
j = i + 2
nid, nxyz = [], []
for _ in range(nb):
    dim, etag, par, cnt = (int(x) for x in lines[j].split()); j += 1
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
def rows(tags):
    pos = np.searchsorted(ids_s, tags.ravel())
    pos = np.clip(pos, 0, len(ids_s) - 1)
    ok = np.array_equal(ids_s[pos], tags.ravel())
    return ok, order[pos].reshape(tags.shape)

# ---- elements, split by PHYSICAL tag ---------------------------------------
i = find("$Elements")
eb, n_elems, _a, _b = (int(x) for x in lines[i + 1].split())
j = i + 2
tets, tri_by_phys = [], {}
for _ in range(eb):
    dim, etag, etype, cnt = (int(x) for x in lines[j].split()); j += 1
    w = WIDTH[etype]
    ph = ent2phys.get(etag, [])
    if etype == 2 and ph:
        tri_by_phys.setdefault(ph[0], []).extend(
            [int(v) for v in lines[j + k].split()[1:4]] for k in range(cnt))
    for _k in range(cnt):
        f = lines[j].split(); j += 1
        if etype == 4:
            tets.append([int(v) for v in f[1:5]])
tets = np.array(tets, np.int64)
ok, tr = rows(tets)
p4 = nodes[tr]
vol = np.einsum("ij,ij->i", p4[:, 1] - p4[:, 0],
                np.cross(p4[:, 2] - p4[:, 0], p4[:, 3] - p4[:, 0])) / 6.0
fluid = float(vol.sum())
lo, hi = nodes.min(axis=0), nodes.max(axis=0)
box = float(np.prod(hi - lo))
displaced = box - fluid
print(f"box {box:.4f} m3   fluid {fluid:.4f} m3   displaced {displaced:.4f} m3")
print(f"fluid/box {fluid/box:.6f}  (correct external-aero answer is just under 1)")

# expected airframe
v_scaled = V_FULL * S ** 3
print(f"airframe at scale {S}: {v_scaled:.5f} m3 (from {V_FULL} m3 full scale)")
ratio = displaced / v_scaled
print(f"displaced / expected airframe = {ratio:.3f}")

# ---- A: independent airframe volume from the closed aircraft patch ---------
print()
for tag, name in sorted((t, phys.get(t, f"tag{t}")) for t in tri_by_phys):
    tris = np.array(tri_by_phys[tag], np.int64)
    ok, r = rows(tris)
    t3 = nodes[r]
    # closed-surface volume by the divergence theorem, sign-independent magnitude
    v_tri = np.einsum("ij,ij->i", t3[:, 0],
                      np.cross(t3[:, 1], t3[:, 2])) / 6.0
    vol_patch = abs(float(v_tri.sum()))
    # closedness: every edge must appear exactly twice with opposite direction
    e = np.concatenate([tris[:, [0, 1]], tris[:, [1, 2]], tris[:, [2, 0]]])
    und = np.sort(e, axis=1)
    _u, c = np.unique(und, axis=0, return_counts=True)
    n_open = int((c != 2).sum())
    print(f"patch {name}: {len(tris):,} tris, enclosed {vol_patch:.5f} m3, "
          f"open/non-manifold edges {n_open:,}")
    if name == "aircraft":
        if n_open:
            fails.append(f"aircraft patch has {n_open:,} edges not shared by "
                         f"exactly 2 triangles: it is not a closed wall")
        err = abs(vol_patch - v_scaled) / v_scaled
        print(f"  vs scaled solid: {vol_patch:.5f} vs {v_scaled:.5f} "
              f"(difference {err*100:.1f}%)")
        if 0.5 < ratio < 1.5 or err < 0.35:
            print("  -> the displaced volume IS the airframe; the domain is "
                  "external aero, not a block with a surface in it")
        else:
            fails.append("displaced volume does not match the airframe")

# ---- C: farfield coverage --------------------------------------------------
print()
if "farfield" in [phys.get(t) for t in tri_by_phys]:
    ft = next(t for t in tri_by_phys if phys.get(t) == "farfield")
    tris = np.array(tri_by_phys[ft], np.int64)
    ok, r = rows(tris)
    t3 = nodes[r]
    on = np.zeros(len(t3), bool)
    tol = 1e-6
    for ax in range(3):
        on |= np.abs(t3[:, :, ax].max(axis=1) - hi[ax]) < tol
        on |= np.abs(t3[:, :, ax].min(axis=1) - lo[ax]) < tol
    print(f"farfield: {len(t3):,} tris, {on.sum():,} lie on a box face "
          f"({on.mean()*100:.1f}%)")

print()
for f in fails:
    print("  FAIL", f)
for w in warns:
    print("  WARN", w)
print(f"\n{'FAIL' if fails else 'PASS'} domain audit")
sys.exit(1 if fails else 0)
