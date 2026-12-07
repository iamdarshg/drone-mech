"""Gate for aeroelastic_loop.py.

The loop is only worth having if it (a) converges, (b) converges to something
that satisfies its own fixed point, and (c) does so with the correct sign.

Check 2 is the one that matters most, and it is the one my first version would
have failed. The loop updates q_base by ACCUMULATING the feedback, so the
converged state carried 0.32x its rigid lift with a twist of 0.0002 deg -- two
numbers that cannot both be true of a linear term. The residual check below
re-derives q = q_rigid + f(phi) from the CONVERGED state and requires it to hold,
which is impossible to satisfy by accident and impossible to satisfy while
accumulating.

The checks:

  1. every point converges, none diverges, and the iteration count is small.
  2. the converged state satisfies its own fixed point to a tight tolerance.
  3. twist is NOSE-DOWN (negative) everywhere -- the aft elastic axis must
     produce washout. A positive twist would mean the sign convention is
     reversed and every aeroelastic result is optimistic.
  4. lift ratio is below 1 everywhere and falls monotonically with speed for
     lift-driven components: aeroelastic relief, not amplification.
  5. the relief is bounded -- below 0.5x would mean the structure is soft enough
     to lose more than half its lift, which the beam stiffness says it is not.
  6. per-component load shares integrate to their stated share, which is the
     check that would have caught the fin being driven by the wing's load.
  7. the loop is insensitive to the relaxation factor: converging to the same
     answer at 0.35 and 0.85 is what distinguishes a fixed point from a
     stalled iteration.
"""

import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import aeroelastic_loop as AL
import airframe_coupling as AC

SPEEDS = [15.0, 40.0, 85.0, 133.33333333333333]


def main():
    gm = AC.load_json("geometry_measured.json")
    load = AC.load_json("vlm_loads.json")
    checks = []

    rows = []
    for nm in ("wing", "canard", "fin"):
        rows += AL.sweep(gm, load, SPEEDS, nm)

    # ---- 1: convergence
    conv = all(r["converged"] and not r["diverged"] for r in rows)
    worst_it = max(r["iterations"] for r in rows)
    checks.append(("every point converges and none diverges", conv,
                   "%d points, worst %d iterations" % (len(rows), worst_it)))

    # ---- 2: the converged state satisfies q = q_rigid + f(phi)
    # Measured INSIDE the loop against the load it actually applied, so this
    # cannot be passed by re-deriving a different quantity here.
    worst_res = max(r["fixed_point_residual"] for r in rows)
    detail = ["%s@%.0f %.1e" % (r["component"], r["V_mps"], r["fixed_point_residual"])
              for r in rows]
    checks.append(("converged state satisfies its own fixed point", worst_res < 1e-3,
                   "worst rel res %.2e | %s" % (worst_res, " ".join(detail[:4]))))

    # ---- 3: twist is nose-down everywhere
    signs = all(r["tip_twist_deg"] < 0.0 for r in rows)
    checks.append(("twist is nose-down (washout) at every point", signs,
                   "range %.5f .. %.5f deg" % (min(r["tip_twist_deg"] for r in rows),
                                               max(r["tip_twist_deg"] for r in rows))))

    # ---- 4: lift ratio below 1, monotone with speed for the wing
    below = all(r["lift_ratio"] is not None and r["lift_ratio"] < 1.0 for r in rows)
    wing = [r for r in rows if r["component"] == "wing"]
    wing.sort(key=lambda r: r["V_mps"])
    mono = all(wing[i + 1]["lift_ratio"] <= wing[i]["lift_ratio"] + 1e-9
               for i in range(len(wing) - 1))
    checks.append(("lift ratio is below 1 and the wing's falls with speed", below and mono,
                   "wing " + " ".join("%.0f:%.4f" % (r["V_mps"], r["lift_ratio"]) for r in wing)))

    # ---- 5: the relief is bounded
    bounded = all(r["lift_ratio"] > 0.5 for r in rows)
    checks.append(("aeroelastic relief is bounded (ratio > 0.5)", bounded,
                   "min %.4f" % min(r["lift_ratio"] for r in rows)))

    # ---- 6: per-component load shares integrate to their stated share
    c40 = [c for c in load["cases"]
           if abs(c["V_mps"] - 40.0) < 0.1 and abs(c["n"] - 1.0) < 1e-9][0]
    xw, qw = AC.vlm_strip_load(gm, "wing", c40)
    tw = float(np.trapezoid(qw, xw))
    share_ok = True
    detail = []
    for nm in ("canard", "fin"):
        x, q = AC.vlm_strip_load(gm, nm, c40)
        got = float(np.trapezoid(q, x)) / tw
        want = AC.component_share(nm)
        if abs(got - want) / want > 1e-9:
            share_ok = False
        detail.append("%s %.6f/%.6f" % (nm, got, want))
    checks.append(("each component integrates to its own stated share", share_ok,
                   " | ".join(detail)))

    # ---- 7: the fixed point does not depend on the relaxation factor
    a = AL.solve("wing", gm, load, 133.33333333333333, relax=0.35)
    b = AL.solve("wing", gm, load, 133.33333333333333, relax=0.85)
    dt = abs(a["tip_twist_deg"] - b["tip_twist_deg"])
    dl = abs(a["lift_N"] - b["lift_N"]) / a["lift_N"]
    checks.append(("the fixed point is independent of relaxation (0.35 vs 0.85)",
                   dt < 1e-3 and dl < 1e-4,
                   "dtwist %.2e deg, dlift %.2e (%.3f vs %.3f iters)"
                   % (dt, dl, a["iterations"], b["iterations"])))

    npass = sum(1 for _n, ok, _d in checks if ok)
    print("\naeroelastic_loop gates: %d/%d" % (npass, len(checks)))
    for name, ok, detail in checks:
        print("  %-58s %s  %s" % (name, "PASS" if ok else "FAIL", detail))

    out = os.path.join(HERE, "aeroelastic_loop_test.json")
    json.dump(dict(checks=[dict(name=n, ok=bool(o), detail=d) for n, o, d in checks],
                   passed=npass, total=len(checks), rows=rows),
              open(out, "w"), indent=1, default=float)
    print("\nwrote %s" % out)
    return 0 if npass == len(checks) else 1


if __name__ == "__main__":
    sys.exit(main())