#!/usr/bin/env python3
"""Pinning tests for round59_drag_basis.py -- the adjudicated 480 km/h drag basis.

Run from anywhere:
    python test_round59_drag_basis.py

WHAT THIS PINS AND WHY.
Round 59 replaced the programme's 480 km/h drag basis: 56.31 N (band 55.34-56.88 N)
on the 1.35 m R-01-compliant airframe, not 79.35 N (which is the 1.596 m body on
S_ref 0.3523023 m2).  The change is only real if a corrupted artifact turns the test
red, so this file does three things:

  1. Pins the adjudicated numbers in round59_drag_basis.json.
  2. Re-derives them from first principles in this file (q from rho and V0; the
     round-44 linear drag model; the actuator-disk thrust; the 1.20x requirement)
     and re-measures the compliant STL (length, span, fuselage width/height,
     closed-surface area) rather than trusting the JSON's copy of them.
  3. Proves the test has teeth: each mutant (in a TEMPORARY copy of the JSON, never
     the live file) must make this test fail.

Set R59_DRAG_JSON to test a copy (used by the mutation harness).
"""
import json
import math
import os
import struct
import subprocess
import sys
import tempfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
J_DEFAULT = os.path.join(HERE, "round59_drag_basis.json")
STL = os.path.join(os.path.dirname(os.path.dirname(HERE)), "airframe",
                   "gripen_print_v24_r01compliant.stl")

RHO = 1.225
V0 = 480.0 / 3.6
Q = 0.5 * RHO * V0 * V0
S_REF_COMPLIANT = 0.252140
S_REF_MODEL = 0.3523023094899772
S_WET_DESIGN = 0.9228
S_WET_LO = 0.8978
S_WET_HI = 0.9376
FRIC_ANCHOR = 34.97203899985723
DUCT_MEASURED = 20.36251277863028
P_SHAFT = 6 * 2700.0 * 0.88 * 0.97

fails = []


def ck(cond, msg):
    if not cond:
        fails.append(msg)


def read_stl(path):
    with open(path, "rb") as fh:
        fh.read(80)
        n = struct.unpack("<I", fh.read(4))[0]
        raw = fh.read(n * 50)
    arr = np.frombuffer(raw, dtype=np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)),
                                             ("a", "<u2")]))
    v = arr["v"].astype(np.float64)
    pts = v.reshape(-1, 3)
    area = 0.5 * np.linalg.norm(np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0]),
                                axis=1).sum()
    return n, pts, float(area)


def thrust(P, A, eta):
    def f(vj):
        return 0.5 * RHO * A * (vj * vj - V0 * V0) * (vj + V0) - 2.0 * eta * P
    lo, hi = V0, 600.0
    for _ in range(300):
        mid = 0.5 * (lo + hi)
        if f(mid) > 0:
            hi = mid
        else:
            lo = mid
    vj = 0.5 * (lo + hi)
    return 0.5 * RHO * A * (vj * vj - V0 * V0)


