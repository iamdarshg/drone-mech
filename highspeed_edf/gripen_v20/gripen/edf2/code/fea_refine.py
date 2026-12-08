#!/usr/bin/env python3
"""Is the 2x root stress a MESH artifact (1 element through thickness) or real?

WHY THIS TEST. The reaction force already certified the load: sum RFx = 978.98 N
against rho*w^2*A*L^2/2 = 981.25 N (ratio 0.9977), and exactly 0.25 when omega^2 is
quartered. So the CENTRIF card applies the right load and responds linearly, as it
must. Yet the root element reports 79.06 MPa where the axial closed form gives
39.25 MPa, a ratio of 2.019 that decays to 1.15 at the tip.

That signature is diagnostic. The bar is spun about z, so the radial direction
r = sqrt(x^2+y^2) and the body force has a y-COMPONENT rho*w^2*y as well as the
x-component rho*w^2*x. With only ONE element across y and z, the element cannot
represent that y-force's gradient, and its integration points straddle the whole
section -- so max-over-integration-points picks up the corner, not the membrane
average. Refining across the section must then drive the ratio to ~1.0. If it does
NOT, the load is being distributed wrongly and no blade number is trustworthy.

So: same problem, same closed form, three meshes (1x1, 2x2, 4x4 through section).
Reports the root-element ratio for each. This is a convergence check, not a claim.
"""
import os
import subprocess

WORK = "/mnt/d/ep-audit-evidence/push/drone-mech/highspeed_edf/gripen_v20/gripen/edf2/fea"
RHO, OMEGA, L, H, NX = 7850.0, 1000.0, 0.1, 0.005, 12
F_EXPECT = RHO * OMEGA ** 2 * H * H * L ** 2 / 2.0
SIGMA_ROOT = RHO * OMEGA ** 2 * L ** 2 / 2.0 / 1e6


def build(d, ny, nz):
    nodes, idx, nid = [], {}, 1
    for k in range(nz + 1):
        for j in range(ny + 1):
            for i in range(NX + 1):
                nodes.append((nid, L * i / NX, H * j / ny, H * k / nz))
                idx[(i, j, k)] = nid
                nid += 1
    elems, eid, root = [], 1, []
    for k in range(nz):
        for j in range(ny):
            for i in range(NX):
                elems.append([eid, idx[(i, j, k)], idx[(i + 1, j, k)],
                              idx[(i + 1, j + 1, k)], idx[(i, j + 1, k)],
                              idx[(i, j, k + 1)], idx[(i + 1, j, k + 1)],
                              idx[(i + 1, j + 1, k + 1)], idx[(i, j + 1, k + 1)]])
                if i == 0:
                    root.append(eid)      # collect while meshing; do not re-derive
                eid += 1
    fix = [idx[(0, j, k)] for j in range(ny + 1) for k in range(nz + 1)]
    lines = ["*HEADING", "bar refine %dx%d" % (ny, nz), "*NODE, NSET=NALL"]
    lines += ["%d, %.8e, %.8e, %.8e" % n for n in nodes]
    lines.append("*ELEMENT, TYPE=C3D8, ELSET=EALL")
    lines += [", ".join(str(v) for v in e) for e in elems]
    lines.append("*NSET, NSET=FIX")
    lines.append(", ".join(str(v) for v in fix))
    lines.append("*ELSET, ELSET=ROOTELEM")
    lines.append(", ".join(str(r) for r in root))
    lines += ["*SOLID SECTION, ELSET=EALL, MATERIAL=STEEL", "1.0",
              "*MATERIAL, NAME=STEEL", "*ELASTIC", "2.1e11, 0.3",
              "*DENSITY", "%.1f" % RHO,
              "*BOUNDARY", "FIX, 1, 3, 0.0",
              "*STEP, NAME=spin", "*STATIC", "1.0, 1.0",
              "*DLOAD", "EALL, CENTRIF, %.6e, 0.0,0.0,0.0, 0.0,0.0,1.0" % (OMEGA ** 2),
              "*NODE PRINT, NSET=FIX", "RF",
              "*EL PRINT, ELSET=ROOTELEM", "S",
              "*END STEP"]
    open(os.path.join(d, "m.inp"), "w").write("\n".join(lines) + "\n")
    return set(root)


def parse(d, root_ids):
    rows, rf = {}, None
    txt = open(os.path.join(d, "m.dat"), errors="replace").read()
    for line in txt.splitlines():
        p = line.split()
        if len(p) < 8:
            continue
        try:
            e, ip = int(p[0]), int(p[1])
            sxx = float(p[2])
        except ValueError:
            continue
        if e in root_ids:
            rows.setdefault(e, []).append(sxx)
    # reaction force block
    lines = txt.splitlines()
    for i, line in enumerate(lines):
        if "forces (fx,fy,fz) for set FIX" in line:
            s = 0.0
            for j in range(i + 1, len(lines)):
                q = lines[j].split()
                if len(q) < 4:
                    break
                try:
                    s += float(q[1])
                except ValueError:
                    break
            rf = s
            break
    return rows, rf


def main():
    print("closed-form root stress = %.3f MPa; expected total force %.2f N" % (SIGMA_ROOT, F_EXPECT))
    print()
    print(" mesh    root elems  ccx root avg (MPa)   closed (MPa)   ratio    sum RFx (N)")
    for ny, nz in ((1, 1), (2, 2), (4, 4)):
        d = os.path.join(WORK, "refine_%d%d" % (ny, nz))
        os.makedirs(d, exist_ok=True)
        root_ids = build(d, ny, nz)
        r = subprocess.run(["ccx", "-i", "m"], cwd=d, capture_output=True, text=True, timeout=600)
        if r.returncode != 0:
            print("  %dx%d  CCX FAILED" % (ny, nz))
            continue
        rows, rf = parse(d, root_ids)
        # average of the MEAN Sxx over root elements (mean over IPs), which is the
        # membrane value the closed form describes
        means = [sum(v) / len(v) for v in rows.values()]
        avg = sum(means) / len(means) / 1e6 if means else float("nan")
        print("  %dx%d      %3d        %10.3f        %10.3f   %6.4f   %10.2f"
              % (ny, nz, len(root_ids), avg, SIGMA_ROOT, avg / SIGMA_ROOT,
                 rf if rf is not None else float("nan")))
    print()
    print("READ: if the ratio converges to ~1.0 as the section is refined, the load")
    print("card is right and the 2x was a one-element-through-thickness artefact.")
    print("If the ratio STAYS ~2.0, the load distribution is wrong and blade stresses")
    print("must not be quoted.")


if __name__ == "__main__":
    main()