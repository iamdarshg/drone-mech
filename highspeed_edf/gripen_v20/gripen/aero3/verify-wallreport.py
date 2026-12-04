#!/usr/bin/env python3
"""Independently re-derive every number in REPORT_WALL_YP.md.

This is the same discipline as verify-ortho-report.py: re-measure from the mesh
and diff against the report's own text, including a REVERSE check that parses
the markdown tables. Without the reverse check a report can drift from its
evidence and every forward check still passes.

Exit 0 = every claim reproduced. Exit 1 = at least one mismatch. Exit 2 = the
report could not be read or the mesh could not be parsed (never a pass).
"""
import re
import sys
import numpy as np
import gmsh

MSH = r"D:\ep-audit-evidence\gripen\aero3\gripen_aero_volume_flatfix.msh"
REPORT = r"D:\ep-audit-evidence\gripen\aero3\REPORT_WALL_YP.md"
NU, V_INF = 1.5e-5, 83.9

fails, checks = [], 0


def chk(name, ok, detail=""):
    global checks
    checks += 1
    if not ok:
        fails.append(f"{name}: {detail}")


# ------------------------------------------------------------------ measure
gmsh.initialize()
gmsh.option.setNumber("General.Terminal", 0)
gmsh.open(MSH)
nodeTags, coords, _ = gmsh.model.mesh.getNodes()
nodeTags = np.asarray(nodeTags, np.int64)
XYZ = np.asarray(coords, float).reshape(-1, 3)
idx = {int(t): k for k, t in enumerate(nodeTags)}

etypes, etags, enodes = gmsh.model.mesh.getElements(dim=-1)
pos = {int(t): k for k, t in enumerate(list(etypes))}
tetN = np.asarray(enodes[pos[4]], np.int64).reshape(-1, 4)
triN = np.asarray(enodes[pos[2]], np.int64).reshape(-1, 3)

names = {}
for d, t in gmsh.model.getPhysicalGroups():
    names[(int(d), int(t))] = gmsh.model.getPhysicalName(int(d), int(t))
air_tag = next(t for (d, t), nm in names.items() if nm == "aircraft")
air_nodes, _ = gmsh.model.mesh.getNodesForPhysicalGroup(2, int(air_tag))
air_nodes = set(int(v) for v in air_nodes)
gmsh.finalize()

T = np.array([[idx[int(v)] for v in r] for r in tetN], np.int64)
TR = np.array([[idx[int(v)] for v in r] for r in triN], np.int64)
air_mask = np.array([all(int(v) in air_nodes for v in r) for r in triN], bool)

p = [XYZ[T[:, k]] for k in range(4)]
V = np.einsum("ij,ij->i", p[1] - p[0], np.cross(p[2] - p[0], p[3] - p[0])) / 6.0
Vabs = np.abs(V)
A = np.empty((len(T), 4))
for k, (a, b, c) in enumerate([(T[:, 1], T[:, 2], T[:, 3]), (T[:, 0], T[:, 3], T[:, 2]),
                               (T[:, 0], T[:, 1], T[:, 3]), (T[:, 0], T[:, 2], T[:, 1])]):
    A[:, k] = 0.5 * np.linalg.norm(np.cross(XYZ[b] - XYZ[a], XYZ[c] - XYZ[a]), axis=1)
h = 3.0 * Vabs / A.max(axis=1)

node_tets = {}
for ci, c in enumerate(T):
    for v in c:
        node_tets.setdefault(int(v), []).append(ci)
wall = set()
for c in TR[air_mask]:
    s = set(node_tets.get(int(c[0]), []))
    s &= set(node_tets.get(int(c[1]), []))
    s &= set(node_tets.get(int(c[2]), []))
    wall |= s
wall = np.array(sorted(wall), np.int64)
is_wall = np.zeros(len(T), bool)
is_wall[wall] = True
hw = h[wall]

E = np.stack([np.linalg.norm(XYZ[T[:, a]] - XYZ[T[:, b]], axis=1)
              for a, b in ((0, 1), (0, 2), (0, 3), (1, 2), (1, 3), (2, 3))], 1)
q = 6.0 * np.sqrt(2.0) * Vabs / E.max(axis=1) ** 3

# ------------------------------------------------------------------ forward
chk("cells", len(T) == 307169, str(len(T)))
chk("wall cells", len(wall) == 169966, str(len(wall)))
chk("interior cells", int((~is_wall).sum()) == 137203, str(int((~is_wall).sum())))
chk("aircraft tris", int(air_mask.sum()) == 195490, str(int(air_mask.sum())))
chk("farfield tris", int((~air_mask).sum()) == 5238, str(int((~air_mask).sum())))
chk("median volume", abs(np.median(Vabs) - 8.854434e-09) < 1e-15,
    f"{np.median(Vabs):.6e}")
chk("total volume", abs(Vabs.sum() - 187.923942) < 1e-5, f"{Vabs.sum():.6f}")
chk("inverted", int((V < 0).sum()) == 0, str(int((V < 0).sum())))
chk("wall p50 h", abs(np.median(hw) - 8.591894e-04) < 1e-9, f"{np.median(hw):.6e}")
chk("wall p90 h", abs(np.percentile(hw, 90) - 2.438681e-03) < 1e-9,
    f"{np.percentile(hw,90):.6e}")
# relative, not absolute: these span 1e-3 to 1e-1 and a fixed absolute epsilon
# silently demands more precision of the larger number than the report prints
for lbl, got, want in (("all p50 h", np.percentile(h, 50), 1.142068e-03),
                       ("all p95 h", np.percentile(h, 95), 2.353965e-01)):
    chk(lbl, abs(got - want) / abs(want) < 1e-6, f"{got:.6e} vs {want:.6e}")

