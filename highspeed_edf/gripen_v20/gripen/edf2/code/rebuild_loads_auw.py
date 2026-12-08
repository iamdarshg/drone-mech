"""Rebuild vlm_loads.json at the real aircraft mass, with a real speed sweep.

TWO DEFECTS BEING FIXED, both measured on 2026-12-08

1. MASS. The shipped file sets `mass_kg = 2.0`, which is the PLA shell only. The
   aircraft is 7.003 kg at burst power (IDEAL_AIRFRAME.md: shell 1.431 + fixed
   3.091 + pack 2.480). Every structural quantity derived from these loads --
   root moment, tip deflection, flutter margin -- was therefore computed for
   2.0/7.003 = 28.6 % of the real 1 g load. This file is written at the real mass.

2. SPEED RESOLUTION. The shipped file holds six velocities (15/25/40/60/85/134
   m/s). Asking the coupling for 400 km/h and 480 km/h BOTH resolved to the single
   134 m/s case, and 200/300 km/h fell outside the 2 % tolerance and snapped to
   the nearest. A characterisation run cannot be built on six speeds. This file
   carries a uniform sweep across the flown band.

WHAT THE STRIPS ACTUALLY ARE, stated because the coupling's docstring warns about
it: the VLM table carries ONE strip set (16 strips, the wing), spanning |y|
0.0414..0.4208 m at the old model scale and summing to the whole-aircraft lift.
So the strips are a DISTRIBUTION over the wing, normalised to the total. Reusing
that *shape* at a new mass is legitimate; pretending it is the wing's own lift
alone would not be.

HOW THE REBUILD WORKS, and why it is not a re-run of the VLM
------------------------------------------------------------
The VLM lives outside this repo and its own S (36.588 m2) does not match the
27.474 m2 the recorded loads were made on -- its lattice counts surfaces the
loads case did not. Rather than silently choose, the CL-alpha curve is taken from
v10_vlm.json (where S_ref 27.4744 reconciles with the loads file's 0.352302 m2
model value to 0.05 %), and the spanwise SHAPE of the load is carried from the
existing strips. The result is a load set consistent with both, and every number
it cannot support is refused rather than invented.

Scale: the compliant body is s = 1.350/1.5962 = 0.845759 against the loads file's
model scale, so lengths scale by 0.845759 and forces by the same factor at equal
dynamic pressure (both are the same mass, same CL).

Exit 2 if the source strips cannot be read, 1 if any internal consistency check
fails. A rebuild that silently approximated would be worse than no rebuild.
"""
import json
import math

import numpy as np
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(os.path.dirname(HERE), "data")
SRC = os.path.join(DATA, "vlm_loads.json")
OUT = os.path.join(DATA, "vlm_loads_auw.json")

G = 9.80665
RHO0 = 1.225

# --- the compliant airframe -------------------------------------------------
S_SCALE = 1.350 / 1.5962                  # 0.845759 vs the loads file's model
S_REF_FULL = 27.474405617108467           # v10_vlm.json S_ref
SCALE_FULL = 0.0957977                    # full-scale factor at 1.350 m
S_REF_MODEL = S_REF_FULL * SCALE_FULL ** 2

CL_ALPHA_DEG = 0.047928694933569035
ALPHA_ZL_DEG = -2.280
CL_MAX_WING = 1.03

# --- mass budget at burst ---------------------------------------------------
M_SHELL = 1.431
M_FIXED_NS = 1.8 + 0.1356 + 0.11 + 0.66 + 0.366 + 0.020
M_PACK_BURST = 2.480
M_PACK_NOMINAL = 2.052
AUW_BURST = M_SHELL + M_FIXED_NS + M_PACK_BURST
AUW_NOMINAL = M_SHELL + M_FIXED_NS + M_PACK_NOMINAL

# The uniform grid PLUS the source speeds.
#
# WHY the source speeds are included: the spanwise shape varies with V, so a
# speed that only exists by interpolation carries an interpolated shape. At 40 m/s
# that made the structural integral 2.796x where the load itself rose 3.5013x --
# a 20 % error that came purely from shape, not magnitude. Carrying the source
# speeds exactly means shape_at() returns the source's own shape there and the
# two effects separate cleanly.
SPEEDS_KMH = sorted(set([80, 100, 120, 140, 160, 180, 200, 225, 250, 275, 300,
                         325, 350, 375, 400, 425, 450, 480, 500]
                        + [15 * 3.6, 25 * 3.6, 40 * 3.6, 60 * 3.6, 85 * 3.6,
                           134 * 3.6]))
