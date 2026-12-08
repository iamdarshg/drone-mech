#!/usr/bin/env python3
"""Read whatever refinement levels have finished, from their .dat files.

The running job buffers stdout, so rather than wait on its log this reads the
solved level directories directly. It reports the same statistics (peak / p99 / p95
/ median von Mises) so the numbers are directly comparable with the job's own.
"""
import glob
import json
import math
import os

WORK = "/mnt/d/ep-audit-evidence/push/drone-mech/highspeed_edf/gripen_v20/gripen/edf2/fea/refine2"


def stats(dat):
    vms = []
    for line in open(dat, errors="replace"):
        p = line.split()
        if len(p) < 8:
            continue
        try:
            int(p[0]); int(p[1])
            sxx, syy, szz, sxy, sxz, syz = [float(x) for x in p[2:8]]
        except ValueError:
            continue
        vms.append(math.sqrt(0.5 * ((sxx - syy) ** 2 + (syy - szz) ** 2
                                    + (szz - sxx) ** 2)
                             + 3.0 * (sxy ** 2 + sxz ** 2 + syz ** 2)) / 1e6)
    if not vms:
        return None
    vms.sort()
    n = len(vms)
    return dict(rows=n, peak=vms[-1], p99=vms[max(0, int(0.99 * n) - 1)],
                p95=vms[max(0, int(0.95 * n) - 1)], p90=vms[max(0, int(0.90 * n) - 1)],
                median=vms[n // 2])


def main():
    rows = []
    for s in sorted(glob.glob(os.path.join(WORK, "s*"))):
        dat = os.path.join(s, "m.dat")
        if not os.path.exists(dat) or os.path.getsize(dat) == 0:
            print("%-4s not solved yet" % os.path.basename(s))
            continue
        st = stats(dat)
        msh = os.path.join(s, "b.msh")
        tets = 0
        if os.path.exists(msh):
            for line in open(msh, errors="replace"):
                p = line.split()
                if len(p) >= 3 and p[1] == "4":
                    tets += 1
        if st:
            rows.append(dict(level=os.path.basename(s), tets=tets, **st))
            print("%-4s tets=%-6d peak=%8.1f  p99=%7.1f  p95=%7.1f  p90=%7.1f  median=%6.1f"
                  % (os.path.basename(s), tets, st["peak"], st["p99"], st["p95"],
                     st["p90"], st["median"]))
    print()
    if len(rows) >= 2:
        a, b = rows[0], rows[-1]
        print("ratio over %.1fx more tets (%d -> %d):" % (b["tets"] / max(1, a["tets"]),
                                                          a["tets"], b["tets"]))
        for k in ("peak", "p99", "p95", "p90", "median"):
            print("  %-7s %.1f -> %.1f  (x%.3f)" % (k, a[k], b[k], b[k] / max(1e-9, a[k])))
        print()
        print("READ: a peak that climbs while p99/p95 settle means the peak is a")
        print("singularity or a bad-element artefact; the converged percentile is the")
        print("stress the material actually sees and is what an SF must use.")
    json.dump(rows, open(os.path.join(WORK, "partial.json"), "w"), indent=1)


if __name__ == "__main__":
    main()