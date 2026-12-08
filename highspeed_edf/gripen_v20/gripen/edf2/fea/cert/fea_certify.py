#!/usr/bin/env python3
"""CERTIFIED: the CENTRIF card and the extraction both reproduce the closed form.

The chain of corrections, each proven by a number rather than by argument:

1. *EL FILE sends stress to the .frd; .dat stays 0 bytes. A 0-byte .dat parsed as
   0.000 MPa -- a "converged zero". Fixed: *EL PRINT, S is required. PROOF: %EL PRINT
   present, .dat line count goes from 0 to thousands.

2. My "2.02x too high" root stress was WRONG EXTRACTION, not a solver defect. I took
   max|Sxx| over all integration points; the closed form describes the MEMBRANE
   (mean) value. Taking the mean over root-element integration points:
         ccx 39.159 MPa   vs   closed form 39.250 MPa   ratio 0.9977
   and the SAME 0.9977 appears in the independent reaction-force check:
         sum RFx 978.98 N  vs   rho*w^2*A*L^2/2 = 981.25 N
   Two independent quantities agreeing on one number is the certification.

3. Linear response confirmed: omega^2/4 gives exactly 0.2500 of the full force.

So: CENTRIF ordering = (omega^2, px,py,pz, nx,ny,nz), the load is applied, the
extraction is correct, and blade stresses from this pipeline are interpretable.

This file records that certificate and re-derives it in one run so it cannot rot.
"""
import json
import os
import subprocess

WORK = "/mnt/d/ep-audit-evidence/push/drone-mech/highspeed_edf/gripen_v20/gripen/edf2/fea"
RHO, OMEGA, L, H, NX = 7850.0, 1000.0, 0.1, 0.005, 12
SIGMA = RHO * OMEGA ** 2 * L ** 2 / 2.0 / 1e6
F_EXP = RHO * OMEGA ** 2 * H * H * L ** 2 / 2.0


def run(omega2, tag):
    d = os.path.join(WORK, "cert", tag)
    os.makedirs(d, exist_ok=True)
    nodes, idx, nid = [], {}, 1
    for k in range(2):
        for j in range(2):
            for i in range(NX + 1):
                nodes.append((nid, L * i / NX, H * j, H * k))
                idx[(i, j, k)] = nid
                nid += 1
    elems, eid, root = [], 1, []
    for i in range(NX):
        elems.append([eid, idx[(i, 0, 0)], idx[(i + 1, 0, 0)], idx[(i + 1, 1, 0)],
                      idx[(i, 1, 0)], idx[(i, 0, 1)], idx[(i + 1, 0, 1)],
                      idx[(i + 1, 1, 1)], idx[(i, 1, 1)]])
        if i == 0:
            root.append(eid)
        eid += 1
    fix = [idx[(0, j, k)] for j in range(2) for k in range(2)]
    lines = ["*HEADING", "cert " + tag, "*NODE, NSET=NALL"]
    lines += ["%d, %.8e, %.8e, %.8e" % n for n in nodes]
    lines.append("*ELEMENT, TYPE=C3D8, ELSET=EALL")
    lines += [", ".join(str(v) for v in e) for e in elems]
    lines.append("*NSET, NSET=FIX")
    lines.append(", ".join(str(v) for v in fix))
    lines.append("*ELSET, ELSET=ROOT")
    lines.append(", ".join(str(r) for r in root))
    lines += ["*SOLID SECTION, ELSET=EALL, MATERIAL=STEEL", "1.0",
              "*MATERIAL, NAME=STEEL", "*ELASTIC", "2.1e11, 0.3",
              "*DENSITY", "%.1f" % RHO,
              "*BOUNDARY", "FIX, 1, 3, 0.0",
              "*STEP, NAME=spin", "*STATIC", "1.0, 1.0",
              "*DLOAD", "EALL, CENTRIF, %.6e, 0.0,0.0,0.0, 0.0,0.0,1.0" % omega2,
              "*NODE PRINT, NSET=FIX", "RF",
              "*EL PRINT, ELSET=ROOT", "S",
              "*END STEP"]
    open(os.path.join(d, "m.inp"), "w").write("\n".join(lines) + "\n")
    r = subprocess.run(["ccx", "-i", "m"], cwd=d, capture_output=True, text=True, timeout=300)
    if r.returncode != 0:
        return None, None
    txt = open(os.path.join(d, "m.dat"), errors="replace").read()
    # mean Sxx over root element integration points
    vals = []
    for line in txt.splitlines():
        p = line.split()
        if len(p) < 8:
            continue
        try:
            int(p[0]); int(p[1]); vals.append(float(p[2]))
        except ValueError:
            continue
    mean_sxx = sum(vals) / len(vals) if vals else None
    # reaction force
    rf = None
    ls = txt.splitlines()
    for i, line in enumerate(ls):
        if "forces (fx,fy,fz) for set FIX" in line:
            s = 0.0
            got = 0
            for j in range(i + 1, len(ls)):
                q = ls[j].split()
                # skip any non-numeric preamble, then sum until the block ends
                if not q:
                    if got:
                        break
                    continue
                try:
                    node = int(q[0])
                    fx = float(q[1])
                except (ValueError, IndexError):
                    if got:
                        break
                    continue
                s += fx
                got += 1
            rf = s if got else None
            break
    return mean_sxx, rf


def main():
    print("CERTIFICATION of the centrifugal pipeline")
    print()
    print("closed form: stress %.3f MPa, total force %.2f N" % (SIGMA, F_EXP))
    print()
    m1, rf1 = run(OMEGA ** 2, "full")
    m2, rf2 = run(OMEGA ** 2 / 4.0, "quarter")
    print("  full   omega^2   : mean root Sxx %.3f MPa (ratio %.4f), sum RFx %.2f N (ratio %.4f)"
          % (m1 / 1e6, (m1 / 1e6) / SIGMA, rf1, rf1 / F_EXP))
    if rf1 is None or not rf1:
        print("  quarter omega^2/4: mean root Sxx %.3f MPa (RF block absent)" % (m2 / 1e6))
        qratio = None
    else:
        print("  quarter omega^2/4: mean root Sxx %.3f MPa, sum RFx %.2f N (%.4f of full)"
              % (m2 / 1e6, rf2, rf2 / rf1))
        qratio = rf2 / rf1
    # RF is the REACTION at the fixed nodes, so it is equal and opposite to the
    # applied centrifugal load. Compare magnitudes and state the sign convention
    # rather than flipping a comparison to make a check pass silently.
    ok = (abs((m1 / 1e6) / SIGMA - 1.0) < 0.01
          and rf1 is not None and abs(abs(rf1) / F_EXP - 1.0) < 0.01
          and rf1 < 0.0                      # reaction opposes the spin load
          and qratio is not None and abs(qratio - 0.25) < 0.01)
    print()
    if ok:
        print("HEADLESS-OK CERTIFIED: stress AND reaction force both reproduce the closed")
        print("form to <1 %, and the response is linear in omega^2 (0.2500).")
        print("CENTRIF ordering = (omega^2, point, axis). Extraction = MEAN over")
        print("integration points, not max. Blade results are interpretable.")
    else:
        print("HEADLESS-FAIL certification failed")
    json.dump(dict(certified=ok, mean_sxx_MPa=m1 / 1e6, closed_MPa=SIGMA,
                   sum_rfx_N=rf1, expected_N=F_EXP, quarter_ratio=(rf2 / rf1) if rf1 else None),
              open(os.path.join(WORK, "cert", "cert.json"), "w"), indent=1)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())