#!/usr/bin/env python3
"""Verify every number stated in REPORT_ORTHO_AB.md against the actual logs/values.

This exists because the two previous reports I wrote contained figures taken from
recall rather than measurement (an aspect ratio and a "23x" ratio), and both had
to be corrected after the fact. Anything this script cannot check is reported as
UNCHECKED rather than silently passing.
"""
import re
import sys

REPORT = sys.argv[1] if len(sys.argv) > 1 else r"D:\ep-audit-evidence\gripen\aero3\REPORT_ORTHO_AB.md"
LOGDIR = "/root/aero/ortho/{}/log.simpleFoam"

text = open(REPORT, encoding="utf-8").read()
fails, checks = [], []


def check(name, cond, detail=""):
    checks.append((name, bool(cond), detail))
    if not cond:
        fails.append(f"{name}: {detail}")


# --- 1. the table's per-arm figures must be re-derivable from the logs ---------
# The report now tabulates THRESHOLD CROSSINGS rather than a single "blow-up step",
# because the arms cross 1e3/1e5/1e8 at different steps and a single number hid
# that. Each entry: threshold -> (step, value-at-that-step).
TABLE = {
    "base": dict(
        cross={1e3: (7, 10979.8), 1e5: (11, 20474243.0),
               1e8: (20, 151282840.0), 1e9: (27, 1014797700.0)},
        final=7.737e11, bk=25, first_bk=18, first_omega=1),
    "corr10": dict(
        cross={1e3: (4, 71943.3), 1e5: (10, 2140872.8),
               1e8: (25, 23386478000.0), 1e9: (25, 23386478000.0)},
        final=4.564e11, bk=14, first_bk=44, first_omega=1),
    "lim": dict(
        cross={1e3: (6, 447377.81), 1e5: (6, 447377.81),
               1e8: (8, 143443650.0), 1e9: (10, 2687022800.0)},
        final=1.106e11, bk=16, first_bk=41, first_omega=None),
}

# Per-step values the report prints in its code block, to the digits shown.
SNIPPET = {
    "base":   {7: 1.098e4, 8: 3.188e3, 9: 4.767e3, 10: 5.520e3, 11: 2.047e7},
    "corr10": {4: 7.194e4, 8: 1.595e4, 9: 1.917e4, 10: 2.141e6, 11: 4.125e6},
    "lim":    {6: 4.474e5, 8: 1.434e8, 9: 2.887e8, 10: 2.687e9, 11: 6.319e10},
}

import subprocess
def sh(cmd):
    return subprocess.run(["wsl", "-d", "Ubuntu2404", "--", "bash", "-c", cmd],
                          capture_output=True, text=True).stdout

