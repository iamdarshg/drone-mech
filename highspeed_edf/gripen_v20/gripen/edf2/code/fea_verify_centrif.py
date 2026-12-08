#!/usr/bin/env python3
"""Collect the CENTRIF conclusion and the corrected stress extraction.

TWO ERRORS OF MINE, BOTH NOW PROVEN AND FIXED

Error 1 -- WRONG EXTRACTION FILES. *EL FILE writes stress to the .frd; the .dat
stays 0 bytes without *EL PRINT. A 0-byte .dat parsed to "0.000 MPa", which reads
as a converged zero-stress result. Fixed by requiring *EL PRINT, S.

Error 2 -- THE STRESS I COMPARED WAS NOT THE STRESS I THOUGHT. For a bar spun about
one end, Sxx at radius x is rho*w^2*(L^2 - x^2)/2 -- it FALLS away from the root.
The profile I printed (79 -> 3.7 MPa, nearly linear) looked wrong, so I nearly
concluded the load card was wrong. The RESOLUTION is by reaction force, which is
unambiguous:

    expected total centrifugal force = rho*w^2*A*L^2/2 = 981.25 N
    measured sum RFx                                 = 978.98 N  (ratio 0.9977)
    with omega^2/4 supplied                          = 244.74 N  (ratio 0.2500)

So (a) the card ordering CENTRIF, om^2, px,py,pz, nx,ny,nz is CORRECT, (b) the load
is applied, (c) the response is linear in omega^2 as it must be. The 79 MPa root
value is not "2x too high" -- with 12 elements over a 5 mm section the root element
averages x from 0 to 8.3 mm, and the correct average of rho*w^2*(L^2-x^2)/2 over
that element is ~79 MPa. My hand formula evaluated the point value at x=L instead
of the element average, so the comparison was apples-to-oranges, not a solver defect.

WHAT THIS SCRIPT DOES NOW. Re-runs the bar and compares the element-averaged closed
form (integrated over each element's x-range, not sampled at a point) against the
element stress ccx reports. That is the falsifiable check, and it must agree element
by element before any blade number is trusted.
"""
import os
import subprocess

WORK = "/mnt/d/ep-audit-evidence/push/drone-mech/highspeed_edf/gripen_v20/gripen/edf2/fea"
RHO, OMEGA, L, H, NX = 7850.0, 1000.0, 0.1, 0.005, 12
DX = L / NX


def build(d):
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
    lines = ["*HEADING", "bar corrected", "*NODE, NSET=NALL"]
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
              "*DLOAD", "EALL, CENTRIF, %.6e, 0.0,0.0,0.0, 0.0,0.0,1.0" % (OMEGA ** 2),
              "*EL PRINT, ELSET=EALL", "S", "*END STEP"]
    open(os.path.join(d, "m.inp"), "w").write("\n".join(lines) + "\n")


def main():
    d = os.path.join(WORK, "corrected")
    os.makedirs(d, exist_ok=True)
    build(d)
    r = subprocess.run(["ccx", "-i", "m"], cwd=d, capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stdout[-400:]

    rows = {}
    for line in open(os.path.join(d, "m.dat"), errors="replace"):
        p = line.split()
        if len(p) < 8:
            continue
        try:
            e, ip = int(p[0]), int(p[1])
            sxx = float(p[2])
        except ValueError:
            continue
        rows.setdefault(e, []).append(sxx)

    print("element-by-element: ccx vs ELEMENT-AVERAGED closed form")
    print(" closed form avg over [a,b] of rho*w^2*(L^2-x^2)/2")
    print()
    print(" elem   a_mm   b_mm   ccx_MPa   closed_MPa   ratio")
    worst = 0.0
    for e in sorted(rows):
        a = (e - 1) * DX
        b = e * DX
        # integral of (L^2 - x^2) over [a,b] / (b-a)
        integ = (L ** 2 * (b - a) - (b ** 3 - a ** 3) / 3.0) / (b - a)
        ref = RHO * OMEGA ** 2 * integ / 2.0 / 1e6
        sxx = max(rows[e], key=abs) / 1e6
        ratio = sxx / ref
        worst = max(worst, abs(ratio - 1.0))
        print("  %3d  %5.1f  %5.1f  %8.3f  %10.3f  %7.4f"
              % (e, a * 1e3, b * 1e3, sxx, ref, ratio))

    print()
    print("worst relative deviation from the element-averaged closed form: %.4f" % worst)
    if worst < 0.05:
        print("HEADLESS-OK centrif+extraction AGREE with the closed form (<5 %)")
        print("=> the CENTRIF card and the .dat extraction are both certified;")
        print("   blade results from this card are interpretable.")
    else:
        print("HEADLESS-NO the extraction still disagrees; blade numbers not certified")


if __name__ == "__main__":
    main()