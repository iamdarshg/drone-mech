"""Gate for airframe_coupling.py.

The coupling is only trustworthy if it reduces to the reference flutter table
when its coupling terms are switched off. At the reference temperature and with
no derating, every component must reproduce struct/summary.json; any
disagreement means the coupling changed the baseline rather than extending it.

That is check 1, and it is the load-bearing one. It is deliberately run through
trim_solve -- the shipped path -- rather than through a re-derivation, because a
gate that re-implements the thing it is checking can pass while the shipped code
is broken.

The rest check that the couplings do something and that their direction is
physical:

  2. Heating must LOWER flutter speed. If temperature raised it, the sign of the
     derating is wrong and every margin downstream is optimistic.
  3. Heating must not lower it to nothing -- a 45 % modulus loss cannot halve
     the speed, so the effect is bounded and is reported as a band.
  4. Load factor must scale the wing root moment linearly, and 9 g must be about
     9x 1 g. The VLM case carries its own load factor, so this also proves the
     double count is gone: it read 52x while applied_load multiplied by n_load
     on top of a case that already had n baked in.
  5. The FE reaction must agree with an independent statics integration.
  6. The strip table must sum to the aircraft weight. That is the check that
     would have caught using a per-strip force as a per-unit-span load, which
     under-loaded the beam 10x and looked like a very stiff wing.
  7. Thrust margin must be negative at 480 km/h, since the independent closure
     said 77.20 N against 79.10 N of drag. If the coupling reports a positive
     margin there it disagrees with the closure it calls.
  8. Thermal steady states above twice their limit must be withheld, not
     printed. This is the pack node, which cannot shed 2.4 kW at all.
"""

import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import airframe_coupling as AC
import beam_model as B
import closure_momentum as CM
import staged_blades as S

REF_FLUTTER = {"wing": 192.63819255541097, "canard": 393.0893684497256,
               "fin": 147.4237782319108}
REF_DIV = {"wing": 360.7845083972782, "canard": 670.0432379673637,
           "fin": 266.9072999162781}

V480 = 480.0 / 3.6


def flutter_at(gm, temp_c):
    """V_flutter per component from the shipped coupling at one temperature."""
    r = AC.trim_solve(gm, V480, 1.0, 80.0, thermal_temp_c=temp_c)
    return {nm: r["components"][nm]["V_flutter_mps"] for nm in REF_FLUTTER}


