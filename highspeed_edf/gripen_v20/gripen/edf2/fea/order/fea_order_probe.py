#!/usr/bin/env python3
"""Find the CENTRIF argument order that reproduces a hand calculation.

THE TRAP THIS EXISTS FOR. A mis-ordered CENTRIF card does not always error. ccx can
converge, write full results, and return ZERO stress -- which reads as "the part is
fine" when in fact no load was applied. I hit exactly that: three plausible
orderings all returned 0.000 MPa with exit 0.

THE TEST CASE (exact closed form):
    bar along x, 0..L, section H, spun about the Z axis through the origin
    r = sqrt(x^2 + y^2); centrifugal body load = rho*omega^2*r
    root (x=0) stress for a slender bar ~ rho*omega^2*L^2/2 = 39.250 MPa

Candidate orderings are generated and each is graded against 39.25 MPa. ccx's own
stdout is captured so a silently-ignored card can be distinguished from a
misparsed one.

Also recorded: ccx writes stress to the .dat ONLY under *EL PRINT -- *EL FILE sends
it to the .frd instead, and a 0-byte .dat silently reads as zero stress.
"""
import itertools
import json
import os
import subprocess
import sys

WORK = os.environ.get(
    "FEA_WORK",
    "/mnt/d/ep-audit-evidence/push/drone-mech/highspeed_edf/gripen_v20/gripen/edf2/fea",
)

RHO = 7850.0
OMEGA = 1000.0
L = 100.0
H = 5.0
NX = 12
SIGMA_HAND = RHO * OMEGA ** 2 * (L * 1e-3) ** 2 / 2.0 / 1e6


def mesh():
    nodes, idx, nid = [], {}, 1
    for k in range(2):
        for j in range(2):
            for i in range(NX + 1):
                nodes.append((nid, L * i / NX, H * j, H * k))
                idx[(i, j, k)] = nid
                nid += 1
    elems, eid = [], 1
    for j in range(1):
        for i in range(NX):
            elems.append([eid, idx[(i, j, 0)], idx[(i + 1, j, 0)],
                          idx[(i + 1, j + 1, 0)], idx[(i, j + 1, 0)],
                          idx[(i, j, 1)], idx[(i + 1, j, 1)],
                          idx[(i + 1, j + 1, 1)], idx[(i, j + 1, 1)]])
            eid += 1
    return nodes, elems, idx


def build_inp(path, dload_line):
    nodes, elems, idx = mesh()
    fix = [idx[(0, j, k)] for j in range(2) for k in range(2)]
    lines = ["*HEADING", "centrif order probe", "*NODE, NSET=NALL"]
    lines += ["%d, %.6f, %.6f, %.6f" % n for n in nodes]
    lines.append("*ELEMENT, TYPE=C3D8, ELSET=EALL")
    lines += [", ".join(str(v) for v in e) for e in elems]
    lines.append("*NSET, NSET=FIX")
    lines.append(", ".join(str(v) for v in fix))
    lines += ["*SOLID SECTION, ELSET=EALL, MATERIAL=STEEL", "1.0",
              "*MATERIAL, NAME=STEEL", "*ELASTIC", "210000.0, 0.3",
              "*DENSITY", "%.1f" % RHO,
              "*BOUNDARY", "FIX, 1, 3, 0.0",
              "*STEP, NAME=spin", "*STATIC", "1.0, 1.0",
              "*DLOAD", dload_line,
              "*EL PRINT, ELSET=EALL", "S",
              "*END STEP"]
    with open(path, "w") as fh:
        fh.write("\n".join(lines) + "\n")


def max_abs_sxx(dat):
    if not os.path.exists(dat):
        return None, 0
    best, nrows = 0.0, 0
    for line in open(dat, errors="replace"):
        p = line.split()
        if len(p) < 8:
            continue
        try:
            int(p[0]); int(p[1])
            v = float(p[2])
        except ValueError:
            continue
        nrows += 1
        best = max(best, abs(v))
    return best, nrows


def run(tag, line):
    d = os.path.join(WORK, "order", tag)
    os.makedirs(d, exist_ok=True)
    build_inp(os.path.join(d, "m.inp"), line)
    r = subprocess.run(["ccx", "-i", "m"], cwd=d, capture_output=True, text=True, timeout=300)
    log = ((r.stdout or "") + (r.stderr or ""))
    open(os.path.join(d, "ccx.log"), "w").write(log)
    warn = [l.strip() for l in log.splitlines() if "WARN" in l.upper() or "ERROR" in l.upper()]
    sxx, nrows = max_abs_sxx(os.path.join(d, "m.dat"))
    return dict(rc=r.returncode, sxx=sxx, rows=nrows, warn=warn[:4])


def main():
    os.makedirs(os.path.join(WORK, "order"), exist_ok=True)
    w2 = OMEGA ** 2
    # point on the z axis, spin direction +z, omega^2
    P = "0.0, 0.0, 0.0"
    AX = "0.0, 0.0, 1.0"
    cands = {
        # which position does omega^2 occupy?
        "P_AX_w2": "EALL, CENTRIF, %s, %s, %.6e" % (P, AX, w2),
        "w2_P_AX": "EALL, CENTRIF, %.6e, %s, %s" % (w2, P, AX),
        # axis first, then point
        "AX_P_w2": "EALL, CENTRIF, %s, %s, %.6e" % (AX, P, w2),
        # with omega (not squared)
        "P_AX_w": "EALL, CENTRIF, %s, %s, %.6e" % (P, AX, OMEGA),
        # manual order: omega2, then point, then axis is above; also try no point
        "w2_AX": "EALL, CENTRIF, %.6e, %s" % (w2, AX),
    }
    print("hand value = %.3f MPa" % SIGMA_HAND)
    out = {}
    for tag, line in cands.items():
        r = run(tag, line)
        if r["sxx"] is None or r["rows"] == 0:
            print("  %-10s rc=%d  NO STRESS ROWS  warn=%s" % (tag, r["rc"], r["warn"]))
            out[tag] = dict(line=line, **r, match=False)
            continue
        err = abs(r["sxx"] - SIGMA_HAND) / SIGMA_HAND * 100.0
        ok = err < 3.0
        print("  %-10s rc=%d  Sxx=%10.3f MPa err %8.2f %% %s"
              % (tag, r["rc"], r["sxx"], err, "MATCH" if ok else ""))
        out[tag] = dict(line=line, **r, err_pct=err, match=ok)
    win = [k for k, v in out.items() if v.get("match")]
    print()
    print("HEADLESS-OK " + ",".join(win) if win else "HEADLESS-FAIL none matched")
    json.dump(dict(hand_MPa=SIGMA_HAND, results=out, winners=win),
              open(os.path.join(WORK, "order", "order.json"), "w"), indent=1)


if __name__ == "__main__":
    main()