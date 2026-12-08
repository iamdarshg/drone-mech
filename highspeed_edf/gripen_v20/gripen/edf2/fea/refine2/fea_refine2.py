#!/usr/bin/env python3
"""REAL mesh refinement, by subdividing the STL rather than trusting clmax.

WHY THE FIRST REFINEMENT STUDY WAS INVALID. I varied Mesh.CharacteristicLengthMax
over 1.0 / 0.7 / 0.5 and got 1568 nodes / 4530 tets / an identical peak of
1630.8 MPa at all three, then reported "the peak does not diverge, so it is a real
stress concentration". Checking the meshes directly showed the three .msh files are
topologically IDENTICAL (same 1568 nodes, same 4530 tets, only float noise differs in
the hash). gmsh used the merged DISCRETE surface as a hard constraint and never
re-meshed it, so clmax changed nothing. A refinement study in which the mesh does not
change proves nothing, and the "not a singularity" verdict drawn from it is withdrawn.

So the refinement is forced at the source: each STL triangle is split 1->4 at its
edge midpoints (uniform midpoint subdivision, which preserves the surface exactly for
a planar facet and shrinks the facet to a quarter). 1x / 4x / 16x gives a genuine
family of surfaces, and gmsh must then fill a proportionally finer volume.

WHAT THE ANSWER MEANS
  * peak grows without bound while an off-corner value converges  => singularity
    (a sharp re-entrant corner has no finite elastic stress; refining always grows it)
  * peak converges                                                  => real
    concentration, and the safety factor must use it
The statistic compared is the peak, plus the 99th percentile, which is robust to a
single bad element and is the fairer figure for a surface with ill-shaped tets.
"""
import json
import math
import os
import subprocess
import sys

EDF2 = os.environ.get(
    "EDF2_ROOT",
    "/mnt/d/ep-audit-evidence/push/drone-mech/highspeed_edf/gripen_v20/gripen/edf2")
WORK = os.path.join(EDF2, "fea", "refine2")
STL = os.path.join(EDF2, "geometry", "stage1_blade.stl")
RPM, RHO, E, NU = 45500.0, 1550.0, 55.0e9, 0.30
OMEGA = RPM * 2.0 * math.pi / 60.0
G, F_AERO, CTE, T_REF, T_HOT = 9.80665, 25.0, 2.0e-6, 20.0, 29.6


def read_stl(path):
    import struct
    with open(path, "rb") as fh:
        fh.read(80)
        n = struct.unpack("<I", fh.read(4))[0]
        tris = []
        for _ in range(n):
            d = fh.read(50)
            if len(d) < 50:
                break
            tris.append(tuple(struct.unpack("<3f", d[12 + k * 12:24 + k * 12])
                              for k in range(3)))
    return tris


def write_stl(path, tris):
    import struct
    with open(path, "wb") as fh:
        fh.write(b"\0" * 80)
        fh.write(struct.pack("<I", len(tris)))
        for a, b, c in tris:
            # normal left zero; gmsh recomputes from winding
            fh.write(struct.pack("<3f", 0.0, 0.0, 0.0))
            for v in (a, b, c):
                fh.write(struct.pack("<3f", *v))
            fh.write(struct.pack("<H", 0))


def subdivide(tris):
    """Uniform 1->4 midpoint subdivision. Preserves the closed surface exactly."""
    out = []
    for a, b, c in tris:
        ab = tuple((a[i] + b[i]) / 2.0 for i in range(3))
        bc = tuple((b[i] + c[i]) / 2.0 for i in range(3))
        ca = tuple((c[i] + a[i]) / 2.0 for i in range(3))
        out += [(a, ab, ca), (ab, b, bc), (ca, bc, c), (ab, bc, ca)]
    return out


def mesh(d, stl):
    os.makedirs(d, exist_ok=True)
    geo = os.path.join(d, "b.geo")
    with open(geo, "w") as fh:
        fh.write('Merge "%s";\n' % stl)
        fh.write("Mesh.ElementOrder = 1;\n")
        fh.write("Surface Loop(1) = Surface{:};\n")
        fh.write("Volume(1) = {1};\n")
        fh.write("Mesh 3;\n")
    r = subprocess.run(["gmsh", "-3", geo, "-format", "msh2", "-o",
                        os.path.join(d, "b.msh")],
                       cwd=d, capture_output=True, text=True, timeout=2400)
    return os.path.join(d, "b.msh")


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
                    nodes[int(p[0])] = (float(p[1]) * 1e-3, float(p[2]) * 1e-3,
                                        float(p[3]) * 1e-3)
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