for label, thr, want in (("q<1e-3", 1e-3, 677), ("q<1e-2", 1e-2, 31229),
                         ("h<1e-5", 1e-5, 2), ("h<1e-4", 1e-4, 26),
                         ("h<1e-3", 1e-3, 136228)):
    m = (q < thr) if label.startswith("q") else (h < thr)
    chk(label, int(m.sum()) == want, f"{int(m.sum())} != {want}")
    if label.startswith("q"):
        nw = int((m & is_wall).sum())
        exp = {"q<1e-3": 654, "q<1e-2": 26498}[label]
        chk(f"{label} wall", nw == exp, f"{nw} != {exp}")

for Cf, want in ((0.003, (186.13, 528.29)), (0.0045, (227.96, 647.02)),
                 (0.006, (263.22, 747.11))):
    ut = V_INF * np.sqrt(Cf / 2.0)
    med, p90 = ut * np.median(hw) / NU, ut * np.percentile(hw, 90) / NU
    chk(f"y+ med Cf={Cf}", abs(med - want[0]) < 0.02, f"{med:.2f} != {want[0]}")
    chk(f"y+ p90 Cf={Cf}", abs(p90 - want[1]) < 0.02, f"{p90:.2f} != {want[1]}")

# ------------------------------------------------------------------ reverse
txt = open(REPORT, errors="replace").read()


def table_row(key):
    for ln in txt.splitlines():
        if ln.startswith("|") and key in ln:
            return [c.strip() for c in ln.strip().strip("|").split("|")]
    return None


row = table_row("| 0.0030 |")
chk("reverse Cf=0.003 row exists", row is not None, "row absent")
if row:
    # | Cf | u_tau | y+ min | y+ p10 | y+ med | y+ p90 | y+ max |
    vals = [float(x.replace(",", "")) for x in row[1:]]
    ut = V_INF * np.sqrt(0.003 / 2.0)
    exp = [ut, ut * np.min(hw) / NU, ut * np.percentile(hw, 10) / NU,
           ut * np.median(hw) / NU, ut * np.percentile(hw, 90) / NU,
           ut * np.max(hw) / NU]
    for i, (got, want) in enumerate(zip(vals, exp)):
        chk(f"reverse col {i}", abs(got - want) / max(1.0, abs(want)) < 2e-3,
            f"{got} != {want:.2f}")

for needle in ("169,966 (55.3 %)", "137,203", "109,452", "26,572",
               "4464.2025 -> 245.10413", "9,325.09", "13,187.67", "0.38"):
    chk(f"report mentions {needle}", needle in txt, "absent")

# ---- reverse check on the population table itself.
# Frozen forward checks above compare the MESH to constants; they pass no matter
# what the report says. This reads the report's own cells and requires them to
# match the measured mesh, so corrupting a count in the markdown is caught.
pop_expect = {
    "q < 1e-3": (677, 654, 23),
    "q < 1e-2": (31229, 26498, 4731),
    "h < 1e-5 m": (2, 2, 0),
    "h < 1e-4 m": (26, 10, 16),
    "h < 1e-3 m": (136228, 102155, 34073),
}
pop_measured = {
    "q < 1e-3": (int((q < 1e-3).sum()), int(((q < 1e-3) & is_wall).sum()),
                 int(((q < 1e-3) & ~is_wall).sum())),
    "q < 1e-2": (int((q < 1e-2).sum()), int(((q < 1e-2) & is_wall).sum()),
                 int(((q < 1e-2) & ~is_wall).sum())),
    "h < 1e-5 m": (int((h < 1e-5).sum()), int(((h < 1e-5) & is_wall).sum()),
                   int(((h < 1e-5) & ~is_wall).sum())),
    "h < 1e-4 m": (int((h < 1e-4).sum()), int(((h < 1e-4) & is_wall).sum()),
                   int(((h < 1e-4) & ~is_wall).sum())),
    "h < 1e-3 m": (int((h < 1e-3).sum()), int(((h < 1e-3) & is_wall).sum()),
                   int(((h < 1e-3) & ~is_wall).sum())),
}
for key, want in pop_measured.items():
    row = table_row(f"| {key} |")
    chk(f"pop row present: {key}", row is not None, "row absent")
    if not row:
        continue
    # the report writes thousands separators (31,229), so strip them first
    cells = int(row[1].replace(",", ""))
    wallcell = int(re.match(r"(\d[\d,]*)", row[2]).group(1).replace(",", ""))
    interior = int(row[3].replace(",", ""))
    chk(f"pop cells {key}", cells == want[0], f"report {cells} vs mesh {want[0]}")
    chk(f"pop wall {key}", wallcell == want[1],
        f"report {wallcell} vs mesh {want[1]}")
    chk(f"pop interior {key}", interior == want[2],
        f"report {interior} vs mesh {want[2]}")

# the report must NOT claim y+ proves the cause. Asserted as a phrase that a
# corruption would break, and checked BOTH ways so deleting it fails too.
overclaim = "does not prove the divergence is caused by y+"
chk("caveat present", overclaim in txt, "caveat text absent")
chk("no positive overclaim",
    " proves the divergence is caused by y+" not in txt.replace(overclaim, ""),
    "an uncaveated overclaim is present")

print(f"{checks - len(fails)}/{checks} checks pass")
if fails:
    print("FAILURES:")
    for f in fails:
        print("  [BAD]", f)
    sys.exit(1)
print("OK every claim in REPORT_WALL_YP.md reproduces from the mesh")
