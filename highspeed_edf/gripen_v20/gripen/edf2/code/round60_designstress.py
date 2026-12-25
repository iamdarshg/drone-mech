"""Round 60: the design stress away from the sharp-TE corner, and its scaling.

The peak sits on the trailing-edge line where the blade leaves the hub (r~13 mm).
The TE is a razor wedge (~12 deg included) so the corner is a geometric
singularity; the peak therefore diverges with mesh refinement and is inadmissible
as a design stress. This script:

  1. measures each element's distance `d` to the LOCAL TE line (the span-varying
     TE point, not the root-plane point), and the local FE element size;
  2. reports max/p99 vs `d` for s0 (4527 tets) and s1 (20378 tets), in the root
     zone (xroot < 4 mm) and blade-wide;
  3. fits the upper envelope sigma(d) = A * d^(-p) on s1 and predicts the stress
     at d = 0.2/0.3/0.5/0.8/1.0 mm -> the residual stress if the TE corner is
     rounded/thickened to that radius;
  4. reports the "design stress" with the TE corner excluded (d >= 1.0, 1.5,
     2.0, 3.0 mm) and the resulting SF vs 350 MPa.
"""
import json
import math
import os

import numpy as np

from round60_section import load_stl, section_loop, STL
from round60_over350 import parse_deck
from round60_te import te_frame

EDF2 = r"D:\ep-audit-evidence\push\drone-mech\highspeed_edf\gripen_v20\gripen\edf2"
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "round60_designstress.json")
ALLOW = 350.0
SF_REQ = 1.5


def te_line(tri, xs):
    pts = []
    for x in xs:
        P = section_loop(tri, x)
        tf = te_frame(P)
        pts.append((x, tf["te_y"], tf["te_z"]))
    return np.array(pts)


def te_at(x, line):
    return np.array([np.interp(x, line[:, 0], line[:, 1]),
                     np.interp(x, line[:, 0], line[:, 2])])


def build(deck, dat, line, tri):
    nodes, tets = parse_deck(deck)
    xmin = min(n[0] for n in nodes.values())
    recs = []
    for line_d in open(dat, errors="replace"):
        p = line_d.split()
        if len(p) < 8:
            continue
        try:
            e = int(p[0]); int(p[1]); s = [float(x) for x in p[2:8]]
        except ValueError:
            continue
        a, b, c, d, f, g = s
        vm = math.sqrt(0.5 * ((a - b) ** 2 + (b - c) ** 2 + (c - a) ** 2)
                       + 3.0 * (d * d + f * f + g * g)) / 1e6
        t = tets[e - 1]
        c0 = np.mean([nodes[k] for k in t], axis=0)
        xr = c0[0] - xmin
        te = te_at(xr, line)
        dte = math.hypot(c0[1] - te[0], c0[2] - te[1])
        # local element size: mean edge of the tet
        P = [np.array(nodes[k]) for k in t]
        el = np.mean([np.linalg.norm(P[i] - P[j]) for i in range(4)
                      for j in range(i + 1, 4)])
        recs.append(dict(vm=vm, xroot=xr, y=float(c0[1]), z=float(c0[2]),
                         dte=dte, el=float(el)))
    return recs


def bins_for(recs, xmax):
    rr = np.array([r["dte"] for r in recs])
    ss = np.array([r["vm"] for r in recs])
    xr = np.array([r["xroot"] for r in recs])
    sel = xr < xmax
    rows = []
    for lo, hi in ((0, 0.15), (0.15, 0.3), (0.3, 0.5), (0.5, 0.8), (0.8, 1.2),
                   (1.2, 1.8), (1.8, 2.5), (2.5, 4.0), (4.0, 8.0)):
        m = sel & (rr >= lo) & (rr < hi)
        if m.sum():
            rows.append(dict(lo=lo, hi=hi, n=int(m.sum()),
                             max=float(ss[m].max()),
                             p99=float(np.percentile(ss[m], 99)),
                             mean=float(ss[m].mean()),
                             el=float(np.mean([r["el"] for r in recs
                                               if lo <= r["dte"] < hi and r["xroot"] < xmax])))
                              if m.sum() else 0.0)
    return rows


def excl_max(recs, xmax, dmin):
    v = [r["vm"] for r in recs if r["xroot"] < xmax and r["dte"] >= dmin]
    return dict(n=len(v), max=float(max(v)), p99=float(np.percentile(v, 99)),
                mean=float(np.mean(v)), dmin=dmin)


