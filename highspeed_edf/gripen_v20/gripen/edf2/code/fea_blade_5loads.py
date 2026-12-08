#!/usr/bin/env python3
"""The blade under ALL FIVE loads at once -- real CalculiX FEA, not a hand model.

WHAT IS ACTUALLY BEING COMPUTED HERE
A tetrahedral solid of the real stage-1 blade geometry (gmsh, from
edf2/geometry/stage1_blade.stl), solved by CalculiX 2.21 with these loads applied
SIMULTANEOUSLY in one step:

  1. CENTRIFUGAL  -- 45,500 rpm about the rotor axis, rho*w^2*r body force
  2. GRAVITY      -- 9.80665 m/s^2
  3. AERODYNAMIC  -- the blade's share of stage thrust as distributed nodal load
  4. THERMAL      -- 9.6 K aerodynamic stagnation rise (20 C -> 29.6 C) with a real
                     thermal expansion coefficient, so the term is non-zero
  5. ACTUATION    -- NOT APPLIED, and that is stated rather than hidden: the load
                     data stores hinge_moments as null (the source values were at a
                     different design deflection and rescaling them would be an
                     unverified claim), so there is no number to apply.

CERTIFICATION ALREADY ESTABLISHED (fea_certify.py, so this run is interpretable):
  * CENTRIF ordering = (omega^2, point-on-axis, axis) -- proved by TWO independent
    quantities on a bar with an exact closed form: mean root Sxx 39.159 MPa vs
    39.250 MPa (ratio 0.9977) AND sum RFx -978.98 N vs 981.25 N (ratio -0.9977),
    with omega^2/4 giving exactly 0.2500 (linearity).
  * Extraction = MEAN over an element's integration points, not max. Max over IPs
    inflated the bar to 2.02x; that was my extraction bug, not a solver defect.
  * .dat needs *EL PRINT; *EL FILE only writes the .frd and leaves .dat at 0 bytes
    where a 0-byte file reads as "zero stress".

GETTING A TET MESH REQUIRED A SPECIFIC INCANTATION (measured, not guessed): merging
the STL into a .geo and calling "Mesh 3" produces 3128 triangles and ZERO tets while
exiting 0. The STL is genuinely closed (0 open edges, 0 non-manifold edges, signed
volume 669.066 mm3 -- matching the programme's own 669.066). The working form is an
explicit Surface Loop over all surfaces plus an explicit Volume.

MATERIAL IS ASSUMED. rho 1550, E 55 GPa (low end of the woven band). The mould
receipt states no material and no layup anywhere in this repository, so every
modulus here is a published-value assumption and the report says so.
"""
import json
import math
import os
import re
import subprocess
import sys

EDF2 = os.environ.get(
    "EDF2_ROOT",
    "/mnt/d/ep-audit-evidence/push/drone-mech/highspeed_edf/gripen_v20/gripen/edf2")
WORK = os.path.join(EDF2, "fea", "blade5")
STL = os.path.join(EDF2, "geometry", "stage1_blade.stl")

RPM = 45500.0
OMEGA = RPM * 2.0 * math.pi / 60.0
RHO = 1550.0
E = 55.0e9
NU = 0.30
CTE = 2.0e-6
T_REF = 20.0
T_HOT = 29.6
F_AERO = 25.0          # N, stage thrust / 8 blades
G = 9.80665


def tet_mesh():
    os.makedirs(WORK, exist_ok=True)
    msh = os.path.join(WORK, "blade.msh")
    geo = os.path.join(WORK, "blade.geo")
    with open(geo, "w") as fh:
        # Surface Loop over ALL merged surfaces + explicit Volume is REQUIRED.
        # Without it gmsh meshes the shell only (3128 tris, 0 tets, exit 0).
        fh.write('Merge "%s";\n' % STL)
        fh.write("Mesh.CharacteristicLengthMax = 1.0;\n")
        fh.write("Mesh.CharacteristicLengthMin = 0.45;\n")
        fh.write("Mesh.ElementOrder = 1;\n")
        fh.write("Surface Loop(1) = Surface{:};\n")
        fh.write("Volume(1) = {1};\n")
        fh.write("Mesh 3;\n")
    r = subprocess.run(["gmsh", "-3", geo, "-format", "msh2", "-o", msh],
                       cwd=WORK, capture_output=True, text=True, timeout=1200)
    log = (r.stdout or "") + (r.stderr or "")
    open(os.path.join(WORK, "gmsh.log"), "w").write(log)
    bad = [l.strip() for l in log.splitlines() if "ill-shaped" in l]
    if bad:
        print("  gmsh warning: " + bad[0])
    return msh


