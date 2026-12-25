"""Round 60: where exactly are the elements above the 350 MPa allowable?

Reads the corrected-axis s1 field (spin Z, aero DOF 3) and maps each over-allowable
element onto the root section: x-root, and a section-fixed (u,w) frame where u is
along the chord (LE->TE) and w is through the thickness. The section is sampled
from the STL at the element's x, so 'distance from TE' is a real geometric distance.
"""
import json
import math
import os

import numpy as np

from round60_section import load_stl, section_loop, STL

EDF2 = r"D:\ep-audit-evidence\push\drone-mech\highspeed_edf\gripen_v20\gripen\edf2"
DECK = os.path.join(EDF2, "fea", "refine2_validate", "s1_corrected", "m.inp")
DAT = os.path.join(EDF2, "fea", "refine2_validate", "s1_corrected", "m.dat")
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "round60_over350.json")


def parse_deck(path):
    nodes, tets = {}, []
    sec = None
    for line in open(path, errors="replace"):
        s = line.strip()
        if not s:
            continue
        if s.startswith("*"):
            up = s.upper()
            if up.startswith("*NODE"):
                sec = "n"
            elif up.startswith("*ELEMENT"):
                sec = "e"
            else:
                sec = None
            continue
        if sec == "n":
            p = s.split(",")
            if len(p) >= 4:
                nodes[int(p[0])] = (float(p[1]) * 1e3, float(p[2]) * 1e3, float(p[3]) * 1e3)
        elif sec == "e":
            p = s.split(",")
            if len(p) >= 5:
                tets.append([int(x) for x in p[1:5]])
    return nodes, tets


def main():
    nodes, tets = parse_deck(DECK)
    xmin = min(n[0] for n in nodes.values())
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
        c0 = np.mean([nodes[k] for k in tets[e - 1]], axis=0)
        recs.append(dict(vm=vm, e=e, x=float(c0[0]), y=float(c0[1]), z=float(c0[2])))
    recs.sort(key=lambda r: -r["vm"])

    # section frames at a few cuts
    tri = load_stl(STL)
    frames = {}
    for x0 in (12.0, 12.5, 12.85, 13.0, 13.5, 14.0):
        P = section_loop(tri, x0)
        y, z = P[:, 0], P[:, 1]
        y2, z2 = np.roll(y, -1), np.roll(z, -1)
        cr = y * z2 - z * y2
        A = 0.5 * cr.sum()
        cy = ((y + y2) * cr).sum() / (6 * A)
        cz = ((z + z2) * cr).sum() / (6 * A)
        # chord axis: LE is min (y+? ) — use the point farthest from the centroid
        # as TE; the opposite end is LE.
        d2 = (y - cy) ** 2 + (z - cz) ** 2
        te = int(np.argmax(d2))
        le = int(np.argmin(d2))
        ey, ez = y[te] - cy, z[te] - cz
        n = math.hypot(ey, ez)
        uy, uz = ey / n, ez / n          # unit vector centroid -> TE (chord)
        wy, wz = -uz, uy                 # through-thickness
        # half-thickness: max |w| over the section
        w = (y - cy) * wy + (z - cz) * wz
        u = (y - cy) * uy + (z - cz) * uz
        frames[x0] = dict(cy=cy, cz=cz, uy=uy, uz=uz, wy=wy, wz=wz,
                          u_min=float(u.min()), u_max=float(u.max()),
                          w_max=float(np.abs(w).max()),
                          te_y=float(y[te]), te_z=float(z[te]),
                          le_y=float(y[le]), le_z=float(z[le]),
                          chord=float(u.max() - u.min()))

    def frame_for(x):
        ks = sorted(frames.keys())
        k = min(ks, key=lambda q: abs(q - x))
        return frames[k]

    over = [r for r in recs if r["vm"] > 350.0]
    top = recs[:200]
    groups = []
    for r in over:
        f = frame_for(r["x"])
        u = (r["y"] - f["cy"]) * f["uy"] + (r["z"] - f["cz"]) * f["uz"]
        w = (r["y"] - f["cy"]) * f["wy"] + (r["z"] - f["cz"]) * f["wz"]
        dist_te = math.hypot(r["y"] - f["te_y"], r["z"] - f["te_z"])
        dist_le = math.hypot(r["y"] - f["le_y"], r["z"] - f["le_z"])
        r["u"] = u
        r["w"] = w
        r["dTE"] = dist_te
        r["dLE"] = dist_le
        r["pos"] = ("TE-corner" if (dist_te < 1.5 or u > f["u_max"] - 1.5)
                    else "LE-corner" if (dist_le < 1.5 or u < f["u_min"] + 1.5)
                    else "midspan")
    from collections import Counter
    c = Counter(r["pos"] for r in over)
    print("over-350 count", len(over), "positions", dict(c))
    print("\nworst 18 over-350:")
    for r in over[:18]:
        print("  vm=%7.1f xroot=%5.2f y=%6.2f z=%6.2f  u=%6.2f w=%5.2f  dTE=%5.2f dLE=%5.2f  %s"
              % (r["vm"], r["x"] - xmin, r["y"], r["z"], r["u"], r["w"],
                 r["dTE"], r["dLE"], r["pos"]))
    # percentiles of |w| and dTE for over-350
    print("\nover-350 dTE: min %.2f med %.2f max %.2f" % (
        min(r["dTE"] for r in over), np.median([r["dTE"] for r in over]),
        max(r["dTE"] for r in over)))
    print("over-350 |w|: med %.2f  max %.2f (w_max~%.2f)" % (
        np.median([abs(r["w"]) for r in over]),
        max(abs(r["w"]) for r in over), max(f["w_max"] for f in frames.values())))
    print("\nframes:")
    for k, f in frames.items():
        print("  x=%.2f  chord %.2f  w_max %.2f  TE(%.2f,%.2f) LE(%.2f,%.2f) centroid(%.2f,%.2f)"
              % (k, f["chord"], f["w_max"], f["te_y"], f["te_z"], f["le_y"], f["le_z"],
                 f["cy"], f["cz"]))
    json.dump(dict(over=over, top=top, frames=frames,
                   n_over=len(over),
                   pos_counts=dict(c)),
              open(OUT, "w"), indent=1)
    print("\nwrote", OUT)


if __name__ == "__main__":
    main()