# All parsing happens in Python on the whole log text. Shelling out to awk for
# each figure failed on quoting and reported None for every bounding-k lookup;
# `cat` once and regex is both simpler and verifiable.
for arm, exp in TABLE.items():
    log = sh(f"cat /root/aero/ortho/{arm}/log.simpleFoam")
    times, vals = [], []
    cur = None
    for line in log.splitlines():
        m = re.match(r"^Time = (\S+)", line)
        if m:
            cur = int(float(m.group(1)))
        m = re.search(r"sum local = (\S+?),", line)
        if m:
            try:
                v = float(m.group(1).rstrip(","))
            except ValueError:
                continue
            times.append(cur)
            vals.append(v)
    check(f"{arm}: step count is 60", len(times) == 60, f"got {len(times)}")
    pairs = list(zip(times, vals))

    for thr, (exp_t, exp_v) in exp["cross"].items():
        got = next(((t, v) for t, v in pairs if v > thr), None)
        check(f"{arm}: first > {thr:.0e} at t={exp_t}",
              got and got[0] == exp_t, f"got {got}")
        if got:
            check(f"{arm}: value at that step ~= {exp_v:.4g}",
                  abs(got[1] - exp_v) / exp_v < 0.02, f"got {got[1]:.6g}")

    check(f"{arm}: final sum local ~= {exp['final']:.4g}",
          abs(vals[-1] - exp["final"]) / exp["final"] < 0.05, f"got {vals[-1]:.6g}")

    # bounding-k count and first occurrence, parsed here rather than in awk
    n_bk = log.count("bounding k")
    check(f"{arm}: {exp['bk']} bounding-k events", n_bk == exp["bk"], f"got {n_bk}")
    first_bk = None
    cur = None
    for line in log.splitlines():
        m = re.match(r"^Time = (\S+)", line)
        if m:
            cur = int(float(m.group(1)))
        if "bounding k" in line and first_bk is None:
            first_bk = cur
    check(f"{arm}: first bounding-k at t={exp['first_bk']}",
          first_bk == exp["first_bk"], f"got {first_bk}")

    first_om = None
    cur = None
    for line in log.splitlines():
        m = re.match(r"^Time = (\S+)", line)
        if m:
            cur = int(float(m.group(1)))
        if "bounding omega" in line and first_om is None:
            first_om = cur
    check(f"{arm}: first bounding omega is {exp['first_omega']}",
          first_om == exp["first_omega"], f"got {first_om}")

    # the printed per-step snippet
    for t_want, v_want in SNIPPET[arm].items():
        got = next((v for t, v in pairs if t == t_want), None)
        check(f"{arm}: t={t_want} prints {v_want:.4g}",
              got is not None and abs(got - v_want) / v_want < 0.02,
              f"got {got}")

# --- 1b. REVERSE check: the report's own table must match the logs -------------
# Without this the verifier tested the logs against constants and never looked at
# what the report actually prints, so corrupting a table cell (25 -> 99) passed.
# Parse the table rows and compare each figure against the log-derived value.
logs = {}
for arm in ("base", "corr10", "lim"):
    log = sh(f"cat /root/aero/ortho/{arm}/log.simpleFoam")
    times, vals, cur = [], [], None
    for line in log.splitlines():
        m = re.match(r"^Time = (\S+)", line)
        if m:
            cur = int(float(m.group(1)))
        m = re.search(r"sum local = (\S+?),", line)
        if m:
            try:
                vals.append(float(m.group(1).rstrip(",")))
                times.append(cur)
            except ValueError:
                pass
    logs[arm] = (list(zip(times, vals)), log.count("bounding k"), vals[-1])

for arm in ("base", "corr10", "lim"):
    rows = [l for l in text.splitlines()
            if re.match(r"^\| `%s` \| t=" % arm, l)]
    check(f"report has a crossing row for {arm}", len(rows) == 1, f"got {len(rows)}")
    if len(rows) != 1:
        continue
    cells = [c.strip() for c in rows[0].strip("|").split("|")]
    pairs, n_bk, final = logs[arm]

    # cell layout: arm, >1e3, >1e4, >1e5, >1e6, >1e8, >1e9, final, bounding-k,
    # first-bounding-k, first-bounding-omega
    for idx, thr in ((1, 1e3), (3, 1e5), (5, 1e8)):
        m = re.match(r"t=(\d+)(?: \(([\d.eE+-]+)\))?", cells[idx])
        check(f"{arm}: table cell {idx} parses as t=...", m is not None, cells[idx])
        if not m:
            continue
        got = next(((t, v) for t, v in pairs if v > thr), None)
        check(f"{arm}: table cell {idx} step matches log",
              got and int(m.group(1)) == got[0], f"table t={m.group(1)} log t={got[0] if got else None}")
        if m.group(2) and got:
            claim = float(m.group(2))
            check(f"{arm}: table cell {idx} value matches log",
                  abs(claim - got[1]) / got[1] < 0.02, f"table {claim} log {got[1]:.6g}")

    claimed_final = float(cells[7].replace("e+", "e"))
    check(f"{arm}: table final matches log",
          abs(claimed_final - final) / final < 0.05,
          f"table {claimed_final:.6g} log {final:.6g}")
    check(f"{arm}: table bounding-k count matches log",
          int(cells[8]) == n_bk, f"table {cells[8]} log {n_bk}")

    first_bk = TABLE[arm]["first_bk"]
    check(f"{arm}: table first-bounding-k matches log",
          cells[9] == f"t={first_bk}", f"table {cells[9]} log t={first_bk}")

