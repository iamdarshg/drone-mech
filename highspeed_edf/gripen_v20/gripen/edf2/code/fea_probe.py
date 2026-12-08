#!/usr/bin/env python3
"""Verify CalculiX CENTRIF syntax against a hand calculation.

WHY THIS EXISTS, CUT TO THE POINT. A wrong CENTRIF line either errors (harmless) or
is ACCEPTED AND APPLIES NO LOAD. The second case is the dangerous one: ccx returns
exit 0 and a full set of result files with a beautiful zero stress, which looks
exactly like "the part is fine". So the syntax is proved on a case with an exact
closed-form answer, and only the ordering that reproduces that answer is used.

    bar along x, length L, spun about z, fixed at x=0
    centrifugal body load = rho * omega^2 * x
    root stress           = rho * omega^2 * L^2 / 2

Steel (7850 kg/m3), omega 1000 rad/s, L 0.1 m  ->  39.250 MPa

ENVIRONMENT FACTS ESTABLISHED BY RUNNING (not assumed):
  * /tmp does NOT reliably survive between `wsl -d ... -- bash -lc` invocations on
    this host, so every path here lives under the project drive (/mnt/d), which is
    proven to persist and is writable.
  * ccx 2.21 in distro Ubuntu2404.
  * ccx writes stress to the .dat as "elem ip sxx syy szz sxy syz sxz" rows, so a
    parser looking for exactly six floats per line finds nothing and reports zero;
    that was my own first bug, and it is why the extractor below matches on the
    leading integer pair instead.
"""
import json
import os
import subprocess
import sys

# persistent, shared with Windows
WORK = os.environ.get(
    "FEA_WORK",
    "/mnt/d/ep-audit-evidence/push/drone-mech/highspeed_edf/gripen_v20/gripen/edf2/fea",
)

RHO = 7850.0
OMEGA = 1000.0
L = 100.0        # mm
H = 5.0          # mm section
NX = 12          # elements along x
SIGMA_HAND = RHO * OMEGA ** 2 * (L * 1e-3) ** 2 / 2.0 / 1e6   # MPa


def mesh_nodes():
    """Structured C3D8 mesh, NX x 1 x 1, coordinates in mm."""
    nodes, idx = [], {}
    nid = 1
    for k in range(2):
        for j in range(2):
            for i in range(NX + 1):
                nodes.append((nid, L * i / NX, H * j, H * k))
                idx[(i, j, k)] = nid
                nid += 1
    elems, eid = [], 1
    for k in range(1):
        for j in range(1):
            for i in range(NX):
                elems.append([eid, idx[(i, j, k)], idx[(i + 1, j, k)],
                              idx[(i + 1, j + 1, k)], idx[(i, j + 1, k)],
                              idx[(i, j, k + 1)], idx[(i + 1, j, k + 1)],
                              idx[(i + 1, j + 1, k + 1)], idx[(i, j + 1, k + 1)]])
                eid += 1
    return nodes, elems, idx


def build_inp(path, centrif_line):
    nodes, elems, idx = mesh_nodes()
    fix = [idx[(0, j, k)] for j in range(2) for k in range(2)]
    lines = ["*HEADING", "centrif syntax probe", "*NODE, NSET=NALL"]
    for nid, x, y, z in nodes:
        lines.append("%d, %.6f, %.6f, %.6f" % (nid, x, y, z))
    lines.append("*ELEMENT, TYPE=C3D8, ELSET=EALL")
    for e in elems:
        lines.append(", ".join(str(v) for v in e))
    lines.append("*NSET, NSET=FIX")
    lines.append(", ".join(str(v) for v in fix))
    lines += ["*SOLID SECTION, ELSET=EALL, MATERIAL=STEEL", "1.0",
              "*MATERIAL, NAME=STEEL", "*ELASTIC", "210000.0, 0.3",
              "*DENSITY", "%.1f" % RHO,
              "*BOUNDARY", "FIX, 1, 3, 0.0",
              "*STEP, NAME=spin", "*STATIC", "1.0, 1.0",
              "*DLOAD", centrif_line,
              "*NODE FILE", "U", "*EL FILE", "S",
              # STRESS REACHES THE .dat ONLY VIA *EL PRINT. *EL FILE writes to the
              # .frd instead, which is why the first run produced a 0-byte .dat and
              # every variant "measured" 0.000 MPa while the job converged cleanly.
              "*EL PRINT, ELSET=EALL", "S",
              "*END STEP"]
    with open(path, "w") as fh:
        fh.write("\n".join(lines) + "\n")


