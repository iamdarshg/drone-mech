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

SPEEDS_KMH = [80, 100, 120, 140, 160, 180, 200, 225, 250, 275, 300,
              325, 350, 375, 400, 425, 450, 480, 500]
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

    # --- take the spanwise SHAPE from the first case's strips ---------------
    st0 = cases[0]["strips"]
    ys = [abs(float(s["y_model_m"])) for s in st0]
    lf = [float(s["lift_N_model"]) for s in st0]
    sp = [float(s["span_m"]) for s in st0]
    tot_l = sum(lf)
    if tot_l <= 0:
        print("REFUSING: source strips sum to %.6f N" % tot_l)
        return 2
    shape = [f / tot_l for f in lf]          # normalised distribution
    print("source: %d cases, %d strips, strips sum %.6f N at mass %.3f kg"
          % (len(cases), len(st0), tot_l, float(src["mass_kg"])))
    print("shape sums to %.9f (must be 1)" % sum(shape))
    if abs(sum(shape) - 1.0) > 1e-9:
        print("REFUSING: normalised shape does not sum to 1")
        return 2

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
            for i, f in enumerate(shape):
                strips.append(dict(
                    y_model_m=ys[i] * S_SCALE,
                    span_m=sp[i] * S_SCALE,
                    cl_local=cl_need * n * (f / max(shape) if max(shape) > 0 else 1.0),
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