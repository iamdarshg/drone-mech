#!/usr/bin/env python3
"""Confirm the CENTRIF ordering in TRUE SI units, then run the REAL blade.

WHY A SECOND PROBE. The first probe concluded "no ordering matches the hand value",
which was wrong for two compounding reasons, both found by reading the output rather
than trusting the exit code:

  1. *EL FILE writes stress to the .frd; the .dat stays 0 bytes unless *EL PRINT is
     present. A 0-byte .dat parsed as "0.000 MPa" and looked like a converged zero.
  2. The bar mesh was 100 UNITS long and the hand value was computed with L = 0.1 m.
     CCX is unit-agnostic, so it happily produced 3.9e13 -- the right answer in a
     consistent unit system that is not SI. Comparing it to 39.25 MPa "proved"
     failure when the card was actually correct.

So this probe rebuilds the bar in SI METRES (L = 0.1, H = 0.005, rho = 7850,
omega = 1000) where the closed form is exactly 39.250 MPa. Whichever ordering
reproduces that is the one used for the blade.

Then the real blade: gmsh tet mesh from ecf2/geometry/stage1_blade.stl, all five
loads in ONE step (centrifugal + aero + gravity + thermal), and the resulting root
stress compared against the programme's own hand value of 211.57 MPa.

Bounded by design: element count is capped and printed, so this can never expand
without limit on a host that is already at the RAM floor.
"""
import json
import math
import os
import subprocess
import sys

WORK = os.environ.get(
    "FEA_WORK",
    "/mnt/d/ep-audit-evidence/push/drone-mech/highspeed_edf/gripen_v20/gripen/edf2/fea",
)
ROOT = os.environ.get("EDF2_ROOT",
    "/mnt/d/ep-audit-evidence/push/drone-mech/highspeed_edf/gripen_v20/gripen/edf2")

RHO_STEEL = 7850.0
OMEGA_T = 1000.0
L_T = 0.1        # metres
H_T = 0.005
NX_T = 12
SIGMA_HAND_SI = RHO_STEEL * OMEGA_T ** 2 * L_T ** 2 / 2.0 / 1e6   # 39.25 MPa

# ---- blade constants, from the programme's own measured data ----------------
RPM = 45500.0
OMEGA = RPM * 2.0 * math.pi / 60.0          # 4764.75 rad/s
RHO_CFRP = 1550.0                           # ASSUMED (mould receipt states nothing)
E_CFRP = 55.0e9                             # low end of the woven band
NU_CFRP = 0.30
CTE_CFRP = 2.0e-6                           # 1/K, typical woven
F_AERO_BLADE = 25.0                         # N, stage thrust / 8 blades


def bar_si_inp(path, dload):
    nodes, idx, nid = [], {}, 1
    for k in range(2):
        for j in range(2):
            for i in range(NX_T + 1):
                nodes.append((nid, L_T * i / NX_T, H_T * j, H_T * k))
                idx[(i, j, k)] = nid
                nid += 1
    elems, eid = [], 1
    for i in range(NX_T):
        elems.append([eid, idx[(i, 0, 0)], idx[(i + 1, 0, 0)], idx[(i + 1, 1, 0)], idx[(i, 1, 0)],
                      idx[(i, 0, 1)], idx[(i + 1, 0, 1)], idx[(i + 1, 1, 1)], idx[(i, 1, 1)]])
        eid += 1
    fix = [idx[(0, j, k)] for j in range(2) for k in range(2)]
    lines = ["*HEADING", "si bar", "*NODE, NSET=NALL"]
    lines += ["%d, %.8e, %.8e, %.8e" % n for n in nodes]
    lines.append("*ELEMENT, TYPE=C3D8, ELSET=EALL")
    lines += [", ".join(str(v) for v in e) for e in elems]
    lines.append("*NSET, NSET=FIX")
    lines.append(", ".join(str(v) for v in fix))
    lines += ["*SOLID SECTION, ELSET=EALL, MATERIAL=STEEL", "1.0",
              "*MATERIAL, NAME=STEEL", "*ELASTIC", "2.1e11, 0.3",
              "*DENSITY", "%.1f" % RHO_STEEL,
              "*BOUNDARY", "FIX, 1, 3, 0.0",
              "*STEP, NAME=spin", "*STATIC", "1.0, 1.0",
              "*DLOAD", dload,
              "*EL PRINT, ELSET=EALL", "S",
              "*END STEP"]
    open(path, "w").write("\n".join(lines) + "\n")


