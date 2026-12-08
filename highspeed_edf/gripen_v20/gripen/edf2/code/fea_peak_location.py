#!/usr/bin/env python3
"""WHERE is the peak stress? Cheap, decisive corroboration of the singularity claim.

WHY THIS. The refinement pair already shows the signature (peak +45 %, p99 flat) but
a trend alone does not say WHY. If the peak sits at the blade/hub junction -- the sharp
re-entrant corner the programme's own blade_root_stress.json calls singular -- the
mechanism is confirmed. If the peak sat in the middle of the blade, the singularity
story would be wrong and the peak would be a genuine stress raiser.

This reads the already-solved .dat files, so it costs no solver time.

Reports, per refinement level:
  * the location of the peak element relative to the blade root plane (mm)
  * the peak as a multiple of p99 (a singularity shows a huge ratio)
  * the fraction of elements exceeding the allowable, with and without the top 1 %
"""
import glob
import json
import math
import os

WORK = "/mnt/d/ep-audit-evidence/push/drone-mech/highspeed_edf/gripen_v20/gripen/edf2/fea/refine2"


def parse_msh(path):
    nodes, tets = {}, []
    sec = None
    for line in open(path, errors="replace"):
        s = line.strip()
        if s.startswith("$Nodes"):
            sec = "n"; continue
        if s.startswith("$EndNodes"):
            sec = None; continue
        if s.startswith("$Elements"):
            sec = "e"; continue
        if s.startswith("$EndElements"):
            sec = None; continue
        if sec == "n" and s:
            p = s.split()
            if len(p) == 4:
                try:
                    nodes[int(p[0])] = tuple(float(p[i]) * 1e-3 for i in (1, 2, 3))
                except ValueError:
                    pass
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


def analyse(sdir):
    msh = os.path.join(sdir, "b.msh")
    dat = os.path.join(sdir, "m.dat")
    if not (os.path.exists(msh) and os.path.exists(dat)):
        return None
    nodes, tets = parse_msh(msh)
    if not nodes or not tets:
        return None
    xmin = min(nodes[n][0] for n in nodes)
    xmax = max(nodes[n][0] for n in nodes)

    # per-element von Mises
    vm = {}
    for line in open(dat, errors="replace"):
        p = line.split()
        if len(p) < 8:
            continue
        try:
            e = int(p[0]); int(p[1])
            sxx, syy, szz, sxy, sxz, syz = [float(x) for x in p[2:8]]
        except ValueError:
            continue
        v = math.sqrt(0.5 * ((sxx - syy) ** 2 + (syy - szz) ** 2 + (szz - sxx) ** 2)
                      + 3.0 * (sxy ** 2 + sxz ** 2 + syz ** 2)) / 1e6
        vm[e] = max(vm.get(e, 0.0), v)
    if not vm:
        return None

    vals = sorted(vm.values())
    n = len(vals)
    p99 = vals[max(0, int(0.99 * n) - 1)]
    peak_e = max(vm, key=vm.get)
    peak_v = vm[peak_e]

    # peak element centroid distance from the root plane, as % of blade radial extent
    t = tets[peak_e - 1]
    cx = sum(nodes[k][0] for k in t) / 4.0
    radial = (cx - xmin) * 1e3
    span = (xmax - xmin) * 1e3

    allow = 350.0
    over_all = 100.0 * sum(1 for v in vals if v > allow) / n
    over_no_top = 100.0 * sum(1 for v in vals[:-max(1, int(0.01 * n))] if v > allow) / n

    return dict(tets=n, peak_MPa=peak_v, p99_MPa=p99,
                peak_over_p99=peak_v / p99,
                peak_at_radial_mm=radial, blade_span_mm=span,
                peak_at_frac_of_span=radial / span,
                pct_over_allowable_all=over_all,
                pct_over_allowable_excluding_top1pct=over_no_top)


def main():
    print("%-6s %-7s %10s %9s %9s %12s %10s" %
          ("level", "tets", "peak", "p99", "peak/p99", "peak_at_mm", "span_frac"))
    rows = []
    for s in sorted(glob.glob(os.path.join(WORK, "s*"))):
        r = analyse(s)
        if not r:
            continue
        name = os.path.basename(s)
        rows.append((name, r))
        print("%-6s %-7d %10.1f %9.1f %9.1f %12.3f %10.3f"
              % (name, r["tets"], r["peak_MPa"], r["p99_MPa"], r["peak_over_p99"],
                 r["peak_at_radial_mm"], r["peak_at_frac_of_span"]))

    print()
    for name, r in rows:
        print("%s: peak is %.1fx p99; %.1f %% of elements exceed %.0f MPa overall, "
              "%.1f %% excluding the top 1 %%"
              % (name, r["peak_over_p99"], r["pct_over_allowable_all"], 350.0,
                 r["pct_over_allowable_excluding_top1pct"]))
    print()
    if rows:
        fr = [r["peak_at_frac_of_span"] for _, r in rows]
        print("Peak location as a fraction of blade span: %s"
              % ", ".join("%.3f" % f for f in fr))
        if all(f < 0.15 for f in fr):
            print("=> the peak sits AT THE BLADE ROOT (junction with the hub), i.e. the")
            print("   sharp re-entrant corner blade_root_stress.json calls singular.")
            print("   Combined with peak rising while p99 stays flat, the peak is a")
            print("   corner singularity: NOT a design stress.")
        else:
            print("=> the peak is NOT at the root, so the singularity explanation fails;")
            print("   the peak would be a real stress raiser and SF must use it.")
    json.dump({n: r for n, r in rows},
              open(os.path.join(WORK, "peak_location.json"), "w"), indent=1)
    print()
    print("wrote peak_location.json")


if __name__ == "__main__":
    main()