def main():
    J = os.environ.get("R59_DRAG_JSON", J_DEFAULT)
    ck(os.path.isfile(J), "round59_drag_basis.json missing")
    if not os.path.isfile(J):
        return report()
    d = json.load(open(J, encoding="utf-8"))

    # ---- identity and headline -------------------------------------------
    for k in ("round", "q_Pa", "s_ref_m2", "s_ref_model_m2", "body_1596_drag_N",
              "compliant_drag_N", "band_N", "need_N", "cd0", "cf", "wetted_m2",
              "wetted_band_m2", "geometry", "candidates", "checks", "verdict",
              "consequence", "limits", "provenance"):
        ck(k in d, "top-level key missing: " + k)
    ck(d.get("round") == 59, "round must be 59")
    ck(d.get("body_1596_is_1596mm") is True, "79.35 N must be flagged as the 1.596 m body")

    # ---- independent re-derivation of the drag numbers -------------------
    ck(abs(Q - 10888.889) < 0.01, "q = 10888.889 Pa (0.5*1.225*(480/3.6)^2)")
    ck(abs(d.get("q_Pa", 0) - Q) < 0.01, "q_Pa must equal 0.5*rho*V0^2")
    ck(abs(d.get("s_ref_m2", 0) - S_REF_COMPLIANT) < 1e-9, "S_ref compliant 0.25214")
    ck(abs(d.get("s_ref_model_m2", 0) - S_REF_MODEL) < 1e-9, "S_ref model 0.3523023")
    d79 = Q * S_REF_MODEL * 0.020685
    ck(abs(d79 - 79.352) < 0.01, "79.35 N = q*S_ref_model*CD 0.020685")
    ck(abs(d.get("body_1596_drag_N", 0) - 79.352) < 0.01, "79.35 N is the 1.596 m drag")
    ck(abs(d.get("body_1596_CD", 0) - 0.020685) < 1e-6, "1.596 m CD 0.020685")

    def model(swet):
        return FRIC_ANCHOR * (swet / S_WET_LO) + DUCT_MEASURED

    ck(abs(model(S_WET_DESIGN) - 56.308) < 0.01,
       "round-44 model at 0.9228 m2 must give 56.31 N")
    ck(abs(model(S_WET_LO) - 55.335) < 0.01, "band lower 55.34 N at 0.8978 m2")
    ck(abs(model(S_WET_HI) - 56.885) < 0.01, "band upper 56.88 N at 0.9376 m2")
    ck(abs(d.get("compliant_drag_N", 0) - 56.308) < 0.01, "design drag 56.31 N")
    ck(abs(d.get("band_N", [0, 0])[0] - 55.335) < 0.01, "band[0] 55.34")
    ck(abs(d.get("band_N", [0, 0])[1] - 56.885) < 0.01, "band[1] 56.88")
    ck(abs(d.get("need_N", 0) - 1.2 * 56.308) < 0.02,
       "need_N = 1.20 x design = 67.57 N, not 95.22 N")
    ck(abs(d.get("need_N", 0) - 95.22) > 20.0,
       "need_N must not be the old 95.22 N")
    ck(abs(d.get("cd0", 0) - 56.308 / (Q * S_REF_COMPLIANT)) < 1e-6,
       "CD0 = 56.31/(q*S_ref_compliant)")
    ck(abs(d.get("cf", 0) - 0.074 / (RHO * V0 * 1.35 / 1.5e-5) ** 0.2) < 1e-6,
       "Cf = 0.074/Re^0.2 at Re 1.470e7")
    ck(abs(d.get("wetted_m2", 0) - S_WET_DESIGN) < 1e-9, "design S_wet 0.9228")
    ck(d.get("wetted_band_m2") == [S_WET_LO, S_WET_HI],
       "wetted band [0.8978, 0.9376]")

    # ---- geometry: re-measure the compliant STL independently ------------
    ck(os.path.isfile(STL), "compliant STL missing: " + STL)
    if os.path.isfile(STL):
        ntri, pts, area = read_stl(STL)
        ck(ntri == 47952, "compliant STL should have 47,952 triangles (got %d)" % ntri)
        length = float(pts[:, 0].max() - pts[:, 0].min())
        span = float(pts[:, 2].max() - pts[:, 2].min())
        ck(abs(length - 1.349988) < 1e-5, "length 1.349988 m")
        ck(length <= 1.35, "R-01 <= 1.35 m")
        ck(abs(span - 0.718855) < 1e-5, "span 0.718855 m")
        ck(span <= 1.00, "R-02 <= 1.00 m")
        ck(abs(area - 1.212910) < 1e-4, "closed-surface area 1.21291 m2")
        ck(area < 1.5868, "1.5868 m2 wetted exceeds the closed solid")
        g = d.get("geometry", {})
        ck(abs(g.get("length_m", 0) - length) < 1e-5, "JSON length matches STL")
        ck(abs(g.get("span_m", 0) - span) < 1e-5, "JSON span matches STL")
        ck(abs(g.get("fus_width_m", 0) - 0.17195) < 1e-5, "fuselage width 171.95 mm")
        ck(abs(g.get("fus_height_m", 0) - 0.139308) < 1e-5, "fuselage height 139.31 mm")
        ck(g.get("two_87p6_fit") is False, "two 87.6 mm ducts must be flagged as not fitting")
        ck(2 * 87.6 > g.get("fus_width_m", 0) * 1000.0,
           "2 x 87.6 = 175.2 mm > 171.95 mm fuselage width")
        ck(abs(g.get("max_duct_each_mm", 0) - 85.97) < 0.01,
           "max pair diameter 85.97 mm each")
        ck(abs(g.get("max_duct_single_mm", 0) - 139.31) < 0.01,
           "single-duct height cap 139.31 mm")
        ck(abs(g.get("max_duct_existing_exhaust_mm", 0) - 77.3) < 0.05,
           "existing exhaust station caps a duct at 77.3 mm")

    # ---- candidate table --------------------------------------------------
    cands = {c.get("label", ""): c for c in d.get("candidates", [])}
    for lab, c in cands.items():
        if lab.startswith("79.35") and "airframe_coupling" in lab:
            ck(c.get("admissible") is False, "79.35 N must be inadmissible")
        if lab.startswith("44.64"):
            ck(c.get("admissible") is False, "44.64 N must be inadmissible (omits measured duct)")
        if lab.startswith("56.31"):
            ck(c.get("admissible") is True, "56.31 N must be admissible (design value)")
        if lab.startswith("55.33") or lab.startswith("56.58") or lab.startswith("67.67"):
            ck(c.get("admissible") is True, "%s must be admissible" % lab)
        if lab.startswith("74.17"):
            ck(c.get("admissible") is False, "74.17 N CFD must be inadmissible")
    ck(len(cands) >= 7, "at least 7 drag candidates traced")

    # ---- thrust: +20 % closes at 2.7 kW ----------------------------------
    A_pair = 2 * math.pi * (0.0876 / 2) ** 2
    A_fit = 2 * math.pi * (0.08597 / 2) ** 2
    t85 = thrust(P_SHAFT, A_pair, 0.85)
    t90 = thrust(P_SHAFT, A_pair, 0.90)
    tf90 = thrust(P_SHAFT, A_fit, 0.90)
    ck(abs(t90 - 82.06) < 0.05, "2x87.6 at eta 0.90 gives 82.06 N")
    ck(abs(t85 - 77.93) < 0.05, "2x87.6 at eta 0.85 gives 77.93 N")
    ck(abs(tf90 - 81.76) < 0.05, "2x85.97 at eta 0.90 gives 81.76 N")
    ck(t90 >= 1.2 * 56.308, "82.06 N clears the 67.57 N +20 % target")
    ck(t85 >= 1.2 * 56.308, "77.93 N clears +20 % even at eta 0.85")
    ck(tf90 >= 1.2 * 56.308, "buildable pair 2x85.97 clears +20 %")
    ck(abs(P_SHAFT - 13828.32) < 0.1, "P_shaft 13 828.3 W")

    # ---- self-check record ------------------------------------------------
    checks = d.get("checks", [])
    ck(len(checks) == 8, "artifact records 8 self-checks")
    ck(all(c.get("ok") for c in checks), "every recorded self-check must be ok")

    # ---- verdict must state the adjudication -----------------------------
    v = d.get("verdict", "")
    ck("56.31" in v and "79.35" in v, "verdict names 56.31 N and 79.35 N")
    ck("1.596" in v, "verdict names the 1.596 m body")
    ck("87.6" in v and "85.97" in v, "verdict names both duct pairs")
    ck(len(d.get("limits", [])) >= 5, "limits section is present")
    ck(len(d.get("provenance", {})) >= 6, "provenance section is present")
    return report()