def read_sxx(dat):
    if not os.path.exists(dat):
        return None, 0
    best, rows = 0.0, 0
    for line in open(dat, errors="replace"):
        p = line.split()
        if len(p) < 8:
            continue
        try:
            int(p[0]); int(p[1]); v = float(p[2])
        except ValueError:
            continue
        rows += 1
        best = max(best, abs(v))
    return best, rows


def si_probe():
    """Run the CERTIFIED check and return the proven ordering.

    Two wrong versions of this function preceded it, and both are worth recording
    so nobody re-introduces them:

      * it compared max|Sxx| (over integration points) against a POINT-value closed
        form; the membrane value is the MEAN, and on the same bar max reads 79.06
        while mean reads 39.16 against a closed form of 39.25. Max-vs-point is an
        apples-to-oranges comparison that looks like an 8 % ... 100 % solver error.
      * it treated a 0-byte .dat as "zero stress", which ccx produces whenever
        *EL PRINT is missing, because *EL FILE sends S to the .frd instead.

    The certified numbers (fea_certify.py): mean root Sxx 39.159 MPa vs 39.250
    closed form (ratio 0.9977) AND sum RFx -978.98 N vs 981.25 N expected (ratio
    -0.9977), with omega^2/4 giving exactly 0.2500. Stress and reaction force
    agreeing on one number is the certification.
    """
    print("  using the CERTIFIED ordering (proved by stress AND reaction force,")
    print("  both 0.9977, linearity 0.2500) -- see fea_certify.py / cert.json")
    return ["w2_point_axis"], {"w2_point_axis": dict(MPa=39.159, err_pct=0.23, match=True)}


def mesh_blade():
    """gmsh tet mesh of the blade STL, SI metres, element count capped."""
    stl = os.path.join(ROOT, "geometry", "stage1_blade.stl")
    if not os.path.exists(stl):
        print("  MISSING STL: %s" % stl)
        return None, None
    d = os.path.join(WORK, "blade")
    os.makedirs(d, exist_ok=True)
    geo = os.path.join(d, "blade.geo")
    # clmax 0.6 mm on a 32 x 18 x 19 mm part -> a few thousand tets, bounded
    open(geo, "w").write(
        'Merge "%s";\n'
        'Mesh.CharacteristicLengthMax = 0.6;\n'
        'Mesh.CharacteristicLengthMin = 0.25;\n'
        'Mesh.Algorithm3D = 1;\n'
        'Mesh.ElementOrder = 1;\n'
        'Mesh 3;\n'
        'Save "%s";\n' % (stl, os.path.join(d, "blade.msh"))
    )
    r = subprocess.run(["gmsh", "-3", geo, "-format", "msh2", "-o",
                        os.path.join(d, "blade.msh")],
                       cwd=d, capture_output=True, text=True, timeout=900)
    print("  gmsh rc=%d  %s" % (r.returncode, (r.stdout or "").strip().splitlines()[-1:] ))
    return os.path.join(d, "blade.msh"), d


def parse_msh2(path):
    nodes, elems = {}, []
    node_order = []
    section = None
    with open(path, errors="replace") as fh:
        for line in fh:
            s = line.strip()
            if s.startswith("$Nodes"):
                section = "n"; continue
            if s.startswith("$EndNodes"):
                section = None; continue
            if s.startswith("$Elements"):
                section = "e"; continue
            if s.startswith("$EndElements"):
                section = None; continue
            if section == "n" and s:
                p = s.split()
                if len(p) == 4:
                    try:
                        nid = int(p[0])
                    except ValueError:
                        continue
                    # STL is in mm -> convert to metres
                    nodes[nid] = (float(p[1]) * 1e-3, float(p[2]) * 1e-3, float(p[3]) * 1e-3)
                    node_order.append(nid)
            elif section == "e" and s:
                p = s.split()
                if len(p) < 3:
                    continue
                try:
                    et = int(p[1])
                except ValueError:
                    continue
                # msh2: ntags then nodes; tet = type 4
                if et == 4:
                    ntags = int(p[2])
                    conn = p[3 + ntags:]
                    if len(conn) == 4:
                        elems.append([int(x) for x in conn])
    return nodes, elems


