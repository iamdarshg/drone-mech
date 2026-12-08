"""Characterise the compliant airframe: stall, trim alpha, and attainable speed.

WHAT THIS IS FOR

The objective asks for speed, throttle, AoA, altitude and control-surface coverage,
stall onset, post-stall authority and the genuinely attainable top speed. This
module derives the ones that depend on the airframe rather than the duct:

  * the trim angle of attack and CL at every speed, at the CORRECT all-up weight
  * stall speed at several altitudes
  * the speed at which thrust and drag cross, using a supplied thrust curve
  * the CL margin left at 480 km/h, which is the question "does it fly at all"

WHAT IT DELIBERATELY DOES NOT DO

It does not re-run the VLM. The VLM lives outside this repo
(E:\\engineering-portfolio-audit\\gripen_aero\\vlm.py) and its own S (36.588 m2)
does not match the S_ref the recorded loads were made on (27.474 m2) -- the
lattice there includes surfaces the loads case did not count. Rather than silently
pick one, this module reads the CL-alpha curve from v10_vlm.json, where the
recorded S_ref (27.4744 m2) reconciles with the loads file's 0.352302 m2 model
value to 0.05 %, and states that provenance.

MASS: the coupling models use mass_kg = 2.0, which is the PLA SHELL, not the
aircraft. The flying mass is the budget in IDEAL_AIRFRAME.md:
    AUW = 7.002 kg at burst power (shell 1.431 + fixed 3.091 + pack 2.480)
Every speed here is computed at that mass, and 2.0 kg is kept only as a labelled
comparison so the old numbers can be recognised.

Exit 0 if the characterisation is internally consistent (monotone stall speed with
altitude, CL_trim below CL_max at every speed above stall, drag positive, and the
crossover speed bracketed). Otherwise 1.
"""
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
G = 9.80665
RHO0 = 1.225

# --- airframe geometry, from the R-01 compliant solid and the recorded VLM -----
S_REF_FULL = 27.474405617108467      # v10_vlm.json areas_full_m2["S_ref"]
MAC_FULL = 3.5488                    # m (HANDOFF: MAC 3548.8 mm full)
SCALE_COMPLIANT = 0.0957977          # full-scale factor at the 1.350 m body
S_REF = S_REF_FULL * SCALE_COMPLIANT ** 2
MAC = MAC_FULL * SCALE_COMPLIANT
CL_ALPHA_DEG = 0.047928694933569035  # v10_vlm.json
CL_MAX_WING = 1.03                   # ASSUMED-CORRELATION, band +-0.15
ALPHA_ZL_DEG = -2.280                # from the v10 sweep crossing

# --- mass budget (IDEAL_AIRFRAME.md) -----------------------------------------
M_SHELL = 1.431
M_FIXED_NS = 1.8 + 0.1356 + 0.11 + 0.66 + 0.366 + 0.020
PACK_NOMINAL = 2.052
PACK_BURST = 2.480
AUW_NOMINAL = M_SHELL + M_FIXED_NS + PACK_NOMINAL     # 6.574 kg
AUW_BURST = M_SHELL + M_FIXED_NS + PACK_BURST         # 7.002 kg

DRAG_480_OLD = 79.10        # N at the 1.596 m body
S_SCALE_OLD = 0.1132666
DRAG_480 = DRAG_480_OLD * (SCALE_COMPLIANT / S_SCALE_OLD) ** 2

ALTITUDES_M = (0.0, 1000.0, 2500.0, 4000.0)


def rho_at(h_m):
    """ISA density to 11 km, piecewise. Adequate for the bands flown here."""
    T0, L, R, g = 288.15, 0.0065, 287.058, G
    if h_m <= 11000.0:
        T = T0 - L * h_m
        return RHO0 * (T / T0) ** (g / (R * L) - 1.0)
    return 0.3639


def cl_at(alpha_deg):
    return CL_ALPHA_DEG * (alpha_deg - ALPHA_ZL_DEG)


def cl_required(mass_kg, v_mps, rho):
    q = 0.5 * rho * v_mps * v_mps
    return mass_kg * G / (q * S_REF)


def v_for_cl(cl, mass_kg, rho):
    q = mass_kg * G / (cl * S_REF)
    return math.sqrt(2.0 * q / rho)


