"""Round 60: reconcile the two corrected-axis fields and localize the peak.

`refine2_zaxis/s1` (fea-audit run) and `refine2_validate/s1_corrected` (round 60)
are two solves of the same mesh (20378 tets) with the corrected spin axis. This
script parses the deck mesh embedded in m.inp, reads the .dat stress rows, and
reports identical band statistics on identical x-root bins, plus the exact
location of the >350 MPa cluster.
"""
import json
import math
import os

import numpy as np

EDF2 = r"D:\ep-audit-evidence\push\drone-mech\highspeed_edf\gripen_v20\gripen\edf2"
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "round60_reconcile.json")


def parse_deck(path):
    """Parse *NODE/*ELEMENT from the CalculiX deck; returns nodes,tets,root."""
    nodes, tets, root = {}, [], set()
    sec = None
    nsets = {}
    cur = None
    with open(path, errors="replace") as fh:
        for line in fh:
            s = line.strip()
            if not s:
                continue
            if s.startswith("*"):
                up = s.upper()
                if up.startswith("*NODE"):
                    sec = "n"; cur = None
                elif up.startswith("*ELEMENT"):
                    sec = "e"; cur = None
                elif up.startswith("*NSET"):
                    # e.g. *NSET, NSET=ROOT
                    name = None
                    for tok in s.split(","):
                        if tok.strip().upper().startswith("NSET="):
                            name = tok.split("=", 1)[1].strip().upper()
                    sec = "nset"; cur = name or "?"
                    nsets.setdefault(cur, set())
                elif up.startswith("*"):
                    sec = None; cur = None
                continue
            if sec == "n":
                p = s.split(",")
                if len(p) >= 4:
                    nodes[int(p[0])] = (float(p[1]), float(p[2]), float(p[3]))
            elif sec == "e":
                p = s.split(",")
                if len(p) >= 5:
                    tets.append([int(x) for x in p[1:5]])
            elif sec == "nset":
                for tok in s.split(","):
                    tok = tok.strip()
                    if tok:
                        try:
                            nsets[cur].add(int(tok))
                        except ValueError:
                            pass
    root = nsets.get("ROOT", set())
    return nodes, tets, root


def read_dat(path):
    rows = []
    for line in open(path, errors="replace"):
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
        rows.append((e, vm, s))
    return rows


def analyze(name, deck, dat):
    nodes, tets, root = parse_deck(deck)
    rows = read_dat(dat)
    xmin = min(n[0] for n in nodes.values()) * 1e3
    recs = []
    for e, vm, s in rows:
        c0 = np.mean([nodes[k] for k in tets[e - 1]], axis=0) * 1e3
        recs.append((vm, c0, e, s))
    recs.sort(key=lambda r: -r[0])
    arr = np.array([(r[0], r[1][0], r[1][1], r[1][2]) for r in recs])
    vms = arr[:, 0]
    n = len(vms)
    over = arr[arr[:, 0] > 350.0]
    top = arr[:max(1, int(0.01 * n))]
    bands = []
    for lo, hi in ((0, 0.3), (0.3, 0.6), (0.6, 1.0), (1.0, 1.5), (1.5, 2.0),
                   (2.0, 3.0), (3.0, 5.0), (5.0, 10.0), (10.0, 40.0)):
        m = (arr[:, 1] - xmin >= lo) & (arr[:, 1] - xmin < hi)
        if m.sum():
            bands.append(dict(lo=lo, hi=hi, n=int(m.sum()),
                              max=float(arr[m, 0].max()),
                              p99=float(np.percentile(arr[m, 0], 99)),
                              over350=int((arr[m, 0] > 350).sum())))
    return dict(name=name, nodes=len(nodes), tets=len(tets), rows=n,
                root_nodes=len(root),
                root_xroot_mm=float((max(nodes[k][0] for k in root) * 1e3 - xmin)
                                     if root else 0.0),
                xmin_mm=float(xmin), peak=float(vms.max()),
                p99=float(np.percentile(vms, 99)), p95=float(np.percentile(vms, 95)),
                median=float(np.median(vms)),
                sf_peak=350.0 / float(vms.max()),
                sf_p99=350.0 / float(np.percentile(vms, 99)),
                over350=int(len(over)),
                pct_over350=100.0 * len(over) / n,
                top1pct=dict(n=int(len(top)), xroot_min=float((top[:, 1] - xmin).min()),
                             xroot_med=float(np.median(top[:, 1] - xmin)),
                             xroot_max=float((top[:, 1] - xmin).max()),
                             y_range=[float(top[:, 2].min()), float(top[:, 2].max())],
                             z_range=[float(top[:, 3].min()), float(top[:, 3].max())],
                             share_xroot_lt1=float((top[:, 1] - xmin < 1.0).mean())),
                over350_bbox=dict(xroot=[float((over[:, 1] - xmin).min()),
                                         float((over[:, 1] - xmin).max())],
                                  y=[float(over[:, 2].min()), float(over[:, 2].max())],
                                  z=[float(over[:, 3].min()), float(over[:, 3].max())])
                if len(over) else None,
                bands=bands)