def main():
    gm = AC.load_json("geometry_measured.json")
    # Honour the same selector the coupling uses, so this gate can be run on
    # either basis: the shipped 2.0 kg file or the 7.003 kg AUW rebuild.
    load = AC.load_json(os.environ.get("GRIPEN_LOADS", "vlm_loads.json"))
    checks = []

    # ---- 1: the shipped path reduces to the reference table at T_REF
    r25 = AC.trim_solve(gm, V480, 1.0, 80.0, thermal_temp_c=AC.T_REF_C)
    worst = 0.0
    detail = []
    for nm in ("wing", "canard", "fin"):
        got = r25["components"][nm]
        d_f = abs(got["V_flutter_mps"] - REF_FLUTTER[nm]) / REF_FLUTTER[nm]
        d_d = abs(got["V_divergence_mps"] - REF_DIV[nm]) / REF_DIV[nm]
        worst = max(worst, d_f, d_d)
        detail.append("%s Vf %.3f/%.3f Vd %.2f/%.2f"
                      % (nm, got["V_flutter_mps"], REF_FLUTTER[nm],
                         got["V_divergence_mps"], REF_DIV[nm]))
    checks.append(("at T_REF the coupling reduces to the reference table",
                   worst < 1e-6, "worst rel err %.2e | %s" % (worst, " | ".join(detail))))

    # ---- 2-3: heating lowers flutter, by a bounded amount
    vf_cold = flutter_at(gm, AC.T_REF_C)
    vf_hot = flutter_at(gm, AC.T_SOFT_C)
    lowers = all(vf_hot[nm] is not None and vf_hot[nm] < vf_cold[nm] for nm in vf_cold)
    checks.append(("heating at 60 C lowers flutter on every component", lowers,
                   " ".join("%s %.1f->%.1f" % (nm, vf_cold[nm], vf_hot[nm]) for nm in vf_cold)))
    bounded = all(0.5 < vf_hot[nm] / vf_cold[nm] < 1.0 for nm in vf_cold)
    checks.append(("the thermal flutter loss is bounded (0.5x, 1.0x)", bounded,
                   " ".join("%s %.3f" % (nm, vf_hot[nm] / vf_cold[nm]) for nm in vf_cold)))

    # ---- 4-5: load factor linearity, and FE against independent statics
    #
    # These two checks used to build their own n=9 load by rescaling the n=1 VLM
    # strips, and so did NOT test the shipping path: `trim_solve` picks the VLM
    # case whose own n is closest to the requested one, which at n=9 is the n=6
    # case, and that case carries 4.7 % more load at the root than a rescaled
    # n=1 case does. The gate read 11.505 N.m while `trim_solve` returned
    # 11.120 N.m -- two answers for "the 9 g case", 3.5 % apart, and the gate
    # was checking the one nobody ships. They now integrate the span load that
    # `trim_solve` actually used, which `COMPONENTS` entries carry.
    mom = {}
    for n in (1.0, 9.0):
        r = AC.trim_solve(gm, 134.0, n, 0.0, thermal_temp_c=AC.T_REF_C)
        wing = r["components"]["wing"]
        st, _v = B.statics_MV(np.array(wing["stations_m"]),
                              np.array(wing["span_load_N_per_m"]))
        mom[n] = dict(fe=wing["root_bending_moment_Nm"], statics=abs(st[0]),
                      case=wing["vlm_case"])
    ratio = mom[9.0]["fe"] / mom[1.0]["fe"]
    # Not exactly 9: the n=6 VLM case is not a scaled n=1 case, and the
    # difference is real, so the band is stated rather than an equality faked.
    checks.append(("9 g root moment is 8-10x the 1 g value", 8.0 < ratio < 10.0,
                   "ratio %.3f (1g %.3f N.m at VLM n=%.0f, 9g %.3f N.m at VLM n=%.0f)"
                   % (ratio, mom[1.0]["fe"], mom[1.0]["case"]["n"],
                      mom[9.0]["fe"], mom[9.0]["case"]["n"])))
    agree = abs(mom[9.0]["fe"] - mom[9.0]["statics"]) / mom[9.0]["statics"]
    checks.append(("FE reaction agrees with independent statics to 5%", agree < 0.05,
                   "FE %.3f vs statics %.3f N.m (rel %.2e)"
                   % (mom[9.0]["fe"], mom[9.0]["statics"], agree)))

    # ---- 6: the strip table sums to the weight (the units check)
    c40 = [c for c in load["cases"]
           if abs(c["V_mps"] - 40.0) < 0.1 and abs(c["n"] - 1.0) < 1e-9][0]
    tot = sum(s["lift_N_model"] for s in c40["strips"])
    w = load["W_N"] * c40["n"]
    checks.append(("VLM strips sum to the aircraft weight", abs(tot - w) / w < 1e-6,
                   "sum %.4f N vs W %.4f N" % (tot, w)))

    # ---- 6b: the same table at 9x must sum to 9W (proves n is inside the case)
    c40n = [c for c in load["cases"]
            if abs(c["V_mps"] - 40.0) < 0.1 and abs(c["n"] - 9.0) < 1e-9]
    if c40n:
        tot9 = sum(s["lift_N_model"] for s in c40n[0]["strips"])
        checks.append(("the 9 g case sums to 9W, so n is already inside it",
                       abs(tot9 - 9.0 * load["W_N"]) / (9.0 * load["W_N"]) < 1e-6,
                       "sum %.4f N vs 9W %.4f N" % (tot9, 9.0 * load["W_N"])))

    # ---- 7: thrust margin is negative at the design speed
    pitches = S.design_pitches()[0]
    cl = CM.close(V480, pitches)
    r = AC.trim_solve(gm, V480, 1.0, 0.0, thermal_temp_c=AC.T_REF_C, duct_closure=cl)
    # The available thrust here comes from the FAST blade-element path, which
    # mrf_result_gate.py shows is 4.00x optimistic at the 480 km/h design point
    # (37.41 N vs 9.36 N on the momentum path). So this number is an UPPER BOUND,
    # and the check is stated that way: even with an optimistic thrust the margin
    # is negative, which makes the negative verdict robust rather than fragile.
    checks.append(("480 km/h thrust margin is negative even on the optimistic path",
                   r["thrust_margin_N"] < 0,
                   "margin %.3f N (thrust %.2f UPPER BOUND, drag %.2f)"
                   % (r["thrust_margin_N"], r["thrust_available_N"], r["drag_N"])))

    # ---- 8: an unsurvivable steady state is withheld
    import thermal_network as TN
    bad = dict(winding=1e4, stator=1e4, esc=1e4, pack=1e4)
    surv = TN.survivable(bad)
    checks.append(("steady states above 2x limit are refused", not any(surv.values()),
                   "survivable %s" % surv))

    npass = sum(1 for _n, ok, _d in checks if ok)
    print("airframe_coupling gates: %d/%d" % (npass, len(checks)))
    for name, ok, detail in checks:
        print("  %-62s %s  %s" % (name, "PASS" if ok else "FAIL", detail))

    out = os.path.join(HERE, "airframe_coupling_test.json")
    json.dump(dict(checks=[dict(name=n, ok=bool(o), detail=d) for n, o, d in checks],
                   passed=npass, total=len(checks),
                   flutter_cold=vf_cold, flutter_hot=vf_hot,
                   root_moment=mom), open(out, "w"), indent=1, default=float)
    print("\nwrote %s" % out)
    return 0 if npass == len(checks) else 1


if __name__ == "__main__":
    sys.exit(main())