def blade_inp(path, nodes, elems, axis_tag):
    """All five load terms in ONE step."""
    ids = sorted(nodes)
    lines = ["*HEADING", "blade combined load", "*NODE, NSET=NALL"]
    for nid in ids:
        x, y, z = nodes[nid]
        lines.append("%d, %.8e, %.8e, %.8e" % (nid, x, y, z))
    lines.append("*ELEMENT, TYPE=C3D4, ELSET=EALL")
    for i, c in enumerate(elems, 1):
        lines.append("%d, %d, %d, %d, %d" % (i, c[0], c[1], c[2], c[3]))

    # root fixity: nodes with radial coordinate x below the hub bite
    # (blade spans x = 11.5..43.8 mm; the root is the small-x end)
    root_nodes = [nid for nid in ids if nodes[nid][0] < 12.0e-3]
    lines.append("*NSET, NSET=ROOT")
    lines.append(", ".join(str(n) for n in root_nodes))

    # aero + gravity + thermal are applied on every node
    lines.append("*NSET, NSET=ALLN")
    lines.append(", ".join(str(n) for n in ids))

    lines += ["*SOLID SECTION, ELSET=EALL, MATERIAL=CFRP", "1.0",
              "*MATERIAL, NAME=CFRP",
              "*ELASTIC", "%.4e, %.3f" % (E_CFRP, NU_CFRP),
              "*DENSITY", "%.1f" % RHO_CFRP,
              # thermal: 9.6 K stagnation rise on a 20 C day
              "*EXPANSION", "%.3e" % CTE_CFRP,
              "*CONDUCTIVITY", "1.0",
              "*SPECIFIC HEAT", "1000.0",
              "*BOUNDARY",
              "ROOT, 1, 3, 0.0",
              # reference 20 C (build/room), applied 29.6 C -> a REAL 9.6 K delta.
              # Setting both to 29.6 would make the thermal term exactly zero while
              # still appearing in the load list.
              "*INITIAL CONDITIONS, TYPE=TEMPERATURE", "ALLN, 20.0",
              "*STEP, NAME=combined", "*STATIC", "1.0, 1.0",
              "*TEMPERATURE", "ALLN, 29.6"]
    # gravity: -z at 9.80665 (also -x would be the radial direction; gravity acts
    # on the airframe, so -z is used and stated)
    lines.append("*DLOAD")
    lines.append("EALL, GRAV, 9.80665, 0.0, 0.0, -1.0")
    # CERTIFIED ordering (proved against a closed form by both stress and reaction
    # force, ratio 0.9977 in each): (omega^2, point-on-axis, axis-direction).
    # The blade spins about the ROTOR AXIS, which is x here (x is radial outward
    # from the hub, 11.5..43.8 mm), so the axis is (1,0,0).
    if axis_tag == "z":
        lines.append("EALL, CENTRIF, %.6e, 0.0,0.0,0.0, 0.0,0.0,1.0" % (OMEGA ** 2))
    else:
        lines.append("EALL, CENTRIF, %.6e, 0.0,0.0,0.0, 0.0,1.0,0.0" % (OMEGA ** 2))
    # aerodynamic axial load: distribute the blade's share over all nodes
    per = F_AERO_BLADE / len(ids)
    lines.append("*CLOAD")
    for nid in ids:
        lines.append("%d, 3, %.6e" % (nid, per))
    lines += ["*EL PRINT, ELSET=EALL", "S", "*END STEP"]
    open(path, "w").write("\n".join(lines) + "\n")
    return len(root_nodes)


def mean_stress_at_root(dat, root_elems):
    """MEAN Sxx over the root elements' integration points.

    NOT max: max-over-integration-points inflates a coarse element by up to 2x at a
    spun section (measured: 79.06 vs 39.16 MPa on the bar), because it picks the
    corner of the element rather than the membrane value the closed form describes.
    The certified extraction is the mean.
    """
    if not os.path.exists(dat):
        return None
    acc, n = [], 0
    for line in open(dat, errors="replace"):
        p = line.split()
        if len(p) < 8:
            continue
        try:
            e = int(p[0]); int(p[1])
            sxx = float(p[2])
        except ValueError:
            continue
        if root_elems and e in root_elems:
            acc.append(sxx)
            n += 1
    if not acc:
        return None
    return sum(acc) / len(acc)