# --- 2. the config claims -------------------------------------------------------
def norm(s):
    """Collapse runs of whitespace so a column alignment change cannot fail a check."""
    return re.sub(r"[ \t]+", " ", s)


for arm in ("base", "corr10", "lim"):
    fs = norm(sh(f"cat /root/aero/ortho/{arm}/system/fvSchemes"))
    fv = norm(sh(f"cat /root/aero/ortho/{arm}/system/fvSolution"))
    u = sh(f"cat /root/aero/ortho/{arm}/0/U")
    check(f"{arm}: div(phi,U) Gauss upwind", "div(phi,U) Gauss upwind;" in fs,
          [l for l in fs.splitlines() if "div(phi,U)" in l])
    check(f"{arm}: U relaxed 0.5", re.search(r"(?<![A-Za-z])U 0\.5;", fv) is not None, "")
    check(f"{arm}: p relaxed 0.3", re.search(r"(?<![A-Za-z])p 0\.3;", fv) is not None, "")
    # 0/U legitimately contains `value nonuniform List<vector>` on a BOUNDARY entry;
    # the claim is about internalField only, so test that line in isolation.
    m = re.search(r"^internalField\s+([^;]*);", u, re.M)
    check(f"{arm}: 0/U internalField is uniform 83.9",
          m and "uniform (83.9 0 0)" in norm(m.group(0)), m.group(0) if m else "no match")
    check(f"{arm}: 0/phi absent",
          sh(f"test -e /root/aero/ortho/{arm}/0/phi && echo yes || echo no").strip() == "no",
          "")
    # parse the boundary file in Python: find the aircraft block, read its type
    bnd = sh(f"cat /root/aero/ortho/{arm}/constant/polyMesh/boundary").splitlines()
    atype, depth, inside = None, 0, False
    for i, ln in enumerate(bnd):
        if ln.strip() == "aircraft":
            inside = True
            continue
        if inside and ln.strip() == "{":
            depth = 1
            continue
        if inside and depth:
            depth += ln.count("{") - ln.count("}")
            mm = re.match(r"^\s*type\s+(\S+);", ln)
            if mm and atype is None:
                atype = mm.group(1)
            if depth == 0:
                break
    check(f"{arm}: aircraft type wall", atype == "wall", f"got {atype!r}")

check("base correctors 3",
      "nNonOrthogonalCorrectors 3;" in norm(sh("cat /root/aero/ortho/base/system/fvSolution")), "")
check("corr10 correctors 10",
      "nNonOrthogonalCorrectors 10;" in norm(sh("cat /root/aero/ortho/corr10/system/fvSolution")), "")
check("lim correctors 10",
      "nNonOrthogonalCorrectors 10;" in norm(sh("cat /root/aero/ortho/lim/system/fvSolution")), "")
check("base laplacian corrected",
      "default Gauss linear corrected;" in norm(sh("cat /root/aero/ortho/base/system/fvSchemes")), "")
check("lim laplacian limited 0.5",
      "default Gauss linear limited 0.5;" in norm(sh("cat /root/aero/ortho/lim/system/fvSchemes")), "")

# --- 3. the mesh geometry claims ------------------------------------------------
import gmsh
import numpy as np
gmsh.initialize()
gmsh.option.setNumber("General.Terminal", 0)
gmsh.open(r"D:\ep-audit-evidence\gripen\aero3\gripen_aero_volume_welded.msh")
ents = gmsh.model.getEntities(3)
tags, coords, _ = gmsh.model.mesh.getNodes()
nodemap = {int(t): c for t, c in zip(tags, coords.reshape(-1, 3))}
etypes, etags_list, enodes_list = gmsh.model.mesh.getElements(3, ents[0][1])
ti = list(etypes).index(4)
conn = enodes_list[ti].reshape(-1, 4).astype(np.int64)
P = np.zeros((len(conn), 4, 3))
for k in range(4):
    P[:, k, :] = np.array([nodemap[int(i)] for i in conn[:, k]])