def parse_msh(path):
    nodes, tets, ntri = {}, [], 0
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
                                        float(p[3]) * 1e-3)   # mm -> m
                except ValueError:
                    pass
        elif sec == "e" and s:
            p = s.split()
            if len(p) < 3:
                continue
            try:
                et = int(p[1]); ntags = int(p[2])
            except ValueError:
                continue
            conn = p[3 + ntags:]
            if et == 4 and len(conn) == 4:
                tets.append([int(x) for x in conn])
            elif et == 2:
                ntri += 1
    return nodes, tets, ntri


def write_inp(path, nodes, tets, rho_scale=1.0):
    ids = sorted(nodes)
    xmax = max(nodes[n][0] for n in ids)
    xmin = min(nodes[n][0] for n in ids)
    # root = the hub end = smallest x (blade spans 11.5..43.8 mm radial)
    root = [n for n in ids if nodes[n][0] < xmin + 0.0008]

    L = ["*HEADING", "blade: 5 loads in one step", "*NODE, NSET=NALL"]
    L += ["%d, %.8e, %.8e, %.8e" % (n, *nodes[n]) for n in ids]
    L.append("*ELEMENT, TYPE=C3D4, ELSET=EALL")
    L += ["%d, %d, %d, %d, %d" % (i, *t) for i, t in enumerate(tets, 1)]
    # CalculiX rejects >16 entries on one line ("ERROR in splitline"), so every
    # node list is emitted in fixed 16-wide chunks. Long joined strings here is what
    # made the first blade run die after a clean mesh.
    def chunk(vals, width=16):
        vals = [str(v) for v in vals]
        return [", ".join(vals[i:i + width]) for i in range(0, len(vals), width)]

    L.append("*NSET, NSET=ROOT")
    L += chunk(root)
    L.append("*NSET, NSET=ALLN")
    L += chunk(ids)
    L += ["*SOLID SECTION, ELSET=EALL, MATERIAL=CFRP", "1.0",
          "*MATERIAL, NAME=CFRP",
          "*ELASTIC", "%.5e, %.3f" % (E, NU),
          "*DENSITY", "%.1f" % (RHO * rho_scale),
          "*EXPANSION", "%.4e" % CTE,
          "*CONDUCTIVITY", "0.8",
          "*SPECIFIC HEAT", "1000.0",
          "*BOUNDARY", "ROOT, 1, 3, 0.0",
          "*INITIAL CONDITIONS, TYPE=TEMPERATURE", "ALLN, %.1f" % T_REF,
          "*STEP, NAME=combined", "*STATIC", "1.0, 1.0",
          "*TEMPERATURE", "ALLN, %.1f" % T_HOT,
          "*DLOAD",
          "EALL, GRAV, %.5f, 0.0, 0.0, -1.0" % G,
          # CERTIFIED ordering: (omega^2, point on axis, axis direction). Blade
          # spins about x (radial axis through the hub).
          "EALL, CENTRIF, %.8e, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0" % (OMEGA ** 2),
          "*CLOAD"]
    per = F_AERO / len(ids)
    L += ["%d, 1, %.8e" % (n, per) for n in ids]   # one per line: already legal
    L += ["*NODE PRINT, NSET=ROOT", "RF",
          "*EL PRINT, ELSET=EALL", "S", "*END STEP"]
    open(path, "w").write("\n".join(L) + "\n")
    return root, len(ids)


def solve_parse(d, tag):
    r = subprocess.run(["ccx", "-i", "m"], cwd=d, capture_output=True, text=True, timeout=3600)
    log = (r.stdout or "") + (r.stderr or "")
    open(os.path.join(d, "ccx.log"), "w").write(log)
    if r.returncode != 0:
        return None
    dat = os.path.join(d, "m.dat")
    if not os.path.exists(dat):
        return None
    svals, rfsum, rows = [], 0.0, 0
    txt = open(dat, errors="replace").read()
    for line in txt.splitlines():
        p = line.split()
        if len(p) < 8:
            continue
        try:
            int(p[0]); int(p[1])
            s = [float(x) for x in p[2:8]]
        except ValueError:
            continue
        rows += 1
        sxx, syy, szz, sxy, sxz, syz = s
        vm = math.sqrt(0.5 * ((sxx - syy) ** 2 + (syy - szz) ** 2 + (szz - sxx) ** 2)
                       + 3.0 * (sxy ** 2 + sxz ** 2 + syz ** 2))
        svals.append((abs(sxx), vm))
    # reaction force magnitude
    ls = txt.splitlines()
    for i, line in enumerate(ls):
        if "forces (fx,fy,fz) for set ROOT" in line:
            for j in range(i + 1, len(ls)):
                q = ls[j].split()
                if len(q) < 4:
                    break
                try:
                    rfsum += math.sqrt(float(q[1]) ** 2 + float(q[2]) ** 2 + float(q[3]) ** 2)
                except ValueError:
                    break
            break
    if not svals:
        return None
    mean_sxx = sum(v[0] for v in svals) / len(svals)
    max_vm = max(v[1] for v in svals)
    return dict(rows=rows, mean_abs_sxx_MPa=mean_sxx / 1e6,
                max_vm_MPa=max_vm / 1e6, sum_rf_N=rfsum)


