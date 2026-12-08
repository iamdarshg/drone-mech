#!/usr/bin/env python3
"""Is the 1630 MPa peak REAL, or the documented sharp-corner singularity?

WHY THIS CHECK EXISTS. The first successful blade run returned

    mean |Sxx|          20.75 MPa
    max von Mises     1630.80 MPa      -> SF 0.21 against a 350 MPa allowable

Reporting "SF 0.21, the blade fails" on that number would be wrong if the peak sits
on the re-entrant corner where the blade surface meets the hub cylinder. The
programme's OWN blade_root_stress.json already records exactly that:

    "joint_as_modelled": "blade surface meets the hub cylinder at a sharp re-entrant
     corner: a SINGULAR st..." 

A linear-elastic singularity has no converged value: refine the mesh and the peak
grows without bound, while the stress a short distance away converges. So the
discriminator is a mesh-refinement study:

  * if the PEAK grows ~without bound as the mesh refines while the value at a fixed
    offset from the corner is stable, the peak is a singularity artefact and the
    honest number is the converged one away from it;
  * if the peak is stable across refinements, it is a real stress concentration and
    SF 0.21 stands.

This does not "fix" anything. It decides which number may be quoted.
"""
import json
import math
import os
import subprocess
import sys

EDF2 = os.environ.get(
    "EDF2_ROOT",
    "/mnt/d/ep-audit-evidence/push/drone-mech/highspeed_edf/gripen_v20/gripen/edf2")
WORK = os.path.join(EDF2, "fea", "singularity")
STL = os.path.join(EDF2, "geometry", "stage1_blade.stl")

RPM, RHO, E, NU = 45500.0, 1550.0, 55.0e9, 0.30
OMEGA = RPM * 2.0 * math.pi / 60.0
G = 9.80665
F_AERO = 25.0
CTE, T_REF, T_HOT = 2.0e-6, 20.0, 29.6

# free-stream, aero, thermal only: isolate the STATIC stress field shape without
# the centrifugal field's own gradient, so the corner behaviour is clean
CHARS = [1.0, 0.7, 0.5]


def mesh(clmax):
    d = os.path.join(WORK, "cl%.2f" % clmax)
    os.makedirs(d, exist_ok=True)
    geo = os.path.join(d, "b.geo")
    with open(geo, "w") as fh:
        fh.write('Merge "%s";\n' % STL)
        fh.write("Mesh.CharacteristicLengthMax = %.3f;\n" % clmax)
        fh.write("Mesh.CharacteristicLengthMin = %.3f;\n" % (clmax * 0.45))
        fh.write("Mesh.ElementOrder = 1;\n")
        fh.write("Surface Loop(1) = Surface{:};\n")
        fh.write("Volume(1) = {1};\n")
        fh.write("Mesh 3;\n")
    r = subprocess.run(["gmsh", "-3", geo, "-format", "msh2", "-o",
                        os.path.join(d, "b.msh")], cwd=d,
                       capture_output=True, text=True, timeout=1200)
    return d, os.path.join(d, "b.msh")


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


def chunk(vals, w=16):
    v = [str(x) for x in vals]
    return [", ".join(v[i:i + w]) for i in range(0, len(v), w)]