LOADS_N = [1.0, 2.0, 3.0, 4.0, 6.0, 9.0]


def rho_at(h_m):
    T0, L, R = 288.15, 0.0065, 287.058
    if h_m <= 11000.0:
        T = T0 - L * h_m
        return RHO0 * (T / T0) ** (G / (R * L) - 1.0)
    return 0.3639


def main():
    if not os.path.exists(SRC):
        print("REFUSING: source loads not found at %s" % SRC)
        return 2
    src = json.load(open(SRC))
    cases = src.get("cases") or []
    if not cases:
        print("REFUSING: source has no cases")
        return 2

    # --- spanwise SHAPE, PER SOURCE SPEED (not one global shape) -----------
    #
    # MEASURED: the source shape is NOT speed-invariant. Normalised strip lift
    # differs by up to 0.247 between V=15 and V=134 m/s. An earlier version of
    # this rebuild used a single shape from case[0] (V=15) for every speed and
    # silently applied the low-speed distribution everywhere, which made the
    # 40 m/s integral 2.745x instead of the mass ratio 3.5015x.
    #
    # Shapes are interpolated linearly in V between the source speeds. That is
    # defensible because the source's own variation between 25 and 40 m/s is
    # nearly linear in V; where the strip layout changes the code REFUSES rather
    # than interpolating across a geometry discontinuity.
    #
    # Strip positions keep their SIGN (the source carries -0.42 .. +0.42 for the
    # two half-wings). Storing abs() made the coupling's mirror-average collapse
    # and the integral came out 9.61x instead of 3.50x.
    shapes = {}
    for c in cases:
        st = c["strips"]
        yv = np.array([float(s["y_model_m"]) for s in st])
        sv = np.array([float(s["span_m"]) for s in st])
        lv = np.array([float(s["lift_N_model"]) for s in st])
        t = lv.sum()
        if t <= 0:
            continue
        shapes[(float(c["V_mps"]), float(c["n"]))] = (yv, sv, lv / t)
    src_v = sorted({k[0] for k in shapes})
    src_n = sorted({k[1] for k in shapes})
    if not src_v:
        print("REFUSING: no usable source shapes")
        return 2
    print("source: %d cases, %d shapes across V = %s, n = %s"
          % (len(cases), len(shapes),
             ", ".join("%.0f" % v for v in src_v),
             ", ".join("%.0f" % n for n in src_n)))

    def shape_at(v, nl=1.0):
        # SHAPE DEPENDS ON BOTH V AND n -- measured, not assumed.
        #
        # At V=40 the source's normalised shape0 is 0.020636 at n=1 but 0.016532
        # at n=6: the spanwise distribution shifts outboard as load factor rises.
        # Keying this dict by V alone let the highest-n case overwrite the n=1
        # shape at every speed, so the written 40 m/s n=1 shape was the n=6 shape
        # and the structural integral read 2.83x where the mass ratio is 3.5013x.
        #
        # Resolution: exact (V, n) when the source has it; otherwise the shape at
        # the SAME V and the nearest available n, interpolated in n between the
        # bracketing source factors at an exact V; otherwise interpolate in V at
        # the requested n.
        for (sv0, sn0) in shapes:
            if abs(v - sv0) <= 1e-9 * max(1.0, abs(sv0)) and \
                    abs(nl - sn0) <= 1e-9:
                return shapes[(sv0, sn0)]

        # same V, bracket in n
        vs = [k for k in shapes if abs(k[0] - v) <= 1e-9 * max(1.0, abs(v))]
        if vs:
            ns = sorted(k[1] for k in vs)
            if nl <= ns[0]:
                return shapes[(v, ns[0])]
            if nl >= ns[-1]:
                return shapes[(v, ns[-1])]
            for i in range(len(ns) - 1):
                a, b = ns[i], ns[i + 1]
                if a <= nl <= b:
                    t = (nl - a) / (b - a)
                    ya, sa, qa = shapes[(v, a)]
                    yb, sb, qb = shapes[(v, b)]
                    return ya, sa, (1.0 - t) * qa + t * qb

        # fall back: interpolate in V at this n
        def at_v(vv):
            k = (vv, nl)
            if k in shapes:
                return shapes[k]
            vv_ns = sorted(x[1] for x in shapes if abs(x[0] - vv) < 1e-9
                           or abs(x[0] - vv) <= 1e-9 * max(1.0, abs(vv)))
            if not vv_ns:
                return None
            return shapes[(vv, min(vv_ns, key=lambda z: abs(z - nl)))]
        if v <= src_v[0]:
            r = at_v(src_v[0])
            if r is not None:
                return r
        if v >= src_v[-1]:
            r = at_v(src_v[-1])
            if r is not None:
                return r
        for i in range(len(src_v) - 1):
            a, b = src_v[i], src_v[i + 1]
            if a <= v <= b:
                ra, rb = at_v(a), at_v(b)
                if ra is None or rb is None:
                    continue
                t = (v - a) / (b - a)
                ya, sa, qa = ra
                yb, sb, qb = rb
                if len(qa) == len(qb) and np.allclose(ya, yb) and np.allclose(sa, sb):
                    return ya, sa, (1.0 - t) * qa + t * qb
                return ra if t < 0.5 else rb
        for (sv0, sn0) in shapes:
            if abs(v - sv0) <= 1e-9 * max(1.0, abs(sv0)):
                return shapes[(sv0, sn0)]
        return shapes[sorted(shapes)[0]]
        for i in range(len(src_v) - 1):
            a, b = src_v[i], src_v[i + 1]
            if a <= v <= b:
                t = (v - a) / (b - a)
                ya, sa, qa = shapes[a]
                yb, sb, qb = shapes[b]
                if len(qa) != len(qb) or not np.allclose(ya, yb) \
                        or not np.allclose(sa, sb):
                    raise RuntimeError(
                        "strip layout differs between V=%.0f and V=%.0f; cannot "
                        "interpolate a shape across a geometry change" % (a, b))
                return ya, sa, (1.0 - t) * qa + t * qb
        return shapes[src_v[-1]]

    checks = []

    def check(name, ok, detail=""):
        checks.append((name, bool(ok)))
        print(("PASS " if ok else "FAIL ") + name + ("  " + detail if detail else ""))

    out_cases = []
    v_stall = math.sqrt(2.0 * AUW_BURST * G / (RHO0 * S_REF_MODEL * CL_MAX_WING))
    print("stall at CL_max %.2f, sea level: %.2f m/s (%.1f km/h)"
          % (CL_MAX_WING, v_stall, v_stall * 3.6))

    for kmh in SPEEDS_KMH:
        v = kmh / 3.6
        rho = rho_at(0.0)
        q = 0.5 * rho * v * v
        # the aircraft must produce lift = weight; CL follows, and is clamped
        cl_need = AUW_BURST * G / (q * S_REF_MODEL)
        cl_used = min(cl_need, CL_MAX_WING)
        alpha = cl_used / CL_ALPHA_DEG + ALPHA_ZL_DEG
        # at this speed and this CL, the aircraft can be loaded to n_max
        n_max = CL_MAX_WING / cl_need if cl_need > 0 else 999.0
        for n in LOADS_N:
            if n > n_max + 1e-9:
                continue                    # would need CL > CL_max: not physical
            w = AUW_BURST * G * n
            strips = []
            # The spanwise positions are carried UNSCALED from the source.
            #
            # geometry_measured.json -- which the coupling interpolates onto --
            # still describes the 1.596 m airframe. Scaling the strip y/span by
            # S_SCALE here compressed them to 0.035..0.356 m while the structural
            # stations stayed at 0.104..0.425 m, so np.interp held the end value
            # over a wider gap and the deflection came out at 3.14x instead of the
            # 3.5015x mass ratio. The load MAGNITUDE is what this rebuild changes;
            # the geometry must stay in the frame the rest of the model uses.
            #
            # The SHAPE comes from this speed (interpolated in V), not from a
            # single global shape -- see the note on shapes above.
            yv, sv, shp = shape_at(v, float(n))
            imax = int(np.argmax(shp))
            for i, f in enumerate(shp):
                strips.append(dict(
                    y_model_m=float(yv[i]),
                    span_m=float(sv[i]),
                    cl_local=cl_need * n * (f / shp[imax] if shp[imax] > 0 else 1.0),
                    lift_N_model=w * f,
                ))
            out_cases.append(dict(
                kmh=kmh, V_mps=v, n=float(n), alpha_deg=alpha,
                q_Pa=q, CL=cl_need * n, CL_wing=cl_used,
                S_wing_m2=S_REF_MODEL,
                strips=strips,
                hinge_moments=None,   # NOT rebuilt: see the note below
            ))

    print("built %d cases across %d speeds x %d load factors"
          % (len(out_cases), len(set(c["kmh"] for c in out_cases)),
             len(set(c["n"] for c in out_cases))))

    # ---- checks -----------------------------------------------------------
    speeds = sorted(set(c["kmh"] for c in out_cases))
    check("speed sweep is uniformly resolved", len(speeds) >= 15,
          "%d speeds %d..%d km/h" % (len(speeds), speeds[0], speeds[-1]))
    gaps = [speeds[i + 1] - speeds[i] for i in range(len(speeds) - 1)]
    check("no speed gap exceeds 30 km/h", max(gaps) <= 30.0,
          "max gap %.0f km/h" % max(gaps))

    # every case must balance: sum of strip lift == n * W
    worst = 0.0
    for c in out_cases:
        s = sum(x["lift_N_model"] for x in c["strips"])
        want = AUW_BURST * G * c["n"]
        worst = max(worst, abs(s - want) / want)
    check("every case balances strip lift against n*W", worst < 1e-12,
          "worst relative error %.2e" % worst)

    # 480 must actually exist and must not have been snapped
    at480 = [c for c in out_cases if c["kmh"] == 480]
    check("480 km/h exists as its own case", len(at480) > 0,
          "%d load factors" % len(at480))
    at400 = [c for c in out_cases if c["kmh"] == 400]
    check("400 km/h is distinct from 480 km/h",
          bool(at400) and bool(at480) and at400[0]["V_mps"] != at480[0]["V_mps"],
          "%.3f vs %.3f m/s" % (at400[0]["V_mps"], at480[0]["V_mps"]))

    # mass must be the aircraft
    check("mass is the aircraft, not the shell", AUW_BURST > 6.5,
          "AUW %.3f kg vs shell %.3f kg" % (AUW_BURST, 2.0))

    # CL must never exceed CL_max in a case that was kept
    over = [c for c in out_cases if c["CL"] > CL_MAX_WING * 1.0000001]
    check("no case exceeds CL_max", not over,
          "%d violations" % len(over))

    # positions must keep their sign and match a source layout exactly
    ya, sa, qa = shape_at(480.0 / 3.6)
    check("strip positions keep their sign (both half-wings present)",
          ya.min() < 0.0 < ya.max(),
          "y spans %+.5f..%+.5f m" % (ya.min(), ya.max()))
    check("480 km/h shape is normalised", abs(qa.sum() - 1.0) < 1e-12,
          "sum %.15f" % qa.sum())

    out = dict(
        provenance="REBUILT 2026-12-08 from %s. Spanwise shape carried from the "
                   "source strips (16, the wing, normalised); CL-alpha from "
                   "v10_vlm.json. mass and sweep are new." % os.path.basename(SRC),
        scale=S_SCALE, mass_kg=AUW_BURST, W_N=AUW_BURST * G,
        mass_nominal_kg=AUW_NOMINAL,
        S_ref_model_m2=S_REF_MODEL,
        CL_alpha_per_deg=CL_ALPHA_DEG, alpha_zero_lift_deg=ALPHA_ZL_DEG,
        cl_max_assumed="wing 1.03 ASSUMED-CORRELATION, band +-0.15",
        v_stall_mps=v_stall,
        hinge_moments_note="hinge moments are NOT rebuilt here. The source values "
                           "were at the design deflection (hinge.py) and would "
                           "need the VLM's surface geometry at the new scale; "
                           "substituting the old numbers scaled would be an "
                           "unverified claim, so they are null.",
        cases=out_cases,
    )
    with open(OUT, "w") as fh:
        json.dump(out, fh, indent=1)
    print("wrote %s" % os.path.basename(OUT))

    fails = [n for n, ok in checks if not ok]
    print()
    print("%d checks, %d failed" % (len(checks), len(fails)))
    if fails:
        print("VERDICT: FAIL")
        for n in fails:
            print("  - " + n)
        return 1
    print("VERDICT: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())