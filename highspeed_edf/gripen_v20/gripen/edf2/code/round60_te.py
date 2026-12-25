"""Round 60: trailing-edge geometry and the singularity exponent at the root TE.

1. For sections along the span, report the TE thickness (distance between the upper
   and lower surfaces at 0.2 / 0.5 / 1 / 2 % chord from the TE) and the TE wedge
   angle. A finite TE radius bounds the stress; a mathematically sharp TE gives a
   singular field.
2. For the two corrected-axis meshes, bin the FE element stress by the in-section
   distance `r` from the TE line (not the distance from the root plane) and fit
   sigma ~ r^(-p). p ~ 0.5 is the classic crack/wedge singularity; p -> 0 is a
   finite concentration.
"""
import json
import math
import os

import numpy as np

from round60_section import load_stl, section_loop, STL
from round60_over350 import parse_deck

EDF2 = r"D:\ep-audit-evidence\push\drone-mech\highspeed_edf\gripen_v20\gripen\edf2"
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "round60_te.json")


def te_frame(P):
    y, z = P[:, 0], P[:, 1]
    y2, z2 = np.roll(y, -1), np.roll(z, -1)
    cr = y * z2 - z * y2
    A = 0.5 * cr.sum()
    cy = ((y + y2) * cr).sum() / (6 * A)
    cz = ((z + z2) * cr).sum() / (6 * A)
    d2 = (y - cy) ** 2 + (z - cz) ** 2
    te = int(np.argmax(d2))
    le = int(np.argmin(d2))
    ey, ez = y[te] - cy, z[te] - cz
    n = math.hypot(ey, ez)
    uy, uz = ey / n, ez / n
    wy, wz = -uz, uy
    u = (y - cy) * uy + (z - cz) * uz
    w = (y - cy) * wy + (z - cz) * wz
    return dict(cy=cy, cz=cz, te_y=float(y[te]), te_z=float(z[te]),
                le_y=float(y[le]), le_z=float(z[le]), uy=uy, uz=uz, wy=wy, wz=wz,
                u=u, w=w, chord=float(u.max() - u.min()),
                u_max=float(u.max()), u_min=float(u.min()))


def te_thicknesses(P, tf, fracs=(0.002, 0.005, 0.01, 0.02, 0.05)):
    """Thickness = upper-lower w separation in chord bands near the TE."""
    u, w = tf["u"], tf["w"]
    uhat = (u - tf["u_min"]) / max(tf["chord"], 1e-9)   # 0 at LE, 1 at TE
    out = {}
    for f in fracs:
        # band of chord within f of TE
        lo = 1.0 - f
        sel = uhat >= lo
        if sel.sum() < 2:
            continue
        out["%.3f" % f] = dict(n=int(sel.sum()),
                               w_span=float(w[sel].max() - w[sel].min()))
    return out


def te_wedge_deg(P):
    """Angle between the upper and lower surface tangents at the TE point."""
    y, z = P[:, 0], P[:, 1]
    # neighbours of the TE point (farthest from centroid)
    y2, z2 = np.roll(y, -1), np.roll(z, -1)
    cr = y * z2 - z * y2
    A = 0.5 * cr.sum()
    cy = ((y + y2) * cr).sum() / (6 * A)
    cz = ((z + z2) * cr).sum() / (6 * A)
    d2 = (y - cy) ** 2 + (z - cz) ** 2
    te = int(np.argmax(d2))
    a = np.array([y[te - 1] - y[te], z[te - 1] - z[te]])
    b = np.array([y[(te + 1) % len(y)] - y[te], z[(te + 1) % len(y)] - z[te]])
    na, nb = np.linalg.norm(a), np.linalg.norm(b)
    if na < 1e-9 or nb < 1e-9:
        return None
    cosang = float(np.dot(a, b) / (na * nb))
    cosang = max(-1.0, min(1.0, cosang))
    return math.degrees(math.acos(cosang))


def section_distance_to_te(r, tf):
    """Distance in the section plane from the TE point (line parallel to span)."""
    return np.hypot(r["y"] - tf["te_y"], r["z"] - tf["te_z"])


