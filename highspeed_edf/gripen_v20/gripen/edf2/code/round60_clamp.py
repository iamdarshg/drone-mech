"""Round 60: does the 3087 MPa peak depend on the root clamp depth?

The real rotor is a hub of radius 13.0 mm with the blade rooted at r=11.5 mm
(root_bite 1.5 mm, stage_geometry.py). The FE blade is a free body whose nodes
with x-root < 0.6 mm are clamped. That leaves a 0.9 mm "collar" of blade between
the clamp and the real hub surface, and the reported peak (3087 MPa, r=12.85 mm)
sits INSIDE the real hub (r < 13.0 mm). A stress there cannot exist in the
assembled rotor, so the question is whether the peak is a clamp-edge artefact.

This script re-solves the exact 20378-tet s1 mesh with clamp depths
0.6 / 1.0 / 1.5 (hub surface) / 2.0 / 2.5 / 3.0 mm and reports peak, p99 and
the peak location for each. Same mesh, same loads, only the fixed set changes.
"""
import json
import math
import os
import subprocess
import time

import numpy as np

from round60_over350 import parse_deck

EDF2 = r"D:\ep-audit-evidence\push\drone-mech\highspeed_edf\gripen_v20\gripen\edf2"
SRC = os.path.join(EDF2, "fea", "refine2_validate", "s1_corrected", "m.inp")
WORK = os.path.join(EDF2, "fea", "round60_clamp")
WSL = r"\\wsl$\Ubuntu2404\mnt\d\ep-audit-evidence\push\drone-mech\highspeed_edf\gripen_v20\gripen\edf2\fea\round60_clamp"
# WSL path seen from inside the distro
WSL_IN = "/mnt/d/ep-audit-evidence/push/drone-mech/highspeed_edf/gripen_v20/gripen/edf2/fea/round60_clamp"

RPM = 45500.0
OMEGA = RPM * 2.0 * math.pi / 60.0
RHO, E, NU = 1550.0, 55.0e9, 0.30
G, F_AERO, CTE, T_REF, T_HOT = 9.80665, 25.0, 2.0e-6, 20.0, 29.6
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "round60_clamp.json")


def chunk(v, w=16):
    v = [str(x) for x in v]
    return [", ".join(v[i:i + w]) for i in range(0, len(v), w)]


def write_deck(d, nodes, tets, root, name):
    ids = sorted(nodes)
    L = ["*HEADING", "round60 clamp %s" % name, "*NODE, NSET=NALL"]
    # parse_deck returns millimetres; the deck is written in metres (as the
    # source deck is), so scale back by 1e-3 here. Writing mm would inflate the
    # mesh 1000x and change every force/stress by 1e3/1e6.
    L += ["%d, %.8e, %.8e, %.8e" % (n, *(x * 1e-3 for x in nodes[n])) for n in ids]
    L += ["*ELEMENT, TYPE=C3D4, ELSET=EALL"]
    L += ["%d, %d, %d, %d, %d" % (i, *t) for i, t in enumerate(tets, 1)]
    L.append("*NSET, NSET=ROOT"); L += chunk(root)
    L.append("*NSET, NSET=ALLN"); L += chunk(ids)
    L += ["*SOLID SECTION, ELSET=EALL, MATERIAL=CFRP", "1.0",
          "*MATERIAL, NAME=CFRP", "*ELASTIC", "%.5e, %.3f" % (E, NU),
          "*DENSITY", "%.1f" % RHO, "*EXPANSION", "%.4e" % CTE,
          "*CONDUCTIVITY", "0.8", "*SPECIFIC HEAT", "1000.0",
          "*BOUNDARY", "ROOT, 1, 3, 0.0",
          "*INITIAL CONDITIONS, TYPE=TEMPERATURE", "ALLN, %.1f" % T_REF,
          "*STEP, NAME=c", "*STATIC", "1.0, 1.0",
          "*TEMPERATURE", "ALLN, %.1f" % T_HOT,
          "*DLOAD",
          "EALL, GRAV, %.5f, 0.0, 0.0, -1.0" % G,
          "EALL, CENTRIF, %.8e, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0" % (OMEGA ** 2),
          "*CLOAD"]
    per = F_AERO / len(ids)
    L += ["%d, 3, %.8e" % (n, per) for n in ids]
    L += ["*EL PRINT, ELSET=EALL", "S", "*END STEP"]
    open(os.path.join(d, "m.inp"), "w").write("\n".join(L) + "\n")


