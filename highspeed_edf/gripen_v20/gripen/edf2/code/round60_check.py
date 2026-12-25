"""Round 60: sanity checks on the corrected-axis s1 field (extraction, mesh, bands)."""
import math
from collections import Counter

import numpy as np

from round60_probe import read_msh, MSH, DAT


def main():
    nodes, tets = read_msh(MSH)
    xmin = min(n[0] for n in nodes.values()) * 1e3
    print("tets", len(tets), "xmin", xmin)
    xs = np.array([n[0] * 1e3 for n in nodes.values()])
    print("node x min/max", xs.min(), xs.max())
    for x0 in (11.5, 11.55, 12.0, 12.85, 13.0, 13.5, 20.0, 30.0):
        ids = [i for i, n in nodes.items() if abs(n[0] * 1e3 - x0) < 0.02]
        if ids:
            yy = [nodes[i][1] * 1e3 for i in ids]
            zz = [nodes[i][2] * 1e3 for i in ids]
            rr = [math.hypot(nodes[i][0], nodes[i][1]) * 1e3 for i in ids]
            print("slice x=%.2f n=%d y %.2f..%.2f z %.2f..%.2f r %.2f..%.2f"
                  % (x0, len(ids), min(yy), max(yy), min(zz), max(zz),
                     min(rr), max(rr)))
    rows = []
    for line in open(DAT, errors="replace"):
        p = line.split()
        if len(p) < 8:
            continue
        try:
            e = int(p[0]); ip = int(p[1]); s = [float(x) for x in p[2:8]]
        except ValueError:
            continue
        a, b, c, d, f, g = s
        vm = math.sqrt(0.5 * ((a - b) ** 2 + (b - c) ** 2 + (c - a) ** 2)
                       + 3.0 * (d * d + f * f + g * g)) / 1e6
        rows.append((e, ip, vm, s))
    print("dat rows", len(rows), "unique elems", len(set(r[0] for r in rows)))
    print("elem id range", min(r[0] for r in rows), max(r[1] for r in rows))
    c = Counter(r[0] for r in rows)
    print("ips per elem", Counter(c.values()))
    # centroid x per row
    print("first 6 element rows (centroid, vm):")
    for e in (1, 2, 3, 4, 5, 6):
        t = tets[e - 1]
        c0 = np.mean([nodes[k] for k in t], axis=0) * 1e3
        rr = [r for r in rows if r[0] == e][0]
        print("  elem %d  x %.4f y %.3f z %.3f  vm %.1f  sxx %.1f syy %.1f szz %.1f"
              % (e, c0[0], c0[1], c0[2], rr[2], rr[3][0] / 1e6, rr[3][1] / 1e6,
                 rr[3][2] / 1e6))
    # multi-IP handling: record the maximum vm per element as well
    per_elem = {}
    for e, ip, vm, s in rows:
        per_elem[e] = max(per_elem.get(e, 0.0), vm)
    vms = np.array(sorted(per_elem.values()))
    n = len(vms)
    print("per-element max vm: n=%d peak=%.1f p99=%.1f p95=%.1f median=%.1f"
          % (n, vms[-1], vms[max(0, int(0.99 * n) - 1)],
             vms[max(0, int(0.95 * n) - 1)], vms[n // 2]))
    print("rows-based: n=%d peak=%.1f p99=%.1f p95=%.1f median=%.1f"
          % (len(rows), np.percentile([r[2] for r in rows], 100),
             np.percentile([r[2] for r in rows], 99),
             np.percentile([r[2] for r in rows], 95),
             np.median([r[2] for r in rows])))
    # root band
    root = []
    for e, ip, vm, s in rows:
        t = tets[e - 1]
        c0 = np.mean([nodes[k] for k in t], axis=0) * 1e3
        if c0[0] - xmin < 0.1:
            root.append((e, vm, c0))
    print("root band (<0.1 mm) rows %d nonzero %d max %.1f"
          % (len(root), sum(1 for r in root if r[1] > 1e-6),
             max(r[1] for r in root)))
    nz = [r for r in root if r[1] > 1e-6]
    print("sample nonzero root rows:", [(r[0], round(r[1], 1),
                                         round(r[2][0] - xmin, 3)) for r in nz[:10]])
    # how many nodes are actually within 0.1 mm of xmin
    near = [i for i, n in nodes.items() if n[0] * 1e3 - xmin < 0.1]
    print("nodes within 0.1 mm of root plane:", len(near))


if __name__ == "__main__":
    main()
