#!/usr/bin/env python3
"""Round 60 probe: where does the corrected-axis (Z) stress field actually live?

Reads the already-solved refine2_validate/s1_corrected/m.dat (Z spin, aero DOF 3)
together with refine2/s1/b.msh and reports per-band statistics against distance from
the root plane (x = 11.5 mm) and against in-plane position (y, z).
"""
import math
import os

import numpy as np

EDF2 = r"D:\ep-audit-evidence\push\drone-mech\highspeed_edf\gripen_v20\gripen\edf2"
MSH = os.path.join(EDF2, "fea", "refine2", "s1", "b.msh")
DAT = os.path.join(EDF2, "fea", "refine2_validate", "s1_corrected", "m.dat")


def read_msh(path):
    nodes, tets, sec = {}, [], None
    for line in open(path, errors="replace"):
        s = line.strip()
        if s == "$Nodes":
            sec = "n"; continue
        if s == "$EndNodes":
            sec = None; continue
        if s == "$Elements":
            sec = "e"; continue
        if s == "$EndElements":
            sec = None; continue
        if sec == "n" and s:
            p = s.split()
            if len(p) == 4:
                nodes[int(p[0])] = tuple(float(x) * 1e-3 for x in p[1:4])
        elif sec == "e" and s:
            p = s.split()
            if len(p) < 3:
                continue
            try:
                et, nt = int(p[1]), int(p[2])
            except ValueError:
                continue
            c = p[3 + nt:]
            if et == 4 and len(c) == 4:
                tets.append([int(x) for x in c])
    return nodes, tets


def main():
    nodes, tets = read_msh(MSH)
    xmin = min(n[0] for n in nodes.values()) * 1e3
    xmax = max(n[0] for n in nodes.values()) * 1e3
    print("nodes %d tets %d  x %.3f..%.3f mm" % (len(nodes), len(tets), xmin, xmax))
    recs = []
    for line in open(DAT, errors="replace"):
        p = line.split()
        if len(p) < 8:
            continue
        try:
            e = int(p[0]); int(p[1]); s = [float(x) for x in p[2:8]]
        except ValueError:
            continue
        a, b, c, d, f, g = s
        vm = math.sqrt(0.5 * ((a - b) ** 2 + (b - c) ** 2 + (c - a) ** 2)
                       + 3.0 * (d * d + f * f + g * g)) / 1e6
        recs.append((e, vm, s))
    print("rows", len(recs))
    rows = []
    for e, vm, s in recs:
        t = tets[e - 1]
        c0 = np.mean([nodes[k] for k in t], axis=0) * 1e3
        rows.append((vm, c0, e, s))
    rows.sort(key=lambda r: -r[0])
    print("top 12 elements:")
    for vm, c0, e, s in rows[:12]:
        print("  vm=%8.1f at x=%6.2f y=%6.2f z=%6.2f  sxx=%7.1f syy=%7.1f szz=%6.1f "
              "sxy=%6.1f sxz=%6.1f syz=%6.1f"
              % (vm, c0[0], c0[1], c0[2], s[0], s[1], s[2], s[3], s[4], s[5]))
    arr = np.array([(r[0], r[1][0], r[1][1], r[1][2]) for r in rows])
    print("\nby distance from root plane:")
    for lo, hi in ((0, 0.3), (0.3, 0.6), (0.6, 1.0), (1.0, 1.5), (1.5, 2.0),
                   (2.0, 3.0), (3.0, 5.0), (5.0, 10.0), (10.0, 40.0)):
        m = (arr[:, 1] - xmin >= lo) & (arr[:, 1] - xmin < hi)
        if m.sum():
            print("  x-root %4.1f-%4.1f mm: n=%5d max=%8.1f p99=%7.1f med=%6.1f"
                  % (lo, hi, m.sum(), arr[m, 0].max(),
                     np.percentile(arr[m, 0], 99), np.median(arr[m, 0])))
    # where are the top 1% by position?
    n1 = max(1, int(0.01 * len(rows)))
    top = arr[:n1]
    print("\ntop 1%% (%d rows): x-root range %.2f..%.2f  y %.2f..%.2f  z %.2f..%.2f"
          % (n1, (top[:, 1] - xmin).min(), (top[:, 1] - xmin).max(),
             top[:, 2].min(), top[:, 2].max(), top[:, 3].min(), top[:, 3].max()))
    print("  x-root median %.2f;  share with x-root < 1.0: %.1f%%"
          % (np.median(top[:, 1] - xmin),
             100.0 * float((top[:, 1] - xmin < 1.0).mean())))
    # root-plane elements only
    m = (arr[:, 1] - xmin) < 0.05
    print("root-plane elements (x-root < 0.05 mm): n=%d max=%.1f" % (m.sum(), arr[m, 0].max() if m.sum() else 0.0))


if __name__ == "__main__":
    main()