def build_recs(deck, dat):
    nodes, tets = parse_deck(deck)
    xmin = min(n[0] for n in nodes.values())
    recs = []
    for line in open(dat, errors="replace"):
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
        c0 = np.mean([nodes[k] for k in tets[e - 1]], axis=0)
        recs.append(dict(vm=vm, x=float(c0[0] - xmin), y=float(c0[1]), z=float(c0[2]),
                         sxx=float(s[0] / 1e6), syy=float(s[1] / 1e6),
                         szz=float(s[2] / 1e6), sxy=float(s[3] / 1e6)))
    return recs


def fit_exponent(rr, ss):
    m = (rr > 0.05) & (rr < 1.5) & (ss > 0)
    if m.sum() < 5:
        return None
    p = np.polyfit(np.log(rr[m]), np.log(ss[m]), 1)
    return dict(slope=float(p[0]), exponent=float(-p[0]), n=int(m.sum()),
                r_min=float(rr[m].min()), r_max=float(rr[m].max()))


def main():
    tri = load_stl(STL)
    out = dict(te={}, mesh={})
    print("== TE section geometry (span station x) ==")
    print("  x     chord  TE(y,z)        thickness@0.2% 0.5% 1% 2% 5%   wedge_deg")
    for x0 in (11.6, 12.0, 12.5, 12.85, 13.0, 13.5, 14.0, 15.0, 16.0, 18.0, 20.0, 25.0, 35.0):
        P = section_loop(tri, x0)
        if len(P) < 5:
            continue
        tf = te_frame(P)
        th = te_thicknesses(P, tf)
        wd = te_wedge_deg(P)
        out["te"]["%.2f" % x0] = dict(chord=tf["chord"], te=(tf["te_y"], tf["te_z"]),
                                      thick=th, wedge_deg=wd)
        print(" %5.2f  %5.2f  (%5.2f,%6.2f)  " % (x0, tf["chord"], tf["te_y"], tf["te_z"])
              + " ".join("%5.3f" % th[k]["w_span"] for k in ("0.002", "0.005", "0.010", "0.020", "0.050")
                         if k in th) + "   %.1f" % (wd if wd else -1))

    runs = [
        ("s0_zaxis", "fea/refine2_zaxis/s0/m.inp", "fea/refine2_zaxis/s0/m.dat"),
        ("s1_zaxis", "fea/refine2_zaxis/s1/m.inp", "fea/refine2_zaxis/s1/m.dat"),
        ("s1_corrected", "fea/refine2_validate/s1_corrected/m.inp",
         "fea/refine2_validate/s1_corrected/m.dat"),
    ]
    # TE line at the root: use the section at x=12.85 for distance
    tf = te_frame(section_loop(tri, 12.85))
    print("\n== singularity: stress vs distance from the TE point (in-section) ==")
    for name, deck, dat in runs:
        recs = build_recs(os.path.join(EDF2, deck), os.path.join(EDF2, dat))
        rr = np.array([section_distance_to_te(r, tf) for r in recs])
        ss = np.array([r["vm"] for r in recs])
        near = np.array([r for r in recs if section_distance_to_te(r, tf) < 2.5
                         and r["x"] < 14.0])
        bins = [(0, 0.1), (0.1, 0.2), (0.2, 0.4), (0.4, 0.7), (0.7, 1.0),
                (1.0, 1.5), (1.5, 2.5), (2.5, 5.0)]
        rows = []
        for lo, hi in bins:
            m = (rr >= lo) & (rr < hi) & (np.array([r["x"] for r in recs]) < 14.5)
            if m.sum():
                rows.append(dict(lo=lo, hi=hi, n=int(m.sum()),
                                 max=float(ss[m].max()),
                                 mean=float(ss[m].mean())))
        fit = fit_exponent(rr[np.array([r["x"] for r in recs]) < 14.5],
                           ss[np.array([r["x"] for r in recs]) < 14.5])
        out["mesh"][name] = dict(bins=rows, fit=fit)
        print(" %s   FIT sigma~r^(-p): p=%.2f  (n=%d, r %.2f..%.2f)"
              % (name, fit["exponent"] if fit else float("nan"),
                 fit["n"] if fit else 0, fit["r_min"] if fit else 0,
                 fit["r_max"] if fit else 0))
        for b in rows:
            print("    r %4.1f-%4.1f mm: n=%4d mean=%7.1f max=%7.1f"
                  % (b["lo"], b["hi"], b["n"], b["mean"], b["max"]))
    json.dump(out, open(OUT, "w"), indent=1)
    print("\nwrote", OUT)


if __name__ == "__main__":
    main()
