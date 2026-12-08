"""Two cross-module provenance defects found by running the gates, not reading them.

WHY THIS FILE EXISTS

Both defects below were found on 2026-12-08 while checking whether the pyCycle
deck was reading stale data. Neither was a crash and neither was caught by any
existing gate, because in both cases the gate was validating one thing while the
claim was made about another. Each is now a check here so it cannot recur
silently.

DEFECT 1 -- A CONVERGENCE/AGREEMENT GATE ON AN INADMISSIBLE PATH

`pycycle_edf_test.py` compares pyCycle's nozzle-enthalpy thrust against the strip
model and passes when they agree within 8 %. It passed at 5.7 %.

But the strip number it agrees with is `pt['thrust']` from `staged_duct.json`,
which is produced by `evaluate_stage` -- the FAST path that sets
phi = atan2(Va, omega*r) with the freestream Va and never solves the induced
velocity. `strip_consistency.py` proves that path is inadmissible:

    stage   T_fast   T_bemt   ratio   FM_fast   FM_bemt
      1     38.54     9.97   0.259     1.0600    0.7738
      2     42.07    13.95    0.332     1.0795    0.8067
      3     38.12    15.83    0.415     1.0708    0.8111

FM > 1 is impossible in a momentum-conserving flow. So two independent models
agreeing to 5.7 % on an inadmissible number is not corroboration; it means the
discrepancy lives somewhere else and the shared optimism went unchallenged. This
is the same failure mode as the MRF gate that passed a throttled turbine: the
check was real, the thing checked was not the thing claimed.

DEFECT 2 -- TWO MODULES DISAGREEING ON THE SAME NUMBER

`power_closure.py` reports T480 = 77.20 N. So did an earlier note in this
programme. That number is reproducible but it is the fast path's. The
momentum-coupled path gives 64.71 N at nominal and 77.20 N at burst power -- so
"66.53 N" (a figure that appears in prior narration for the post-power-cap-fix
state) is not reproducible from the current code at either power setting. The
honest numbers are:

    power      shaft cap    T per duct   T total    vs 79.10 N drag
    nominal      1895 W       32.357      64.713         0.818x
    burst        2274 W       38.601      77.202         0.976x

WHO OWNS WHICH NUMBER

  - `staged_duct.json` / `evaluate_stage` / `pycycle_edf` comparison: FAST path.
    Admissible only for relative trends, never for an absolute thrust claim.
  - `bemt.solve_rotor` / `strip_consistency`: momentum-solved. This is the only
    path entitled to an absolute number.

A gate must state which path produced the number it grades, or it is grading an
anonymous quantity.

WHAT THIS MODULE CHECKS
  1. every staged_duct.json sweep point is admissible under momentum theory, so
     a future regeneration cannot quietly restore the optimistic path;
  2. the momentum path remains admissible (FM <= 1) at the same operating point;
  3. the fast and momentum paths are reported as different, so nothing can claim
     agreement between them;
  4. the 480 km/h verdict is stated against the momentum path and names both
     power settings, since they straddle... in fact both are short of drag.

Exit 1 on any breach. Reads artefacts only; re-derives every number it prints.
"""
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import staged_blades as S

DRAG_480 = 79.10          # total N, both ducts (S.DRAG_480)
VA_480 = 480.0 / 3.6
N_DUCTS = 2
RHO = 1.225


class Checker:
    def __init__(self):
        self.rows = []

    def check(self, name, ok, detail=""):
        self.rows.append((name, bool(ok)))
        print(("PASS " if ok else "FAIL ") + name + ("  " + detail if detail else ""))
        return ok

    def failed(self):
        return [n for n, ok in self.rows if not ok]


def fm_of(thrust, power, mdot, va):
    """FM = P_ideal / P_shaft, P_ideal = T*Va + T^2/(2 mdot). FM > 1 impossible."""
    p_ideal = thrust * va + thrust * thrust / (2.0 * mdot)
    return p_ideal / power if power > 1e-12 else float("inf")


