#!/usr/bin/env python3
"""Why is the SI bar reading 79.06 MPa when the closed form says 39.25?

Reading the *whole* stress distribution instead of the max, because a max alone
cannot distinguish "wrong load" from "right load, wrong extraction". Where the
profile is examined:

  * correct centrif: Sxx should decay as r^2 from the root, and the ROOT element
    should carry rho*w^2*L^2/2 = 39.25 MPa
  * if instead every element reads ~2x, the load magnitude is doubled
  * if the root element reads 39.25 but some other element reads 79, the extractor
    is picking up a spurious row (e.g. a different section of the .dat)

Also prints the element centroid radius so Sxx can be compared to rho*w^2*r^2/2
element by element -- that is the falsifiable test.
"""
import json
import math
import os
import subprocess

WORK = "/mnt/d/ep-audit-evidence/push/drone-mech/highspeed_edf/gripen_v20/gripen/edf2/fea"
RHO, OMEGA, L, H, NX = 7850.0, 1000.0, 0.1, 0.005, 12


def build(d, dload):
    nodes, idx, nid = [], {}, 1
    for k in range(2):
        for j in range(2):
            for i in range(NX + 1):
                nodes.append((nid, L * i / NX, H * j, H * k))
                idx[(i, j, k)] = nid
                nid += 1
    elems, eid, cents = [], 1, {}
    for i in range(NX):
        c = [idx[(i, 0, 0)], idx[(i + 1, 0, 0)], idx[(i + 1, 1, 0)], idx[(i, 1, 0)],
             idx[(i, 0, 1)], idx[(i + 1, 0, 1)], idx[(i + 1, 1, 1)], idx[(i, 1, 1)]]
        elems.append([eid] + c)
        xs = [nodes[n - 1][1] for n in c]
        cents[eid] = sum(xs) / 8.0
        eid += 1
    fix = [idx[(0, j, k)] for j in range(2) for k in range(2)]
    lines = ["*HEADING", "bar profile", "*NODE, NSET=NALL"]
    lines += ["%d, %.8e, %.8e, %.8e" % n for n in nodes]
    lines.append("*ELEMENT, TYPE=C3D8, ELSET=EALL")
    lines += [", ".join(str(v) for v in e) for e in elems]
    lines.append("*NSET, NSET=FIX")
    lines.append(", ".join(str(v) for v in fix))
    lines += ["*SOLID SECTION, ELSET=EALL, MATERIAL=STEEL", "1.0",
              "*MATERIAL, NAME=STEEL", "*ELASTIC", "2.1e11, 0.3",
              "*DENSITY", "%.1f" % RHO,
              "*BOUNDARY", "FIX, 1, 3, 0.0",
              "*STEP, NAME=spin", "*STATIC", "1.0, 1.0",
              "*DLOAD", dload,
              "*EL PRINT, ELSET=EALL", "S",
              "*END STEP"]
    open(os.path.join(d, "m.inp"), "w").write("\n".join(lines) + "\n")
    return cents


def main():
    d = os.path.join(WORK, "diag")
    os.makedirs(d, exist_ok=True)
    dload = "EALL, CENTRIF, %.6e, 0.0,0.0,0.0, 0.0,0.0,1.0" % (OMEGA ** 2)
    cents = build(d, dload)
    r = subprocess.run(["ccx", "-i", "m"], cwd=d, capture_output=True, text=True, timeout=300)
    print("ccx rc", r.returncode)
    rows = {}
    for line in open(os.path.join(d, "m.dat"), errors="replace"):
        p = line.split()
        if len(p) < 8:
            continue
        try:
            e, ip = int(p[0]), int(p[1])
            sxx = float(p[2])
        except ValueError:
            continue
        rows.setdefault(e, []).append(sxx)
    print()
    print(" elem   r_mm    Sxx_MPa   rho*w2*r^2/2 (MPa)   ratio")
    for e in sorted(rows):
        xs = cents[e]
        sxx = max(rows[e], key=abs) / 1e6
        ref = RHO * OMEGA ** 2 * xs ** 2 / 2.0 / 1e6
        ratio = sxx / ref if ref > 1e-9 else float("nan")
        print("  %3d  %6.2f  %9.4f   %12.4f   %8.3f" % (e, xs * 1e3, sxx, ref, ratio))
    print()
    print("closed form at root r=L: %.3f MPa" % (RHO * OMEGA ** 2 * L ** 2 / 2 / 1e6))
    print("at centroid of element 1 (r=%.2f mm): %.3f MPa"
          % (cents[1] * 1e3, RHO * OMEGA ** 2 * cents[1] ** 2 / 2 / 1e6))


if __name__ == "__main__":
    main()