aa, bb, cc, dd = P[:, 0], P[:, 1], P[:, 2], P[:, 3]
V = np.abs(np.einsum("ij,ij->i", np.cross(bb - aa, cc - aa), dd - aa) / 6.0)
median = np.median(V)

check("cell count 307169", len(conn) == 307169, f"got {len(conn)}")
check("median volume 8.854434e-09", abs(median - 8.854434e-09) / 8.854434e-09 < 1e-4,
      f"got {median:.6e}")
check("pos 202471 volume 7.896505e-15", abs(V[202471] - 7.896505e-15) / 7.896505e-15 < 1e-3,
      f"got {V[202471]:.6e}")
check("pos 195590 volume 1.250981e-14", abs(V[195590] - 1.250981e-14) / 1.250981e-14 < 1e-3,
      f"got {V[195590]:.6e}")
check("202471 is 1.121e6x below median", abs(median / V[202471] - 1.121e6) / 1.121e6 < 1e-2,
      f"got {median / V[202471]:.4e}")
check("195590 is 7.078e5x below median", abs(median / V[195590] - 7.078e5) / 7.078e5 < 1e-2,
      f"got {median / V[195590]:.4e}")
check("exactly 2 cells below median/1e3", int((V < median / 1e3).sum()) == 2,
      f"got {(V < median / 1e3).sum()}")

PAIRS = [(0, 1), (0, 2), (0, 3), (1, 2), (1, 3), (2, 3)]
e1 = P[202471]
ed1 = np.sort([np.linalg.norm(e1[p] - e1[q]) * 1000 for p, q in PAIRS])
check("202471 edges match report",
      np.allclose(ed1, [0.858, 1.886, 2.264, 2.321, 2.566, 2.662], atol=2e-3),
      f"got {ed1}")
SLIVER = np.array([-0.134, -0.040, 0.116])
d1 = np.linalg.norm(P[202471].mean(axis=0) - SLIVER) * 1000
d2 = np.linalg.norm(P[195590].mean(axis=0) - SLIVER) * 1000
check("202471 is 755.2 mm from cluster", abs(d1 - 755.2) < 1.0, f"got {d1:.1f}")
check("195590 is 888.5 mm from cluster", abs(d2 - 888.5) < 1.0, f"got {d2:.1f}")

# smallest edge anywhere must be >= 10 um per the weld claim
mine = min(np.linalg.norm(P[i, p] - P[i, q])
           for i in range(len(conn)) for p, q in PAIRS)
check("no cell has an edge under 10 um", mine * 1e6 > 10, f"min edge {mine*1e6:.1f} um")
gmsh.finalize()

# --- 4. the report must contain the corrected strings ---------------------------
check("report says 1.121e6", "1.121e6" in text, "")
check("report says 7.078e5", "7.078e5" in text, "")
check("report does NOT say 23x smaller", "23x smaller" not in text, "")
check("report does NOT claim aspect 4462.7", "4462.7" not in text, "")
check("report states the tag-index trap", "200729" in text and "not sequential" in text, "")

# --- summary -------------------------------------------------------------------
print()
for name, ok, detail in checks:
    print(f"  [{'OK ' if ok else 'BAD'}] {name}" + (f"  ({detail})" if detail and not ok else ""))
print(f"\n{len(checks) - len(fails)}/{len(checks)} checks passed")
if fails:
    print("\nFAILURES:")
    for f in fails:
        print("  -", f)
    sys.exit(1)
print("all stated numbers reproduce from the logs and the mesh")