def write_and_solve(d, nodes, tets):
    ids = sorted(nodes)
    xmin = min(nodes[n][0] for n in ids)
    root = [n for n in ids if nodes[n][0] < xmin + 0.0008]
    if len(root) < 3:
        return None
    L = ["*HEADING", "singularity probe", "*NODE, NSET=NALL"]
    L += ["%d, %.8e, %.8e, %.8e" % (n, *nodes[n]) for n in ids]
    L.append("*ELEMENT, TYPE=C3D4, ELSET=EALL")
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
                       text=True, timeout=3600)
    if r.returncode != 0:
        return None
    dat = os.path.join(d, "m.dat")
    if not os.path.exists(dat):
        return None

    # element centroid per element id
    cent = {}
    for i, t in enumerate(tets, 1):
        xs = [nodes[n] for n in t]
        cent[i] = tuple(sum(p[k] for p in xs) / 4.0 for k in range(3))

    recs = []
    for line in open(dat, errors="replace"):
        p = line.split()
        if len(p) < 8:
            continue
        try:
            e = int(p[0]); int(p[1])
            s = [float(x) for x in p[2:8]]
        except ValueError:
            continue
        sxx, syy, szz, sxy, sxz, syz = s
        vm = math.sqrt(0.5 * ((sxx - syy) ** 2 + (syy - szz) ** 2 + (szz - sxx) ** 2)
                       + 3.0 * (sxy ** 2 + sxz ** 2 + syz ** 2))
        recs.append((e, vm, cent.get(e)))
    if not recs:
        return None
    peak = max(r[1] for r in recs)
    # distance of each element from the root plane, in mm
    def dist(c):
        return (c[0] - xmin) * 1e3 if c else 0.0
    # bands away from the singular corner
    bands = {}
    for e, vm, c in recs:
        if c is None:
            continue
        dmm = dist(c)
        for lo in (0.0, 0.5, 1.0, 2.0):
            if dmm >= lo:
                bands.setdefault(lo, []).append(vm)
    out = dict(tets=len(tets), nodes=len(nodes), peak_MPa=peak / 1e6)
    for lo, vals in bands.items():
        out["max_above_%.1fmm_MPa" % lo] = max(vals) / 1e6
        out["mean_above_%.1fmm_MPa" % lo] = sum(vals) / len(vals) / 1e6
    return out


def main():
    os.makedirs(WORK, exist_ok=True)
    rows = []
    print("mesh refinement under the FULL five-load set")
    print("clmax   tets    peak       >0.5mm    >1.0mm    >2.0mm   (von Mises, MPa)")
    for cl in CHARS:
        d, msh = mesh(cl)
        nodes, tets = parse_msh(msh)
        if not tets:
            print("  %.2f  NO TETS" % cl)
            continue
        res = write_and_solve(d, nodes, tets)
        if not res:
            print("  %.2f  SOLVE FAILED (%d tets)" % (cl, len(tets)))
            continue
        rows.append((cl, res))
        print("  %.2f  %5d  %9.1f  %8.1f  %8.1f  %8.1f"
              % (cl, res["tets"], res["peak_MPa"],
                 res.get("max_above_0.5mm_MPa", float("nan")),
                 res.get("max_above_1.0mm_MPa", float("nan")),
                 res.get("max_above_2.0mm_MPa", float("nan"))))

    print()
    if len(rows) >= 2:
        first = rows[0][1]["peak_MPa"]
        last = rows[-1][1]["peak_MPa"]
        print("PEAK across refinement: %.1f -> %.1f MPa (ratio %.2f)"
              % (first, last, last / max(1e-9, first)))
        g1 = rows[0][1].get("max_above_1.0mm_MPa")
        g2 = rows[-1][1].get("max_above_1.0mm_MPa")
        if g1 and g2:
            print("value >1.0 mm from the root corner: %.1f -> %.1f MPa (ratio %.2f)"
                  % (g1, g2, g2 / g1))
            print()
            if last / max(1e-9, first) > 1.25 and abs(g2 / g1 - 1.0) < 0.15:
                print("VERDICT: the PEAK diverges under refinement while the value away")
                print("from the corner is stable => the peak is the sharp re-entrant corner")
                print("singularity, exactly as blade_root_stress.json warns. The peak must")
                print("NOT be quoted as a design stress; the converged off-corner value is")
                print("the honest one, and the corner needs a fillet.")
            else:
                print("VERDICT: the peak does not diverge with refinement, so it is a real")
                print("stress concentration, not a singularity. SF must use it.")
    json.dump([{ "clmax": c, **r} for c, r in rows],
              open(os.path.join(WORK, "singularity.json"), "w"), indent=1)
    print()
    print("wrote singularity.json")


if __name__ == "__main__":
    main()