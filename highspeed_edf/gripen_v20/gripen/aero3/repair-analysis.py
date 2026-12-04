"""
Repair analysis for the single collapsed cell in gripen_aero_volume.msh.

Tet 202471 (tag 403200), nodes 13278/94118/94116/57076, volume 7.9e-15 m3,
one apex 8.9e-9 m off the opposite face. checkMesh treats a non-positive volume
as a hard failure, so this has to be resolved before any solver run.

The wrong repairs, and why:
  - delete the cell: opens a hole in the fluid; the boundary count no longer
    matches the declared patches.
  - snap the apex onto the face: makes two of its own faces zero-area, which
    checkMesh also rejects, and it drags every neighbouring cell with it.
  - move the apex by a made-up displacement: valid only if EVERY cell sharing
    that node survives. That is the test this script performs, and the reason
    it exits non-zero when no move works.

Exits 0 if a single-node move clears the collapse, 1 if the repair needs an
edge collapse instead, 2 if the mesh cannot be parsed. Writes nothing.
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
TARGET_ASPECT = 1e-3          # apex height / sqrt(face area) we want to reach

# number of field columns per element type AFTER the tag, for skipping blocks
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


# ---------------------------------------------------------------- nodes
i = find("$Nodes")
if i < 0:
    print("FAIL no $Nodes block; not a Gmsh 4.x file"); sys.exit(2)
nb, n_nodes, _a, _b = (int(x) for x in lines[i + 1].split())
j = i + 2
nid, nxyz = [], []
for _ in range(nb):
    _d, _e, par, cnt = (int(x) for x in lines[j].split()); j += 1
    if par:
        # parametric blocks interleave tag + coords on each line
        for _k in range(cnt):
            f = lines[j].split(); j += 1
            nid.append(int(f[0])); nxyz.append((float(f[1]), float(f[2]), float(f[3])))
    else:
        # Gmsh 4.1: ALL tags first, THEN all coordinate triples (block scope,
        # not per line). Reading tag x y z per line raises
        # "not enough values to unpack (expected 3, got 1)".
        tags = [int(lines[j + _k]) for _k in range(cnt)]; j += cnt
        for _k in range(cnt):
            f = lines[j].split(); j += 1
            nid.append(tags[_k])
            nxyz.append((float(f[0]), float(f[1]), float(f[2])))
nodes = np.array(nxyz); ids = np.array(nid, np.int64)
if len(ids) != n_nodes:
    print(f"FAIL node count {len(ids)} != declared {n_nodes}"); sys.exit(2)
order = np.argsort(ids); ids_s = ids[order]

def rows(tags):
    pos = np.clip(np.searchsorted(ids_s, tags.ravel()), 0, len(ids_s) - 1)
    ok = np.array_equal(ids_s[pos], tags.ravel())
    return ok, order[pos].reshape(tags.shape)

# ---------------------------------------------------------------- elements
i = find("$Elements")
if i < 0:
    print("FAIL no $Elements block"); sys.exit(2)
eb, n_elems, _a, _b = (int(x) for x in lines[i + 1].split())
j = i + 2
tets, tri_ents, tri_conn = [], [], []
for _ in range(eb):
    _d, ent, etype, cnt = (int(x) for x in lines[j].split()); j += 1
    for _k in range(cnt):
        f = lines[j].split(); j += 1
        if etype == 4:
            tets.append([int(v) for v in f[1:5]])
        elif etype == 2:
            c = (int(f[1]), int(f[2]), int(f[3]))
            tri_conn.append(c); tri_ents.append(ent)
tets = np.array(tets, np.int64)

ok, tr = rows(tets)
if not ok:
    print("FAIL element references a node tag that is absent"); sys.exit(2)
p = nodes[tr]
vol = np.einsum("ij,ij->i", p[:, 1] - p[:, 0],
                np.cross(p[:, 2] - p[:, 0], p[:, 3] - p[:, 0])) / 6.0

bad_idx = np.where(np.abs(vol) < 1e-14)[0]
if len(bad_idx) == 0:
    print("PASS no degenerate tet; nothing to repair")
    sys.exit(0)
if len(bad_idx) > 1:
    print(f"note: {len(bad_idx)} degenerate tets; analysing the first")
bad = int(bad_idx[0])
conn = tets[bad]
print(f"collapsed tet: index {bad}  nodes {conn.tolist()}  V={vol[bad]:+.3e} m3")

xyz = p[bad]

# Which apex is 'off the face'? The one whose opposite face has the largest
# area - that is the face it should have been lifted off.
best = None
for omit in range(4):
    idx = [q for q in range(4) if q != omit]
    q = xyz[idx]
    nrm = np.cross(q[1] - q[0], q[2] - q[0])
    a2 = np.linalg.norm(nrm)
    if a2 == 0:
        continue
    # SIGNED distance: which side of the face the apex is on decides the
    # direction it must be lifted. Taking abs() here silently asks for a move
    # through the face, which inverts the cell it was meant to repair.
    hs = float(np.dot(xyz[omit] - q[0], nrm / a2))
    if best is None or a2 > best[1]:
        best = (abs(hs), a2, omit, nrm / a2, q, hs)
if best is None:
    print("FAIL all four faces are zero-area; the tet is fully collapsed"); sys.exit(1)
h, a2, apex_local, nrm, face, h_signed = best
apex_tag = int(conn[apex_local])
# unit normal pointing from the face TOWARDS the apex, so delta > 0 always
# increases the apex height instead of pushing it through
lift = nrm if h_signed >= 0 else -nrm
print(f"apex node {apex_tag} (position {apex_local} in the tet) is {h:.3e} m "
      f"off a face of 2*area {a2:.3e} m2 (signed {h_signed:+.3e})")
print(f"face normal {np.round(nrm, 6).tolist()}")

# ---------------------------------------------------------------- neighbours
share = np.where((tets == apex_tag).any(axis=1))[0]
print(f"\ncells sharing node {apex_tag}: {len(share)}")
print(f"  volumes: min {vol[share].min():+.3e}  max {vol[share].max():+.3e} m3")
print(f"  already negative: {int((vol[share] < 0).sum())}")
print(f"  flat (|V| < 1e-12): {int((np.abs(vol[share]) < 1e-12).sum())}")

sqrt_a2 = np.sqrt(a2)
need = TARGET_ASPECT * sqrt_a2
print(f"\ntarget aspect {TARGET_ASPECT} on that face needs the apex {need:.3e} m "
      f"off it (currently {h:.3e} m)")

# ---------------------------------------------------------------- the test
moved_ok = False
for mult in (1.0, 2.0, 5.0, 10.0):
    delta = (need - h) * mult
    if delta <= 0:
        print(f"  x{mult}: already far enough")
        moved_ok = True
        continue
    newp = p[share].copy()
    for k, cell in enumerate(share):
        m = np.where(tets[cell] == apex_tag)[0][0]
        newp[k, m] += lift * delta
    # the apex node is ONE point shared by all these cells, so it must move by
    # the same delta in each; recompute every affected cell afterwards
    nv = np.einsum("ij,ij->i",
                   newp[:, 1] - newp[:, 0],
                   np.cross(newp[:, 2] - newp[:, 0], newp[:, 3] - newp[:, 0])) / 6.0
    worst = float(nv.min())
    collapsed_new = float(nv[np.where(share == bad)[0][0]]) if bad in share else float("nan")
    aspect_now = (h + delta) / sqrt_a2
    ok_here = worst > 0
    moved_ok = moved_ok or ok_here
    print(f"  displace {delta:.3e} m (x{mult:.0f}): min neighbour volume "
          f"{worst:+.3e} m3 (collapsed cell now {collapsed_new:+.3e}), "
          f"aspect {aspect_now:.2e}, {'OK' if ok_here else 'BREAKS A NEIGHBOUR'}")

# ------------------------------------------------- is the apex on the wall?
# Classify by GEOMETRY, not by entity tag. $Entities lines carry float bounding
# boxes, so a naive integer token reader desynchronises on the first coordinate;
# and the entity->physical map needs $Entities anyway. Geometric classification
# is checkable: the farfield must sit exactly on the bounding box, and every
# remaining boundary triangle is aircraft.
lo = nodes.min(axis=0); hi = nodes.max(axis=0)
tol = 1e-9
counts = {"aircraft": 0, "farfield": 0, "other": 0}
for c in tri_conn:
    if apex_tag not in c:
        continue
    q = nodes[np.searchsorted(ids_s, np.array(c))]
    on_box = bool(np.any((np.abs(q - lo) < tol).all(axis=1) |
                         (np.abs(q - hi) < tol).all(axis=1)))
    counts["farfield" if on_box else "aircraft"] += 1
print()
print(f"node {apex_tag} coordinate "
      f"{np.round(nodes[np.where(ids == apex_tag)[0][0]], 6).tolist()}")
print(f"boundary triangles using node {apex_tag}: {counts}")
if counts["aircraft"]:
    print("  -> the node IS on the aircraft wall, so moving it reshapes the "
          "solid surface the polar is measured against")
elif counts["farfield"]:
    print("  -> the node is on the farfield, so moving it perturbs the "
          "boundary condition surface")
else:
    print("  -> the node is on no boundary patch; a move would only perturb "
          "the volume interior")

# ---------------------------------------------------------------- verdict
if moved_ok:
    print("\nPASS a single-node move exists that keeps every neighbour positive")
    sys.exit(0)
print("\nFAIL no single-node move clears the collapse without inverting a "
      "neighbour; the repair is an edge collapse (merge the apex into one of "
      "its three neighbours), which re-triangulates the patch")
sys.exit(1)
