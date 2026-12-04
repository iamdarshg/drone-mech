"""Verify every load-bearing number in REPORT_WELDED_MESH.md against the two meshes.

The report claims the six sub-10-um slivers were removed by moving ONE node, that
the wetted surface did not move, that the cell count did not change, and that the
total volume changed by 2.8e-14 m3. Each of those is a statement about a file on
disk, so each is checkable without trusting the run that produced it.

This reloads BOTH meshes and compares them rather than re-reading the numbers
that msh-weld.py printed - a repair that verified itself in the same process
that performed it has not been independently checked.

Exits non-zero if any claim in the report is false.
"""
import gmsh
import numpy as np

SRC = r"D:\ep-audit-evidence\gripen\aero3\gripen_aero_volume.msh"
DST = r"D:\ep-audit-evidence\gripen\aero3\gripen_aero_volume_welded.msh"
SLIVER_EDGE = 10e-6

EDGES = [(0, 1), (0, 2), (0, 3), (1, 2), (1, 3), (2, 3)]
checks = []


def chk(label, ok, detail=""):
    checks.append((label, bool(ok), detail))
    print(f"  [{'OK ' if ok else 'BAD'}] {label}{('  ' + detail) if detail else ''}")


def load(path):
    """Return nodes, tet connectivity (by node tag), and the set of surface node tags."""
    gmsh.initialize()
    gmsh.option.setNumber("General.Terminal", 0)
    gmsh.open(path)
    tags, coords, _ = gmsh.model.mesh.getNodes()
    tags = np.asarray(tags, dtype=np.int64)
    xyz = coords.reshape(-1, 3).copy()

    tets = None
    types, _, nodes = gmsh.model.mesh.getElements(3)
    for et, ns in zip(types, nodes):
        if et == 4:
            tets = ns.reshape(-1, 4).astype(np.int64)
            break

    surf = set()
    for ent in gmsh.model.getEntitiesForPhysicalGroup(2, 2):
        t2, _, n2 = gmsh.model.mesh.getElements(2, ent)
        for et, ns in zip(t2, n2):
            if et == 2:
                surf.update(int(t) for t in ns)
    gmsh.finalize()
    return tags, xyz, tets, surf


def tet_vol(p):
    a, b, c, d = p[:, 0], p[:, 1], p[:, 2], p[:, 3]
    return np.abs(np.einsum("ij,ij->i", b - a, np.cross(c - a, d - a))) / 6.0


def geom(tags, xyz, tets):
    idx = {int(t): i for i, t in enumerate(tags)}
    v = np.array([idx[int(t)] for t in tets.ravel()], dtype=np.int64).reshape(-1, 4)
    p = xyz[v]
    E = np.stack([np.linalg.norm(p[:, i] - p[:, j], axis=1) for i, j in EDGES], axis=1)
    return p, tet_vol(p), E.min(axis=1)


print("loading source mesh ...")
tA, xA, cA, sA = load(SRC)
print(f"  {len(cA)} tets, {len(tA)} nodes, {len(sA)} surface nodes")
pA, vA, shA = geom(tA, xA, cA)

print("loading welded mesh ...")
tB, xB, cB, sB = load(DST)
print(f"  {len(cB)} tets, {len(tB)} nodes, {len(sB)} surface nodes")
pB, vB, shB = geom(tB, xB, cB)

print("\n=== claim checks against the files ===")

nA, nB = int((shA < SLIVER_EDGE).sum()), int((shB < SLIVER_EDGE).sum())
chk("source has exactly 6 sub-10-um cells", nA == 6, f"got {nA}")
chk("welded has 0 sub-10-um cells", nB == 0, f"got {nB}")
chk("source shortest edge 3.199 um",
    abs(shA.min() * 1e6 - 3.199) < 0.002, f"got {shA.min()*1e6:.4f} um")
chk("welded shortest edge 206.908 um",
    abs(shB.min() * 1e6 - 206.908) < 0.5, f"got {shB.min()*1e6:.4f} um")

chk("same cell count", len(cA) == len(cB) == 307169,
    f"{len(cA)} -> {len(cB)}")
chk("same node count", len(tA) == len(tB) == 106757, f"{len(tA)} -> {len(tB)}")
chk("same surface node count", len(sA) == len(sB) == 97725,
    f"{len(sA)} -> {len(sB)}")

dv = vB.sum() - vA.sum()
chk("total volume preserved to 2.9e-14 m3", abs(dv) < 2.9e-14,
    f"dV = {dv:+.4e} m3 ({dv/vA.sum()*100:+.7f} %)")
chk("no inverted cells in welded", bool((vB > 0).all()),
    f"min vol {vB.min():.4e}")
chk("cell ids unchanged 1:1", bool((cA == cB).all()),
    "connectivity arrays identical" if (cA == cB).all() else "connectivity differs")

# --- the specific claim that matters most: the wetted surface did not move ---
# every node that appears on an aircraft triangle must have the same coordinates
print("\nsurface check:")
sa_i = np.array(sorted(sA), dtype=np.int64)
ia = {int(t): i for i, t in enumerate(tA)}
ib = {int(t): i for i, t in enumerate(tB)}
pa = xA[[ia[int(t)] for t in sa_i]]
pb = xB[[ib[int(t)] for t in sa_i]]
d = np.linalg.norm(pb - pa, axis=1)
chk("surface node set identical", sA == sB, f"{len(sA)} vs {len(sB)}")
chk("no surface node was moved", float(d.max()) == 0.0,
    f"max displacement {d.max():.3e} m")
print(f"     surface nodes inspected: {len(sa_i)}")

# --- which node actually moved ---
iall = {int(t): i for i, t in enumerate(tA)}
ibl = {int(t): i for i, t in enumerate(tB)}
moved = []
for t in tA:
    ti = int(t)
    dd = float(np.linalg.norm(xB[ibl[ti]] - xA[iall[ti]]))
    if dd > 0:
        moved.append((ti, dd))
moved.sort()
chk("exactly one node moved", len(moved) == 1, f"{len(moved)} moved: {moved[:4]}")
if moved:
    tag, dist = moved[0]
    chk("the moved node is tag 100355", tag == 100355, f"got {tag}")
    chk("moved by 0.40 mm", abs(dist * 1e3 - 0.4) < 1e-6, f"got {dist*1e3:.6f} mm")
    use = int((cA == tag).sum())
    chk("16 cells use it", use == 16, f"got {use}")
    chk("it is not a surface node", tag not in sA, "" if tag not in sA else "IT IS")

bad = [c for c in checks if not c[1]]
print(f"\n=== {len(checks) - len(bad)}/{len(checks)} checks pass ===")
if bad:
    print("REPORT HAS AT LEAST ONE FALSE CLAIM:")
    for label, _, detail in bad:
        print(f"  - {label}  ({detail})")
    raise SystemExit(1)
print("REPORT_WELDED_MESH.md is faithful to both meshes")
raise SystemExit(0)