def report():
    if fails:
        print("RED: %d failure(s)" % len(fails))
        for f in fails:
            print("  -", f)
        return 1
    print("GREEN: all round59 drag-basis assertions pass")
    return 0


# ---- mutation harness: prove the test has teeth --------------------------
MUTANTS = [
    ("79.35 declared admissible",
     lambda d: d["candidates"][0].__setitem__("admissible", True)),
    ("design drag back to 79.35",
     lambda d: d.__setitem__("compliant_drag_N", 79.352)),
    ("need_N back to 95.22",
     lambda d: d.__setitem__("need_N", 95.22)),
    ("two 87.6 flagged as fitting",
     lambda d: d["geometry"].__setitem__("two_87p6_fit", True)),
    ("fuselage width inflated to 180 mm",
     lambda d: d["geometry"].__setitem__("fus_width_m", 0.180)),
    ("S_ref model swapped into S_ref compliant",
     lambda d: d.__setitem__("s_ref_m2", S_REF_MODEL)),
    ("1.20x target dropped to 60 N",
     lambda d: d.__setitem__("need_N", 60.0)),
]


def run_mutants():
    d0 = json.load(open(J_DEFAULT, encoding="utf-8"))
    tmpdir = tempfile.mkdtemp(prefix="r59mut_")
    caught = 0
    for name, mut in MUTANTS:
        d = json.loads(json.dumps(d0))
        mut(d)
        p = os.path.join(tmpdir, "mut.json")
        json.dump(d, open(p, "w"))
        env = dict(os.environ, R59_DRAG_JSON=p)
        r = subprocess.run([sys.executable, os.path.abspath(__file__)],
                           capture_output=True, text=True, env=env)
        ok = r.returncode != 0
        caught += 1 if ok else 0
        print("  %-52s %s" % (name, "CAUGHT (red)" if ok else "SURVIVED (bad)"))
    print("mutants caught: %d/%d" % (caught, len(MUTANTS)))
    return caught == len(MUTANTS)


def test_round59_drag_basis_artifact():
    """pytest entry point: the same checks as `python test_round59_drag_basis.py`."""
    assert main() == 0, "round59 drag-basis assertions failed (see stdout)"


if __name__ == "__main__":
    if "--mutants" in sys.argv:
        sys.exit(0 if run_mutants() else 1)
    sys.exit(main())