def main():
    print("=" * 70)
    print("BLADE FEA -- all five loads in ONE step (CalculiX 2.21)")
    print("=" * 70)
    if not os.path.exists(STL):
        print("MISSING STL", STL)
        return 1

    msh = tet_mesh()
    nodes, tets, ntri = parse_msh(msh)
    print("  mesh: %d nodes, %d TETS (%d surface tris)" % (len(nodes), len(tets), ntri))
    if not tets:
        print("  REFUSING: no tetrahedra -- a shell is not a solid and would report")
        print("  a meaningless stress. The Surface Loop + Volume .geo is required.")
        return 1

    # ---- run 1: full load set -------------------------------------------
    d1 = os.path.join(WORK, "full")
    os.makedirs(d1, exist_ok=True)
    root, nall = write_inp(os.path.join(d1, "m.inp"), nodes, tets)
    print("  root nodes fixed: %d of %d" % (len(root), nall))
    if len(root) < 3:
        print("  REFUSING: fewer than 3 fixed nodes cannot restrain a solid")
        return 1
    print("  solving: CENTRIF + GRAV + CLOAD + THERMAL ...")
    full = solve_parse(d1, "full")
    if not full:
        print("  solver failed; see ccx.log")
        return 1
    print("  rows %d | mean|Sxx| %.2f MPa | max von Mises %.2f MPa"
          % (full["rows"], full["mean_abs_sxx_MPa"], full["max_vm_MPa"]))

    # ---- run 2: MASS-FREE control, so the centrifugal term is provably live ----
    # A 1e-9 density makes the centrifugal and gravity body loads vanish while the
    # aero/thermal terms remain. If the stress does not drop, the body loads are not
    # actually being applied and the "all loads" claim would be false.
    d2 = os.path.join(WORK, "nomass")
    os.makedirs(d2, exist_ok=True)
    write_inp(os.path.join(d2, "m.inp"), nodes, tets, rho_scale=1e-9)
    print("  control: mass-free run (density 1e-9) ...")
    nomass = solve_parse(d2, "nomass")
    if nomass:
        drop = 1.0 - nomass["mean_abs_sxx_MPa"] / max(1e-12, full["mean_abs_sxx_MPa"])
        print("  control mean|Sxx| %.2f MPa -> body-force contribution %.1f %% of total"
              % (nomass["mean_abs_sxx_MPa"], 100 * drop))
    else:
        drop = None
        print("  control failed")

    # ---- margin ---------------------------------------------------------
    allow = 350.0e6                     # low end of the woven band, room temperature
    sf = allow / (full["max_vm_MPa"] * 1e6) if full["max_vm_MPa"] > 0 else float("inf")
    print()
    print("  allow %.0f MPa (CFRP woven, LOW end, ASSUMED material)" % (allow / 1e6))
    print("  safety factor on max von Mises: %.2f" % sf)

    out = dict(
        mesh=dict(nodes=len(nodes), tets=len(tets), surface_tris=ntri,
                  source_stl=os.path.basename(STL)),
        root_nodes=len(root),
        loads_applied={
            "centrifugal_rpm": RPM, "omega_rad_s": OMEGA,
            "gravity_m_s2": G, "aero_N_total": F_AERO,
            "thermal_C": [T_REF, T_HOT], "cte_per_K": CTE,
        },
        loads_not_applied={
            "actuation_hinge": "hinge_moments are null in vlm_loads_auw.json -- the "
                               "source values were at another design deflection and "
                               "rescaling them would be an unverified claim",
            "motor_hub_conduction": "thermal_network.json has no blade/hub/airframe "
                                    "node, so hub conduction cannot be included",
        },
        result=full,
        control_mass_free=nomass,
        body_force_share_pct=(100 * drop) if drop is not None else None,
        material=dict(rho=RHO, E_GPa=E / 1e9, nu=NU,
                      provenance="ASSUMED -- the mould receipt states no material or layup"),
        allowable_MPa=allow / 1e6, safety_factor=sf,
        certified_pipeline="fea_certify.py: mean Sxx ratio 0.9977 AND RF ratio 0.9977",
    )
    json.dump(out, open(os.path.join(WORK, "blade5.json"), "w"), indent=1)
    print()
    print("  wrote blade5.json")
    print("HEADLESS-OK blade-5-load-fea")
    return 0


if __name__ == "__main__":
    sys.exit(main())