def fit_env(recs, xmax, dmax=1.6):
    """Upper-envelope fit of the singular field just outside the corner."""
    sel = [r for r in recs if r["xroot"] < xmax and 0.12 <= r["dte"] <= dmax]
    if len(sel) < 20:
        return None
    # per-bin max as the envelope
    db = sorted(set(round(r["dte"], 1) for r in sel))
    xs, ys = [], []
    for lo, hi in ((0.12, 0.2), (0.2, 0.3), (0.3, 0.45), (0.45, 0.65),
                   (0.65, 0.9), (0.9, 1.2), (1.2, 1.6)):
        m = [r["vm"] for r in sel if lo <= r["dte"] < hi]
        if len(m) >= 3:
            xs.append(math.sqrt(lo * hi))
            ys.append(max(m))
    xs, ys = np.array(xs), np.array(ys)
    if len(xs) < 3:
        return None
    p = np.polyfit(np.log(xs), np.log(ys), 1)
    A = float(math.exp(p[1]))
    expo = float(-p[0])
    pred = {("rho=%.2f" % rho): float(A * rho ** (-expo))
            for rho in (0.1, 0.2, 0.3, 0.5, 0.8, 1.0, 1.5)}
    resid = float(np.sqrt(np.mean((np.log(ys) - (p[0] * np.log(xs) + p[1])) ** 2)))
    return dict(A=A, exponent=expo, r2=1 - resid ** 2 if resid < 1 else 0.0,
                rms_log_resid=resid, n_bins=len(xs),
                bins=[(float(x), float(y)) for x, y in zip(xs, ys)],
                pred=pred)


def main():
    tri = load_stl(STL)
    line = te_line(tri, np.linspace(11.6, 20.0, 25))
    runs = [
        ("s0_corrected", "fea/refine2_validate/s0_corrected/m.inp",
         "fea/refine2_validate/s0_corrected/m.dat"),
        ("s1_corrected", "fea/refine2_validate/s1_corrected/m.inp",
         "fea/refine2_validate/s1_corrected/m.dat"),
    ]
    data = {}
    for name, deck, dat in runs:
        recs = build(os.path.join(EDF2, deck), os.path.join(EDF2, dat), line, tri)
        data[name] = recs

    out = dict(allow_MPa=ALLOW, sf_required=SF_REQ, te_line=line.tolist(),
               runs={})
    for name, recs in data.items():
        root = bins_for(recs, 4.0)
        allb = bins_for(recs, 50.0)
        env = fit_env(recs, 4.0)
        ex = {("d>=%.1f" % d): excl_max(recs, 4.0, d) for d in (1.0, 1.5, 2.0, 3.0)}
        exall = excl_max(recs, 50.0, 1.5)
        # element size at the peak element
        peak = max(recs, key=lambda r: r["vm"])
        out["runs"][name] = dict(root_zone_bins=root, all_bins=allb,
                                 envelope=env, excl=ex, excl_all_1p5=exall,
                                 peak=peak)
        print("=" * 78)
        print(name)
        print("  root zone (xroot<4 mm): max/p99 vs distance to local TE line")
        print("   d(mm)        n     mean     p99      max    elem_size")
        for b in root:
            print("   %4.1f-%4.1f  %5d  %7.1f  %7.1f  %7.1f   %.2f"
                  % (b["lo"], b["hi"], b["n"], b["mean"], b["p99"], b["max"], b["el"]))
        if env:
            print("  envelope sigma = %.0f * d^-(%.2f)  (rms log resid %.2f)"
                  % (env["A"], env["exponent"], env["rms_log_resid"]))
            print("  predicted peak at rounded corner radius: "
                  + ", ".join("%s:%.0f" % (k, v) for k, v in env["pred"].items()))
        for k, v in ex.items():
            print("  root zone %s: max %.1f  p99 %.1f  n=%d -> SF(max) %.2f"
                  % (k, v["max"], v["p99"], v["n"], ALLOW / v["max"]))
        print("  blade-wide d>=1.5: max %.1f  n=%d -> SF %.2f"
              % (exall["max"], exall["n"], ALLOW / exall["max"]))
        print("  peak element: vm=%.1f xroot=%.2f dte=%.2f el=%.2f"
              % (peak["vm"], peak["xroot"], peak["dte"], peak["el"]))

    # convergence of the peak and of the near-corner field vs local mesh size
    s0, s1 = data["s0_corrected"], data["s1_corrected"]
    p0 = max(s0, key=lambda r: r["vm"])
    p1 = max(s1, key=lambda r: r["vm"])
    el0 = np.mean([r["el"] for r in s0 if r["dte"] < 0.5 and r["xroot"] < 4.0])
    el1 = np.mean([r["el"] for r in s1 if r["dte"] < 0.5 and r["xroot"] < 4.0])
    out["convergence"] = dict(
        peak_s0=p0["vm"], peak_s1=p1["vm"], peak_ratio=p1["vm"] / p0["vm"],
        el_near_te_s0=float(el0), el_near_te_s1=float(el1),
        el_ratio=float(el0 / el1),
        p_implied=float(math.log(p1["vm"] / p0["vm"]) / math.log(el0 / el1))
        if el0 > el1 else None,
        dte_peak_s0=p0["dte"], dte_peak_s1=p1["dte"],
        xroot_peak_s0=p0["xroot"], xroot_peak_s1=p1["xroot"])
    print("\nconvergence:", json.dumps(out["convergence"], indent=1))
    json.dump(out, open(OUT, "w"), indent=1)
    print("\nwrote", OUT)


if __name__ == "__main__":
    main()
