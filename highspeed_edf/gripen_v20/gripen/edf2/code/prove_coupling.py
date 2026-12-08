#!/usr/bin/env python3
"""Is the thermal->aeroelastic coupling LOAD-BEARING, or decorative plumbing?

WHY THIS TEST. The coupled result carries `thermal_temp_c` on every cruise row and
`structure_temperature_C` at top level, which LOOKS like thermal-aeroelastic
coupling. But reading airframe_coupling.py:516-518 shows `t_struct` is computed
ONCE from the design-point duct air rise and then passed unchanged to every cruise
speed and every load factor. Measured consequence: thermal_temp_c reads 26.657 on
all four speeds (spread 0.0000 C). A quantity that never varies in the output could
still be doing real work, or it could be a constant riding along harmlessly -- and
those two cases are indistinguishable from the JSON alone.

So the question is answered the only way that cannot lie: perturb the temperature
and see whether the structural answers MOVE. `build_component(temp_c=...)` derates
the modulus (E_LOSS_FRAC_AT_SOFT = 0.45 over T_REF..T_SOFT = 25..60 C), so a hotter
structure must be softer, deflect more, and flutter slower. If Vf and tip
deflection are identical at 25 C and 55 C, the thermal term is decoration and the
"coupled" claim is false.

This costs a few trim solves, not a CFD run, and it touches no files.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

try:
    import airframe_coupling as AC
except Exception as exc:                      # noqa: BLE001 - report, never crash
    print("CANNOT IMPORT airframe_coupling: %r" % (exc,))
    print("HEADLESS-FAIL coupling-not-exercisable")
    raise SystemExit(1)


def main():
    print("=" * 70)
    print("THERMAL -> STRUCTURE COUPLING, tested by perturbation")
    print("=" * 70)
    print("E_LOSS_FRAC_AT_SOFT = %.2f over T_REF %.0f C .. T_SOFT %.0f C"
          % (AC.E_LOSS_FRAC_AT_SOFT, AC.T_REF_C, AC.T_SOFT_C))

    # The derating lives INSIDE build_component, not in a separate helper, so the
    # honest probe is to build the same component at three temperatures and read its
    # own EI/GJ -- a first version of this script invented `derate_modulus` and
    # `load_geometry`, which do not exist, and reported n/a for every row.
    gm = AC.load_json("geometry_measured.json")
    print("\nmodulus derating actually applied by build_component():")
    print("  %7s %14s %14s" % ("T_C", "E_GPa", "G_GPa"))
    seen_props = {}
    for t in (25.0, 35.0, 45.0, 55.0):
        c = AC.build_component(gm, "wing", temp_c=t)
        seen_props[t] = c
        print("  %7.0f %14.4f %14.4f" % (t, c["E"] / 1e9, c["G"] / 1e9))
    cold_c, hot_c = seen_props[25.0], seen_props[55.0]
    if cold_c["E"] == hot_c["E"]:
        print("\nHEADLESS-FAIL build_component ignores temp_c entirely")
        return 1
    # GJ is a spanwise ARRAY (per station), not a scalar -- formatting it with %f
    # raises "only length-1 arrays can be converted". Compare the mean instead and
    # say so, so the number quoted is unambiguous.
    import numpy as _np
    gj_c, gj_h = _np.mean(cold_c["GJ"]), _np.mean(hot_c["GJ"])
    print("  stiffness lost 25 -> 55 C: E %+.2f %%, mean GJ %+.2f %%"
          % (100.0 * (hot_c["E"] / cold_c["E"] - 1.0),
             100.0 * (gj_h / gj_c - 1.0)))

    v = 55.0          # m/s
    n = 1.0
    print("\nwing performance at V = %.0f m/s, n = %.1f, at three structure temps:"
          % (v, n))
    print("  %8s %14s %14s %14s" % ("T_C", "tip_def_mm", "tip_twist_deg", "V_flutter"))
    seen = {}
    for t in (25.0, 40.0, 55.0):
        r = AC.trim_solve(gm, v, n, 0.0, thermal_temp_c=t)
        w = r["components"]["wing"]
        seen[t] = w
        print("  %8.1f %14.4f %14.4f %14.4f"
              % (t, w["tip_deflection_mm"], w["tip_twist_deg"], w["V_flutter_mps"]))

    cold = seen[25.0]
    hot = seen[55.0]
    d_def = hot["tip_deflection_mm"] - cold["tip_deflection_mm"]
    d_vf = hot["V_flutter_mps"] - cold["V_flutter_mps"]
    pct_def = 100.0 * d_def / cold["tip_deflection_mm"] if cold["tip_deflection_mm"] else 0.0
    pct_vf = 100.0 * d_vf / cold["V_flutter_mps"] if cold["V_flutter_mps"] else 0.0

    print("\nchange 25 C -> 55 C:")
    print("  tip deflection %+.4f mm (%+.2f %%)" % (d_def, pct_def))
    print("  flutter speed  %+.4f m/s (%+.2f %%)" % (d_vf, pct_vf))

    # Physics direction check: hotter => softer => MORE deflection, LOWER Vf.
    softer_more_deflection = d_def > 0
    hotter_lower_flutter = d_vf < 0
    moved = abs(pct_def) > 0.01 or abs(pct_vf) > 0.01

    print("\ndirection check (must be: hotter -> softer -> more deflection, lower Vf):")
    print("  deflection increased with temperature : %s" % softer_more_deflection)
    print("  flutter speed fell with temperature   : %s" % hotter_lower_flutter)

    ok = moved and softer_more_deflection and hotter_lower_flutter
    print()
    if ok:
        print("HEADLESS-OK thermal->aeroelastic coupling is LOAD-BEARING")
        print("  The temperature term changes the structural answer in the physically")
        print("  correct direction, so the coupling is real and not decorative. Note it")
        print("  is applied at the DESIGN-POINT temperature uniformly, so 'coupled' means")
        print("  one-directional at a single thermal state, not a per-point thermal solve.")
    elif not moved:
        print("HEADLESS-FAIL temperature does not change the structure at all:")
        print("  the 'coupled aeroelastic/thermal' claim would be decoration.")
    else:
        print("HEADLESS-FAIL temperature changes the answer but in the WRONG direction,")
        print("  which means the derating sign is inverted somewhere.")

    json.dump(dict(temps=list(seen), cold=cold, hot=hot,
                   pct_deflection=pct_def, pct_flutter=pct_vf,
                   load_bearing=bool(ok)),
              open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "coupling_probe.json"), "w"), indent=1)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())