def run_ccx(d, tries=3):
    # WSL_IN is the PARENT work dir; cd into the case subdir, or ccx finds no
    # m.inp and exits 201 (silent: stdout is redirected into ccx.log).
    sub = os.path.basename(os.path.normpath(d))
    cmd = ["wsl", "-d", "Ubuntu2404", "--", "bash", "-lc",
           "cd %s/%s && rm -f m.dat m.frd m.sta m.cvg m.12d && ccx -i m > ccx.log 2>&1"
           % (WSL_IN, sub)]
    rc = 1
    for k in range(tries):
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=1800)
        rc = r.returncode
        if rc == 0:
            return 0
        print("   wsl rc=%s out=%r err=%r (try %d)" % (rc, r.stdout[:200], r.stderr[:200], k + 1))
        time.sleep(2.0)
    return rc


def stats(d, nodes, tets):
    xmin = min(n[0] for n in nodes.values())
    recs = []
    for line in open(os.path.join(d, "m.dat"), errors="replace"):
        p = line.split()
        if len(p) < 8:
            continue
        try:
            e = int(p[0]); int(p[1]); s = [float(x) for x in p[2:8]]
        except ValueError:
            continue
        a, b, c, f, g, h = s
        vm = math.sqrt(0.5 * ((a - b) ** 2 + (b - c) ** 2 + (c - a) ** 2)
                       + 3.0 * (f * f + g * g + h * h)) / 1e6
        c0 = np.mean([nodes[k] for k in tets[e - 1]], axis=0)
        recs.append((vm, float(c0[0] - xmin), float(c0[1]), float(c0[2])))
    recs.sort(key=lambda r: -r[0])          # descending: v[0] is the peak
    v = [r[0] for r in recs]
    n = len(v)
    # identical convention to the original ascending-rank script:
    # ascending index int(0.99*n)-1  ==  descending index n - int(0.99*n)
    return dict(n=n, peak=float(v[0]), p99=float(v[n - int(0.99 * n)]),
                p95=float(v[n - int(0.95 * n)]),
                median=float(v[n // 2]),
                over350=int(sum(1 for x in v if x > 350.0)),
                peak_xroot=recs[0][1], peak_y=recs[0][2], peak_z=recs[0][3],
                top5=[(round(r[0], 1), round(r[1], 2)) for r in recs[:5]])


def main():
    nodes, tets = parse_deck(SRC)
    xmin = min(n[0] for n in nodes.values())      # mm (parse_deck returns mm)
    depths = [0.6, 1.0, 1.5, 2.0, 2.5, 3.0]
    out = dict(xmin_mm=float(xmin), hub_r_mm=13.0, cases={})
    os.makedirs(WORK, exist_ok=True)
    for dep in depths:
        d = os.path.join(WORK, "d%.1f" % dep)
        os.makedirs(d, exist_ok=True)
        root = [n for n in nodes if (nodes[n][0] - xmin) < dep]
        write_deck(d, nodes, tets, root, "d%.1f" % dep)
        rc = run_ccx(d)
        if rc != 0 or not os.path.exists(os.path.join(d, "m.dat")):
            out["cases"]["%.1f" % dep] = dict(error="ccx failed rc=%s" % rc,
                                              n_root=len(root))
            print("depth %.1f  FAILED rc=%s" % (dep, rc))
            continue
        s = stats(d, nodes, tets)
        s["depth_mm"] = dep
        s["n_root"] = len(root)
        out["cases"]["%.1f" % dep] = s
        print("depth %.1f mm  root_nodes %4d  peak %7.1f (xroot %.2f)  p99 %6.1f  "
              "p95 %6.1f  med %5.1f  >350 %3d  SF(p99) %.2f"
              % (dep, len(root), s["peak"], s["peak_xroot"], s["p99"],
                 s["p95"], s["median"], s["over350"], 350.0 / s["p99"]))
    json.dump(out, open(OUT, "w"), indent=1)
    print("\nwrote", OUT)


if __name__ == "__main__":
    main()
