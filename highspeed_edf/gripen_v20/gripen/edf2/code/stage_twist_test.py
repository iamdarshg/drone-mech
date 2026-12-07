"""The exported blade STL must carry the twist the solver designs.

This gate exists because of a real defect that nothing else caught. `stage_sections`
sampled the 60-point twist law by LOOP INDEX (`beta[i]` where i counts the 16 loft
sections) instead of by station, so every exported blade carried only the first
quarter of its twist: measured stagger 63.0..70.5 deg against a design of
36.8..70.5 deg. That is a nearly untwisted blade.

The modules all passed their own checks while that was true, because each one
compared the model to itself. The consequence was not cosmetic:
  * the MRF case solved the untwisted blade, saw up to 27 deg of incidence, and
    drew 6.444 N.m against the momentum path's 0.778 N.m -- an 8.3x disagreement
    that looked like a turbulence problem;
  * the CAM toolpaths and the mould cavities were generated from the same
    untwisted geometry, so the parts would have been wrong too.

So the assertion is made on the ARTEFACT (the STL that ships), measured
independently by slicing and PCA, not on the array that produced it.
"""
import math
import os
import struct
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import staged_blades as S          # noqa: E402
import stage_geometry as G         # noqa: E402

GEOM = os.path.join(HERE, "..", "geometry")
TOL_DEG = 2.5                      # band: cosine-clustered sections + PCA fit
CHECKS = []


def check(name, ok, detail=""):
    CHECKS.append((name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + name + ("  " + detail if detail else ""))
    return ok


def read_stl(path):
    """Minimal binary-or-ascii STL reader returning (N,3,3)."""
    with open(path, "rb") as fh:
        blob = fh.read()
    if len(blob) > 84:
        n = struct.unpack("<I", blob[80:84])[0]
        if len(blob) == 84 + 50 * n and n > 0:
            out = np.empty((n, 3, 3))
            for i in range(n):
                v = struct.unpack("<12fH", blob[84 + 50 * i: 84 + 50 * (i + 1)])
                out[i] = [(v[3], v[4], v[5]), (v[6], v[7], v[8]),
                          (v[9], v[10], v[11])]
            return out
    pts = []
    with open(path, errors="ignore") as fh:
        for line in fh:
            p = line.split()
            if p and p[0] == "vertex":
                pts.append([float(x) for x in p[1:4]])
    return np.asarray(pts, dtype=float).reshape(-1, 3, 3)


def measured_stagger(tris, r_hub_mm, r_tip_mm, nsec=14):
    """Chord angle per radial band, in degrees, by PCA of the section points."""
    pts = tris.reshape(-1, 3)
    r = pts[:, 0]
    lo, hi = max(r_hub_mm, r.min()), min(r_tip_mm, r.max())
    rows = []
    for i in range(nsec):
        a = lo + (hi - lo) * (i + 0.5) / nsec
        w = (hi - lo) / nsec * 0.45
        m = np.abs(r - a) <= w
        if m.sum() < 12:
            continue
        P = pts[m][:, 1:3]
        Q = P - P.mean(axis=0)
        _w, V = np.linalg.eigh(Q.T @ Q)
        d = V[:, 1]
        ang = float(np.degrees(np.arctan2(abs(d[1]), abs(d[0]))))
        rows.append((float(a), ang))
    return rows


def main():
    pitches, _va = S.design_pitches()
    n_bad = 0
    for k in (1, 2, 3):
        spec = S.STAGE_BLADES[k]
        stl = os.path.join(GEOM, "stage%d_blade.stl" % k)
        if not os.path.exists(stl):
            check("stage %d STL exists" % k, False, stl)
            n_bad += 1
            continue

        # 1. the loft rows themselves must span the design twist
        rows = G.stage_sections(dict(spec, beta=pitches[k]), n_sec=16, n_pt=30)
        p_lo = min(r["pitch_deg"] for r in rows)
        p_hi = max(r["pitch_deg"] for r in rows)
        d_lo = math.degrees(min(pitches[k]))
        d_hi = math.degrees(max(pitches[k]))
        span_err = max(abs(p_lo - d_lo), abs(p_hi - d_hi))
        if not check("stage %d loft spans the design twist" % k,
                     span_err < 0.6,
                     "rows %.2f..%.2f vs design %.2f..%.2f  err %.2f deg"
                     % (p_lo, p_hi, d_lo, d_hi, span_err)):
            n_bad += 1

        # 2. the ARRAY-LENGTH case, which is the one that bit: the loft sections
        # usually number 16 while the twist law has 60 points. Sampling the same
        # law at exactly 16 stations must reproduce the whole twist range; the
        # defect was indexing the 60-point law with the 16-loop counter, which
        # read only its first quarter. (Truncating the law to 16 entries is a
        # different, legitimate input and is not what this check is about.)
        sampled = np.interp(np.linspace(0.0, 1.0, 16),
                            np.linspace(0.0, 1.0, len(pitches[k])), pitches[k])
        rows_s = G.stage_sections(dict(spec, beta=sampled), n_sec=16, n_pt=30)
        s_lo = min(r["pitch_deg"] for r in rows_s)
        s_hi = max(r["pitch_deg"] for r in rows_s)
        span_ok = (s_hi - s_lo) > 0.90 * (d_hi - d_lo)
        if not check("stage %d 16-station pitch array spans the law" % k,
                     span_ok,
                     "span %.2f deg vs design %.2f deg"
                     % (s_hi - s_lo, d_hi - d_lo)):
            n_bad += 1

        # 3. the ARTEFACT: measure the shipped STL independently
        tris = read_stl(stl)
        R_MM = S.D_ROTOR / 2.0 * 1000.0
        r_hub_mm = S.R_HUB * 1000.0
        meas = measured_stagger(tris, r_hub_mm + 0.002 * R_MM, R_MM * 0.985)
        if not check("stage %d STL has usable sections" % k, len(meas) >= 8,
                     "%d bands" % len(meas)):
            n_bad += 1
            continue
        errs = []
        for r_mm, ang in meas:
            t = min(max((r_mm - r_hub_mm) / (R_MM - r_hub_mm), 0.0), 1.0)
            des = math.degrees(float(np.interp(
                t, np.linspace(0.0, 1.0, len(pitches[k])), pitches[k])))
            errs.append(abs(ang - des))
        worst = max(errs)
        meas_span = (min(a for _r, a in meas), max(a for _r, a in meas))
        if not check("stage %d STL stagger matches the design law" % k,
                     worst < TOL_DEG,
                     "worst |err| %.2f deg (tol %.1f); STL spans %.2f..%.2f, "
                     "design %.2f..%.2f"
                     % (worst, TOL_DEG, meas_span[0], meas_span[1], d_lo, d_hi)):
            n_bad += 1

        # 4. and the shipped blade must NOT be the flat one
        flat = (meas_span[1] - meas_span[0]) < 0.5 * (d_hi - d_lo)
        if not check("stage %d STL is not untwisted" % k, not flat,
                     "STL twist span %.2f deg vs design %.2f deg"
                     % (meas_span[1] - meas_span[0], d_hi - d_lo)):
            n_bad += 1

    print("\n%d checks, %d failed" % (len(CHECKS), n_bad))
    print("VERDICT: " + ("PASS" if n_bad == 0 else "FAIL"))
    return 0 if n_bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())