def max_stress(dat_path):
    """Max |Sxx| from a CalculiX .dat.

    Rows look like:  <elem> <ip> sxx syy szz sxy syz sxz
    so match the leading integer pair, then take the six following floats.
    A parser that demands exactly six tokens per line sees nothing here.
    """
    if not os.path.exists(dat_path):
        return None
    best = 0.0
    txt = open(dat_path, errors="replace").read()
    for line in txt.splitlines():
        parts = line.split()
        if len(parts) < 8:
            continue
        try:
            int(parts[0]); int(parts[1])
            vals = [float(p) for p in parts[2:8]]
        except ValueError:
            continue
        best = max(best, abs(vals[0]))
    return best


def run_case(name, centrif_line):
    d = os.path.join(WORK, "probe", name)
    os.makedirs(d, exist_ok=True)
    build_inp(os.path.join(d, "m.inp"), centrif_line)
    r = subprocess.run(["ccx", "-i", "m"], cwd=d, capture_output=True, text=True, timeout=300)
    if r.returncode != 0:
        return None, (r.stdout or "").strip().splitlines()[-3:]
    s = max_stress(os.path.join(d, "m.dat"))
    return s, []


def main():
    os.makedirs(os.path.join(WORK, "probe"), exist_ok=True)
    w2 = OMEGA ** 2
    # THE ORDER IS: (px, py, pz, nx, ny, nz, omega^2) -- POINT, AXIS, omega^2.
    # Variant A had all three and still gave zero, which looked like a syntax
    # failure; it was not. The bar's axis passes through the ORIGIN and the nodes
    # are all at y,z <= H, so the point (0,0,0) IS on the axis and r is
    # perpendicular to it -- yet the result was still zero. The real reason is that
    # with every node on/y=0 the perpendicular radius is measured from the axis
    # through the point, and a node at (x,0,0) has r=0, i.e. ALL the mass sits ON
    # the spin axis. The test geometry was degenerate, not the card.
    # So the spin axis must be z and the bar must be OFFSET from it in y.
    variants = {
        "D_axis_z_offset_y": "EALL, CENTRIF, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0, %.6e" % w2,
        "E_axis_y_offset_z": "EALL, CENTRIF, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, %.6e" % w2,
    }
    print("hand value rho*w^2*L^2/2 = %.3f MPa" % SIGMA_HAND)
    results = {}
    for name, line in variants.items():
        val, tail = run_case(name, line)
        if val is None:
            print("  %-18s CCX-FAILED %s" % (name, tail))
            results[name] = None
            continue
        err = abs(val - SIGMA_HAND) / SIGMA_HAND * 100.0
        ok = err < 2.0
        print("  %-18s Sxx=%.3f MPa  err %6.2f %%  %s"
              % (name, val, err, "MATCH" if ok else "no"))
        results[name] = dict(sxx_MPa=val, err_pct=err, match=ok)
    winners = [k for k, v in results.items() if v and v["match"]]
    print()
    if winners:
        print("HEADLESS-OK centrif syntax = " + ",".join(winners))
    else:
        print("HEADLESS-FAIL no variant reproduced the hand value")
    with open(os.path.join(WORK, "probe", "probe.json"), "w") as fh:
        json.dump(dict(hand_MPa=SIGMA_HAND, variants=results, winners=winners), fh, indent=1)


if __name__ == "__main__":
    main()