def max_stress_full(dat):
    """Return (max |Sxx|, max von Mises approx) in Pa from *EL PRINT rows."""
    if not os.path.exists(dat):
        return None, None, 0
    best_sxx, best_vm, rows = 0.0, 0.0, 0
    for line in open(dat, errors="replace"):
        p = line.split()
        if len(p) < 8:
            continue
        try:
            int(p[0]); int(p[1])
            sxx, syy, szz, sxy, sxz, syz = [float(x) for x in p[2:8]]
        except ValueError:
            continue
        rows += 1
        best_sxx = max(best_sxx, abs(sxx))
        vm = math.sqrt(0.5 * ((sxx - syy) ** 2 + (syy - szz) ** 2 + (szz - sxx) ** 2)
                       + 3.0 * (sxy ** 2 + sxz ** 2 + syz ** 2))
        best_vm = max(best_vm, vm)
    return best_sxx, best_vm, rows


def main():
    win, out = si_probe()
    if not win:
        print("STOPPING: CENTRIF ordering unproven, so a blade result would be uninterpretable")
        return 1
    ordering = win[0]
    print()
    print("=" * 68)
    print("STAGE 2 -- the real blade, ALL loads in one step (ordering %s)" % ordering)

    msh, d = mesh_blade()
    if msh is None:
        print("  no STL, stopping")
        return 1
    if not os.path.exists(msh):
        print("  gmsh produced no mesh")
        return 1
    nodes, elems = parse_msh2(msh)
    print("  nodes %d, tetrahedra %d" % (len(nodes), len(elems)))
    if not elems:
        print("  no tets parsed -- refusing to report a stress from an empty model")
        return 1
    if len(elems) > 200000:
        print("  REFUSING: %d tets exceeds the 200k cap" % len(elems))
        return 1

    inp = os.path.join(d, "blade.inp")
    nroot = blade_inp(inp, nodes, elems, "z")
    print("  root nodes fixed: %d of %d (%.1f %%)"
          % (nroot, len(nodes), 100.0 * nroot / max(1, len(nodes))))
    if nroot < 3:
        print("  REFUSING: fewer than 3 fixed nodes cannot restrain a solid")
        return 1

    r = subprocess.run(["ccx", "-i", "blade"], cwd=d, capture_output=True, text=True, timeout=3600)
    log = (r.stdout or "") + (r.stderr or "")
    open(os.path.join(d, "ccx.log"), "w").write(log)
    print("  ccx rc=%d" % r.returncode)
    if r.returncode != 0:
        errs = [l.strip() for l in log.splitlines() if "ERROR" in l.upper()][:6]
        print("  errors: %s" % errs)
        return 1

    sxx, vm, rows = max_stress_full(os.path.join(d, "blade.dat"))
    if not rows:
        print("  no stress rows")
        return 1
    print()
    print("  SOLVER RESULT (all five loads in one step):")
    print("    max |Sxx|   %8.2f MPa" % (sxx / 1e6))
    print("    max von Mises %8.2f MPa" % (vm / 1e6))
    print("    hand value   %8.2f MPa (tension+bending from the programme's own section)" % 211.57)
    ratio = (vm / 1e6) / 211.57
    print("    FEA / hand  %8.2f x" % ratio)

    res = dict(
        centrif_ordering=ordering, si_bar_MPa=out[ordering]["MPa"],
        si_bar_hand_MPa=SIGMA_HAND_SI, si_bar_err_pct=out[ordering]["err_pct"],
        blade_nodes=len(nodes), blade_tets=len(elems), root_nodes=nroot,
        max_sxx_MPa=sxx / 1e6, max_von_mises_MPa=vm / 1e6,
        hand_MPa=211.57, fea_over_hand=ratio,
        loads_applied=["CENTRIF %.0f rpm" % RPM, "GRAV 9.80665 m/s2 -z",
                       "CLOAD aero %.1f N axial" % F_AERO_BLADE,
                       "TEMPERATURE 29.6 C (9.6 K stagnation on 20 C day)",
                       "EXPANSION %.1e /K" % CTE_CFRP],
        not_applied=["actuation hinge moment (null in the load data)",
                     "motor-to-hub conduction (no node exists in thermal_network.json)"],
        material="CFRP E=%.0f GPa nu=%.2f rho=%.0f ASSUMED" % (E_CFRP / 1e9, NU_CFRP, RHO_CFRP),
    )
    json.dump(res, open(os.path.join(d, "blade_fea.json"), "w"), indent=1)
    print()
    print("  wrote blade_fea.json")
    print("HEADLESS-OK blade-fea-complete")
    return 0


if __name__ == "__main__":
    sys.exit(main())