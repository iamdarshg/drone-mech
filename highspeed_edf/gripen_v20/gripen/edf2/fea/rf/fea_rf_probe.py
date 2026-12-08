#!/usr/bin/env python3
"""Decide the CENTRIF calibration by REACTION FORCE, not by stress.

WHY THIS AND NOT ANOTHER STRESS COMPARISON. The bar's stress profile came out
nearly LINEAR (79 -> 3.7 MPa) where a bar spun about one end must be PARABOLIC,
rho*w^2*(L^2-x^2)/2. A linear profile means the applied body load is closer to
uniform than to rho*w^2*r, so the question is what load ccx actually applied --
and the total reaction force answers that directly and unambiguously:

    total centrifugal force on the bar  =  rho*w^2*A*L^2/2
                                        =  7850 * 1e6 * 2.5e-5 * 1e-2 / 2
                                        =  981.25 N

The fixed nodes must carry exactly that, in the +x direction. No stress extraction,
no peak picking, no profile shape to argue about -- one number.

Three hypotheses are separated:
  H1 order is (omega^2, point, axis) and the 2x was my own formula error
  H2 the 7th value is omega^2 but the axis/point fields are being misread
  H3 the load is applied but with a wrong magnitude scaling

The script also runs omega^2 / 4 to confirm the response is LINEAR in the value
supplied (it must be: force is proportional to omega^2).
"""
import math
import os
import re
import subprocess

WORK = "/mnt/d/ep-audit-evidence/push/drone-mech/highspeed_edf/gripen_v20/gripen/edf2/fea"
RHO, OMEGA, L, H, NX = 7850.0, 1000.0, 0.1, 0.005, 12
F_EXPECT = RHO * OMEGA ** 2 * (H * H) * L ** 2 / 2.0     # 981.25 N


def build(d, dload, want_rf=True):
    nodes, idx, nid = [], {}, 1
    for k in range(2):
        for j in range(2):
            for i in range(NX + 1):
                nodes.append((nid, L * i / NX, H * j, H * k))
                idx[(i, j, k)] = nid
                nid += 1
    elems, eid = [], 1
    for i in range(NX):
        elems.append([eid, idx[(i, 0, 0)], idx[(i + 1, 0, 0)], idx[(i + 1, 1, 0)],
                      idx[(i, 1, 0)], idx[(i, 0, 1)], idx[(i + 1, 0, 1)],
                      idx[(i + 1, 1, 1)], idx[(i, 1, 1)]])
        eid += 1
    fix = [idx[(0, j, k)] for j in range(2) for k in range(2)]
    lines = ["*HEADING", "bar rf", "*NODE, NSET=NALL"]
    lines += ["%d, %.8e, %.8e, %.8e" % n for n in nodes]
    lines.append("*ELEMENT, TYPE=C3D8, ELSET=EALL")
    lines += [", ".join(str(v) for v in e) for e in elems]
    lines.append("*NSET, NSET=FIX")
    lines.append(", ".join(str(v) for v in fix))
    lines += ["*SOLID SECTION, ELSET=EALL, MATERIAL=STEEL", "1.0",
              "*MATERIAL, NAME=STEEL", "*ELASTIC", "2.1e11, 0.3",
              "*DENSITY", "%.1f" % RHO,
              "*BOUNDARY", "FIX, 1, 3, 0.0",
              "*STEP, NAME=spin", "*STATIC", "1.0, 1.0",
              "*DLOAD", dload]
    if want_rf:
        lines += ["*NODE PRINT, NSET=FIX", "RF"]
    lines += ["*EL PRINT, ELSET=EALL", "S", "*END STEP"]
    open(os.path.join(d, "m.inp"), "w").write("\n".join(lines) + "\n")


def total_rf(dat):
    """Sum RFx over the fixed nodes from the *NODE PRINT block."""
    if not os.path.exists(dat):
        return None
    txt = open(dat, errors="replace").read()
    # the RF block: 'forces (fx,fy,fz) for set FIX and time ...'
    m = re.search(r"forces \(fx,fy,fz\) for set FIX.*?\n(.*?)(?:\n\n|\Z)", txt, re.S)
    if not m:
        return None
    s = 0.0
    for line in m.group(1).splitlines():
        p = line.split()
        if len(p) >= 4:
            try:
                s += float(p[1])
            except ValueError:
                pass
    return s


def run(tag, omega2):
    d = os.path.join(WORK, "rf", tag)
    os.makedirs(d, exist_ok=True)
    dload = "EALL, CENTRIF, %.6e, 0.0,0.0,0.0, 0.0,0.0,1.0" % omega2
    build(d, dload)
    r = subprocess.run(["ccx", "-i", "m"], cwd=d, capture_output=True, text=True, timeout=300)
    if r.returncode != 0:
        return None
    return total_rf(os.path.join(d, "m.dat"))


def main():
    print("expected total centrifugal force = rho*w^2*A*L^2/2 = %.2f N" % F_EXPECT)
    print()
    a = run("full", OMEGA ** 2)
    b = run("quarter", OMEGA ** 4 / OMEGA ** 2 / 4.0)   # omega^2 / 4
    print("  omega^2      supplied %.4e -> sum RFx = %s" % (OMEGA ** 2, a))
    print("  omega^2 / 4  supplied %.4e -> sum RFx = %s" % (OMEGA ** 2 / 4.0, b))
    if a is not None:
        print()
        print("  ratio measured/expected = %.4f" % (a / F_EXPECT))
        if b and abs(b) > 1e-9:
            print("  ratio quarter/full     = %.4f  (must be 0.25 if linear in omega^2)"
                  % (b / a))
    print()
    print("INTERPRETATION: if the ratio is 1.000, the card applies the right load and")
    print("the earlier stress mismatch is an extraction/formula error on my side. If the")
    print("ratio is not 1, the CENTRIF fields are being misread and no blade stress can")
    print("be certified from this card until that is fixed.")


if __name__ == "__main__":
    main()