def chunk(v, w=16):
    v = [str(x) for x in v]
    return [", ".join(v[i:i + w]) for i in range(0, len(v), w)]


def solve(d, nodes, tets):
    ids = sorted(nodes)
    xmin = min(nodes[n][0] for n in ids)
    root = [n for n in ids if nodes[n][0] < xmin + 0.0006]
    if len(root) < 3:
        return None
    L = ["*HEADING", "refine2", "*NODE, NSET=NALL"]
    L += ["%d, %.8e, %.8e, %.8e" % (n, *nodes[n]) for n in ids]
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
          "EALL, CENTRIF, %.8e, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0" % (OMEGA ** 2),
          "*CLOAD"]
    per = F_AERO / len(ids)
    L += ["%d, 1, %.8e" % (n, per) for n in ids]
    L += ["*EL PRINT, ELSET=EALL", "S", "*END STEP"]
    open(os.path.join(d, "m.inp"), "w").write("\n".join(L) + "\n")
    r = subprocess.run(["ccx", "-i", "m"], cwd=d, capture_output=True,
                       text=True, timeout=5400)
    if r.returncode != 0:
        return None
    dat = os.path.join(d, "m.dat")
    if not os.path.exists(dat):
        return None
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
    k = max(0, int(0.99 * len(vms)) - 1)
    return dict(elems=len(tets), nodes=len(nodes), peak_MPa=vms[-1],
                p99_MPa=vms[k], p95_MPa=vms[max(0, int(0.95 * len(vms)) - 1)],
                median_MPa=vms[len(vms) // 2])


def main():
    os.makedirs(WORK, exist_ok=True)
    tris = read_stl(STL)
    print("base STL triangles: %d" % len(tris))
    print()
    print(" subdiv  tris     tets   peak_MPa   p99_MPa   p95_MPa   median")
    rows = []
    level = tris
    for si in range(4):
        d = os.path.join(WORK, "s%d" % si)
        os.makedirs(d, exist_ok=True)
        stl = os.path.join(d, "b.stl")
        write_stl(stl, level)
        msh = mesh(d, stl)
        nodes, tets = parse_msh(msh)
        if not tets:
            print("  x%-4d  %6d   NO TETS" % (4 ** si, len(level)))
            level = subdivide(level)
            continue
        res = solve(d, nodes, tets)
        if not res:
            print("  x%-4d  %6d   SOLVE FAILED" % (4 ** si, len(level)))
            level = subdivide(level)
            continue
        rows.append(dict(subdiv=4 ** si, tris=len(level), **res))
        print("  x%-4d  %6d  %6d  %9.1f  %8.1f  %8.1f  %7.1f"
              % (4 ** si, len(level), res["elems"], res["peak_MPa"],
                 res["p99_MPa"], res["p95_MPa"], res["median_MPa"]))
        level = subdivide(level)

    print()
    json.dump(rows, open(os.path.join(WORK, "refine2.json"), "w"), indent=1)
    if len(rows) < 2:
        print("INCONCLUSIVE: fewer than two usable meshes")
        return 1
    a, b = rows[0], rows[-1]
    print("peak   %.1f -> %.1f MPa (ratio %.2f)" % (a["peak_MPa"], b["peak_MPa"],
                                                    b["peak_MPa"] / a["peak_MPa"]))
    print("p99    %.1f -> %.1f MPa (ratio %.2f)" % (a["p99_MPa"], b["p99_MPa"],
                                                    b["p99_MPa"] / a["p99_MPa"]))
    print("p95    %.1f -> %.1f MPa (ratio %.2f)" % (a["p95_MPa"], b["p95_MPa"],
                                                    b["p95_MPa"] / a["p95_MPa"]))
    print()
    pr = b["peak_MPa"] / a["peak_MPa"]
    p99r = b["p99_MPa"] / a["p99_MPa"]
    if pr > 1.25 and p99r < 1.15:
        print("VERDICT: PEAK diverges (x%.2f) while p99 is stable (x%.2f)." % (pr, p99r))
        print("The peak is a singularity / bad-element artefact. Quote p99, not peak,")
        print("and record that the corner needs a fillet.")
    elif pr < 1.15 and p99r < 1.15:
        print("VERDICT: both peak and p99 CONVERGE. The stress is real; SF uses it.")
    else:
        print("VERDICT: mixed (peak x%.2f, p99 x%.2f) -- report both, claim neither"
              % (pr, p99r))
    print("wrote refine2.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())