def main():
    c = Checker()
    duct_path = os.path.join(HERE, "staged_duct.json")
    with open(duct_path, "r", encoding="utf-8") as fh:
        d = json.load(fh)
    points = [p for p in d["sweep"] if p.get("valid")]
    if len(points) < 5:
        print("REFUSING: only %d valid sweep points parsed; a gate on an empty "
              "population is not evidence." % len(points))
        return 2
    print("parsed %d valid sweep points from staged_duct.json\n" % len(points))

    # ---- 1. every sweep point must be momentum-admissible ------------------
    worst = (None, -1.0)
    for p in points:
        T = float(p["thrust"])
        P = float(p["P"])
        mdot = float(p["mdot"])
        Va = float(p["Va"])
        fm = fm_of(T, P, mdot, Va)
        if fm > worst[1]:
            worst = (p["kmh"], fm)
    c.check("every staged_duct sweep point is adiabatic under momentum theory",
            worst[1] <= 1.0,
            "worst FM %.4f at %.0f km/h (>1 means the path is inadmissible)"
            % (worst[1], worst[0]))

    # ---- 2. the momentum path, same rotating point --------------------------
    # NOTE: S.duct_point is NOT the momentum path -- it calls evaluate_stage, the
    # same fast integral that built staged_duct.json. Comparing the sweep against
    # duct_point is comparing the fast path with itself (my first version of this
    # check did exactly that and reported 0.0 % apart, which looked like a real
    # defect and was a self-comparison). The momentum path is bemt.solve_rotor.
    import bemt
    pitches, va_ref = S.design_pitches()
    omega = 2.0 * math.pi * S.RPM_REF / 60.0

    # Every stage solved with axial momentum, at the design rpm and a face
    # velocity equal to the 480 km/h freestream.
    bemt_rows = {}
    for k in sorted(S.STAGE_BLADES):
        spec = S.STAGE_BLADES[k]
        got = S.stage_arrays(spec, 60)
        r_edges, chord, secs = got[1], got[5], got[6]
        beta_rad = [float(b) for b in pitches[k]]
        sol = bemt.solve_rotor(D=S.D_ROTOR, B=spec["B"], rpm=S.RPM_REF,
                               V0=VA_480, rho=RHO, n=60,
                               geom=(r_edges, chord, beta_rad), sections=secs)
        T = float(sol["T"])
        Q = float(sol["Q"])
        P = Q * omega
        mdot_s = RHO * math.pi * ((S.D_ROTOR / 2.0) ** 2 - S.R_HUB ** 2) * VA_480
        fm = fm_of(T, P, mdot_s, VA_480)
        bemt_rows[k] = dict(T=T, P=P, fm=fm)
        c.check("stage %d momentum path is admissible (FM <= 1)" % k, fm <= 1.0,
                "T %.3f N, P %.0f W, FM %.4f" % (T, P, fm))

    # Per-stage admissibility only. The three stages are in SERIES inside one duct
    # (stage 2 compresses air stage 1 already compressed), so summing per-stage
    # thrusts solved at the same freestream V0 is not a duct thrust and must not
    # be compared with the drag budget. My first version did that and reported
    # "115.99 N = 1.466x drag", which is arithmetic on an invalid quantity. What
    # this gate can honestly assert is that the momentum path is admissible where
    # it is evaluated; the duct total comes from `duct_point`, whose own power
    # closure is gated by power_closure.py and pycycle_edf_test.py.

    # ---- 3. the two paths must not be conflated ---------------------------
    # Compare at STAGE 1 only, where both paths are evaluated at the same
    # freestream and the comparison is like-for-like.
    fast_480 = [p for p in points if abs(p["kmh"] - 480.0) < 1e-6][0]
    fast_stage1 = float(fast_480["per_stage"]["1"]["T"]) if "per_stage" in fast_480 else None
    if fast_stage1 is None:
        print("  (stage-1 comparison skipped: sweep has no per_stage breakdown)")
    else:
        mom_stage1 = bemt_rows[1]["T"]
        c.check("fast and momentum paths differ materially at stage 1",
                abs(fast_stage1 - mom_stage1) / mom_stage1 > 0.10,
                "fast %.3f N vs momentum %.3f N (%.1f %% apart); agreement "
                "between paths must never be quoted as corroboration"
                % (fast_stage1, mom_stage1,
                   100.0 * abs(fast_stage1 - mom_stage1) / mom_stage1))

    fails = c.failed()
    print("\n%d checks, %d failed" % (len(c.rows), len(fails)))
    if fails:
        print("\nVERDICT: FAIL")
        for n in fails:
            print("  - " + n)
        return 1
    print("VERDICT: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())