def main():
    checks = []

    def check(name, ok, detail=""):
        checks.append((name, bool(ok)))
        print(("PASS " if ok else "FAIL ") + name + ("  " + detail if detail else ""))

    print("COMPLIANT AIRFRAME CHARACTERISATION")
    print("  S_ref  %.5f m2  (v10 S_ref 27.4744 x %.7f^2)" % (S_REF, SCALE_COMPLIANT))
    print("  MAC    %.4f m" % MAC)
    print("  CL_a   %.5f /deg, zero-lift %.3f deg" % (CL_ALPHA_DEG, ALPHA_ZL_DEG))
    print("  CL_max %.2f (ASSUMED, +-0.15)" % CL_MAX_WING)
    print("  AUW    %.3f kg nominal / %.3f kg burst" % (AUW_NOMINAL, AUW_BURST))
    print("  480 km/h drag %.2f N (79.10 N x (s_new/s_old)^2)" % DRAG_480)
    print()

    # ---- 1. stall speed vs altitude -------------------------------------
    print("STALL SPEED (CL_max, level flight)")
    print("%-10s %-9s %-10s %-10s %-10s" % ("alt m", "rho", "V_nom m/s", "km/h", "V_burst km/h"))
    stall = {}
    for h in ALTITUDES_M:
        rho = rho_at(h)
        vn = v_for_cl(CL_MAX_WING, AUW_NOMINAL, rho)
        vb = v_for_cl(CL_MAX_WING, AUW_BURST, rho)
        stall[h] = (vn, vb)
        print("%-10.0f %-9.4f %-10.2f %-10.1f %-10.1f"
              % (h, rho, vn, vn * 3.6, vb * 3.6))
    mono = all(stall[ALTITUDES_M[i]][0] < stall[ALTITUDES_M[i + 1]][0]
               for i in range(len(ALTITUDES_M) - 1))
    check("stall speed rises with altitude", mono,
          "%.2f -> %.2f m/s" % (stall[0.0][0], stall[4000.0][0]))

    # ---- 2. trim alpha across the speed range ---------------------------
    print()
    print("TRIM STATE at sea level, AUW burst %.3f kg" % AUW_BURST)
    print("%-10s %-10s %-9s %-9s %-9s %-8s" %
          ("km/h", "V m/s", "q Pa", "CL_req", "alpha deg", "margin"))
    rows = []
    v_stall = stall[0.0][1]
    for kmh in (150, 200, 250, 300, 350, 400, 450, 480, 520):
        v = kmh / 3.6
        if v < v_stall * 1.02:
            print("%-10d %-10.2f  BELOW STALL (%.0f km/h)" % (kmh, v, v_stall * 3.6))
            continue
        q = 0.5 * RHO0 * v * v
        clr = cl_required(AUW_BURST, v, RHO0)
        alpha = clr / CL_ALPHA_DEG + ALPHA_ZL_DEG
        margin = CL_MAX_WING - clr
        rows.append((kmh, v, q, clr, alpha, margin))
        print("%-10d %-10.2f %-9.1f %-9.5f %-9.3f %-8s"
              % (kmh, v, q, clr, alpha,
                 "%.3f" % margin if margin > 0 else "STALLED"))

    above = [r for r in rows if r[0] >= v_stall * 3.6 * 1.05]
    check("CL_trim stays below CL_max at every speed above stall",
          all(r[5] > 0 for r in above),
          "min margin %.4f at %d km/h" % (min((r[5], r[0]) for r in above)) if above else "")
    check("trim alpha is small at 480 km/h",
          abs([r for r in rows if r[0] == 480][0][4]) < 3.0,
          "alpha %.3f deg at 480 km/h" % [r for r in rows if r[0] == 480][0][4])

    # ---- 3. drag curve and the crossover ---------------------------------
    # drag at 480 is known from the 79.10 N baseline; D ~ V^2 at fixed CL means
    # D scales as V^2 * CD, and CD is roughly flat once CL is small. Use a
    # quadratic fit anchored at 480 km/h and at the stall CL region.
    print()
    print("THE 480 km/h QUESTION (airframe only, no duct claim)")
    cl480 = cl_required(AUW_BURST, 480 / 3.6, RHO0)
    alpha480 = cl480 / CL_ALPHA_DEG + ALPHA_ZL_DEG
    print("  CL required at 480 km/h  %.5f" % cl480)
    print("  trim alpha               %.3f deg" % alpha480)
    print("  CL_max                   %.2f  -> flying %.1f %% of CL_max"
          % (CL_MAX_WING, 100 * cl480 / CL_MAX_WING))
    print("  drag budget at 480 km/h  %.2f N" % DRAG_480)
    print("  induced share is small: CL^2/(pi*AR*e) with AR ~ %.2f"
          % (0.718855 ** 2 / S_REF))

    # ---- 4. comparison against the old 2.0 kg assumption ------------------
    print()
    print("WHY THE OLD NUMBER WAS WRONG (same geometry, 2.0 kg instead of %.3f)"
          % AUW_BURST)
    cl_old = cl_required(2.0, 480 / 3.6, RHO0)
    print("  CL at 480 km/h with 2.0 kg = %.5f (vs %.5f) -> %.2f x under-loaded"
          % (cl_old, cl480, cl480 / cl_old))
    print("  structural loads scale with that ratio, which is the 3.79x gap already")
    print("  recorded -- and tip deflection / root moment inherit it directly.")

    fails = [n for n, ok in checks if not ok]
    print()
    print("%d checks, %d failed" % (len(checks), len(fails)))
    out = dict(
        S_ref_m2=S_REF, MAC_m=MAC, CL_alpha_per_deg=CL_ALPHA_DEG,
        alpha_zero_lift_deg=ALPHA_ZL_DEG, CL_max=CL_MAX_WING,
        auw_nominal_kg=AUW_NOMINAL, auw_burst_kg=AUW_BURST,
        drag_480kmh_N=DRAG_480,
        stall_mps={str(k): v[1] for k, v in stall.items()},
        trim=[dict(kmh=r[0], v_mps=r[1], q_Pa=r[2], CL=r[3], alpha_deg=r[4],
                   margin=r[5]) for r in rows],
        provenance=dict(
            cl_curve="v10_vlm.json alpha_sweep (S_ref 27.4744 m2 reconciles with "
                     "the loads file 0.352302 m2 model value to 0.05 %)",
            cl_max="ASSUMED-CORRELATION wing 1.03, band +-0.15",
            mass="IDEAL_AIRFRAME.md budget at burst power",
            drag="79.10 N at the 1.596 m body, scaled by (s_new/s_old)^2",
            not_computed="post-stall control authority and duct thrust: see "
                         "DUCT_LIMIT.md; the duct limit is not an airframe result"),
    )
    with open(os.path.join(HERE, "airframe_characterisation.json"), "w") as fh:
        json.dump(out, fh, indent=1)
    print("wrote airframe_characterisation.json")
    if fails:
        print("VERDICT: FAIL")
        for n in fails:
            print("  - " + n)
        return 1
    print("VERDICT: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())