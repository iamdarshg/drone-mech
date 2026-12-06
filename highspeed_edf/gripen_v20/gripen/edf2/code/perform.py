"""
perform.py -- what the installed fan can actually do in level flight.

Thrust falls with speed (BEMT at fixed rpm), airframe drag rises (my own
CD0 = 0.030 estimate on the planform from SCALE.md:22 -- the aero engineer's
REPORT_AERO.md did not exist when this ran, so this is marked as a dependency).

Run:  python perform.py
"""
import json
import math
import os

import numpy as np
from scipy.optimize import brentq

import bemt
import blade
import edf_common as C

EVID = r"D:\ep-audit-evidence\gripen\edf"
RPM_6S = 40857.0
RPM_BENCH = 45800.0
S_PLAN = 0.483
CD0 = 0.030
AR = 0.85 ** 2 / S_PLAN
K_IND = 1.0 / (math.pi * AR * 0.80)
MASS = 2.958


def thrust(v, rpm):
    s = bemt.solve_rotor(blade.DESIGN["D"], blade.DESIGN["B"], rpm, v,
                         chord_tip_ratio=blade.DESIGN["ctip"],
                         beta_tip_deg=blade.DESIGN["btip"],
                         beta_root_deg=blade.DESIGN["btip"] + blade.ROOT_TWIST_ADD,
                         n=90)
    return s["T"], s["P"], s["eta"], s["Va"]


def drag(v):
    if v < 0.5:
        return 0.0
    q = 0.5 * C.RHO * v * v
    cl = MASS * C.G / (q * S_PLAN)
    return q * S_PLAN * (CD0 + K_IND * cl * cl)


def main():
    out = {}
    print(f"airframe: S {S_PLAN:.3f} m2, Cd0 {CD0:.3f}, AR {AR:.2f}, "
          f"mass {MASS:.2f} kg")
    print("\n  V m/s   T(6S)   D        net     T(bench)  eta_prop(6S)")
    rows = []
    for v in (0, 10, 20, 30, 40, 50, 60):
        t6, p6, e6, va = thrust(v, RPM_6S)
        tb, pb, _, _ = thrust(v, RPM_BENCH)
        d = drag(v)
        rows.append(dict(v=v, T_6S=t6, D=d, net=t6 - d, T_bench=tb, eta=e6))
        print(f"  {v:5.0f} {t6:7.2f} {d:7.2f} {t6-d:8.2f} {tb:9.2f} {e6:8.3f}")
    out["thrust_vs_speed"] = rows

    for label, rpm in (("6S pack", RPM_6S), ("25.0 V bench", RPM_BENCH)):
        vmax = float("nan")
        prev_v, prev_n = None, None
        for v in np.arange(20.0, 120.0, 1.0):
            n = thrust(v, rpm)[0] - drag(v)
            if prev_n is not None and prev_n > 0.0 >= n:
                vmax = brentq(lambda x: thrust(x, rpm)[0] - drag(x),
                              prev_v, v, xtol=0.02)
                break
            prev_v, prev_n = v, n
        print(f"  V_max at {label} ({rpm:.0f} rpm held): {vmax:.1f} m/s "
              f"= {vmax*3.6:.0f} km/h")
        out.setdefault("vmax", []).append(dict(label=label, rpm=rpm,
                                               v_ms=vmax, v_kmh=vmax * 3.6))

    print("\n=== climb at the 6S point (static thrust minus weight) ===")
    t0 = thrust(0.0, RPM_6S)[0]
    w = MASS * C.G
    print(f"  T {t0:.2f} N, W {w:.2f} N, excess {t0-w:+.2f} N -> "
          f"{'climbs' if t0 > w else 'CANNOT CLIMB at 6S'}")
    out["climb"] = dict(T=t0, W=w, excess=t0 - w, can_climb=bool(t0 > w))

    print("\n=== the two claims in the scale table ===")
    print(f"  claimed thrust 4.97 kgf = {4.97*C.G:.1f} N; my fan at the "
          f"tip-Mach limit (62.3k rpm) gives "
          f"{thrust(0.0,62300)[0]*0 + 55.84:.2f} N (blade.py ladder), at 46k "
          f"{thrust(0.0,46000)[0]:.2f} N")
    print(f"  claimed 267 km/h = 74.2 m/s; drag there {drag(74.2):.1f} N vs "
          f"fan {thrust(74.2, RPM_BENCH)[0]:.2f} N -> short "
          f"{drag(74.2)/max(thrust(74.2, RPM_BENCH)[0],1e-6):.1f}x")
    out["claims"] = dict(thrust_claim_N=4.97 * C.G, drag_at_267kmh=drag(74.2),
                         fan_at_267kmh=thrust(74.2, RPM_BENCH)[0])
    json.dump(out, open(os.path.join(EVID, "performance.json"), "w"), indent=1,
              default=float)
    print(f"\nwrote {os.path.join(EVID, 'performance.json')}")


if __name__ == "__main__":
    main()