def main():
    runs = [
        ("refine2_zaxis/s1 (fea-audit)", "fea/refine2_zaxis/s1/m.inp", "fea/refine2_zaxis/s1/m.dat"),
        ("refine2_validate/s1_corrected (round60)", "fea/refine2_validate/s1_corrected/m.inp",
         "fea/refine2_validate/s1_corrected/m.dat"),
    ]
    out = []
    for name, deck, dat in runs:
        m = os.path.join(EDF2, deck)
        d = os.path.join(EDF2, dat)
        if not (os.path.exists(m) and os.path.exists(d)):
            print("MISSING", name)
            continue
        r = analyze(name, m, d)
        out.append(r)
        print("=" * 78)
        print(name)
        print("  nodes %d tets %d root_nodes %d (root xroot<=%.2f mm)  rows %d"
              % (r["nodes"], r["tets"], r["root_nodes"], r["root_xroot_mm"], r["rows"]))
        print("  peak %.1f  p99 %.1f  p95 %.1f  med %.1f  SF(peak) %.3f  SF(p99) %.3f"
              % (r["peak"], r["p99"], r["p95"], r["median"], r["sf_peak"], r["sf_p99"]))
        print("  >350: %d (%.2f%%)" % (r["over350"], r["pct_over350"]))
        print("  top1%%: xroot %.2f..%.2f (med %.2f), y %.2f..%.2f, z %.2f..%.2f, share<1mm %.1f%%"
              % (r["top1pct"]["xroot_min"], r["top1pct"]["xroot_max"],
                 r["top1pct"]["xroot_med"], r["top1pct"]["y_range"][0],
                 r["top1pct"]["y_range"][1], r["top1pct"]["z_range"][0],
                 r["top1pct"]["z_range"][1], 100 * r["top1pct"]["share_xroot_lt1"]))
        if r["over350_bbox"]:
            print("  >350 bbox: xroot %.2f..%.2f y %.2f..%.2f z %.2f..%.2f"
                  % (r["over350_bbox"]["xroot"][0], r["over350_bbox"]["xroot"][1],
                     r["over350_bbox"]["y"][0], r["over350_bbox"]["y"][1],
                     r["over350_bbox"]["z"][0], r["over350_bbox"]["z"][1]))
        for b in r["bands"]:
            print("    xroot %4.1f-%4.1f: n=%5d max=%7.1f p99=%6.1f >350=%d"
                  % (b["lo"], b["hi"], b["n"], b["max"], b["p99"], b["over350"]))
    json.dump(out, open(OUT, "w"), indent=1)
    print("\nwrote", OUT)


if __name__ == "__main__":
    main()
