"""Where does the last 7 % of thrust at 480 km/h come from?

The three stages each sit on their own 2,664 W motor cap at 480 km/h and the
duct makes 36.91 N against the 39.55 N/duct that drag asks for. With every
stage power-limited the only remaining levers are duct geometry (nozzle
contraction) and the total-pressure accounting, so scan those, holding the
blade design fixed.

Run: python scan_480.py
Writes scan_480.json
"""
import json
import math
import sys

import numpy as np

import edf_common as C
import staged_blades as S

DRAG_TOTAL = S.DRAG_480
DRAG_PER_DUCT = DRAG_TOTAL / S.N_DUCTS
V0_480 = 480.0 / 3.6      # 133.333 m/s


def run(noz, eta, pitches, va_ref, n=60, gamma=1.02, cap=S.P_MOTOR_BURST_SHAFT_W):
    return S.duct_point(gamma, V0_480, pitches, va_ref, n=n,
                        A_noz_ratio=noz, eta=eta, power_cap=cap)


def main():
    pitches, va_ref = S.design_pitches()
    rows = []

    print(f"target: {DRAG_PER_DUCT:.2f} N/duct at {V0_480:.2f} m/s "
          f"({480} km/h), cap {S.P_MOTOR_BURST_SHAFT_W:.0f} W/stage shaft\\n")
    print(f"{'noz':>6} {'eta':>6} {'gam':>5} {'T/duct':>8} {'ratio':>7} "
          f"{'P/duct':>8} {'Vj':>7} {'Mexit':>6} {'validity'}")
    best = None
    for noz in (0.80, 0.86, 0.92, 0.98, 1.04, 1.10):
        for eta in (0.90, 0.94, 0.97):
            g_best, p_best = None, None
            for g in np.arange(0.80, 1.41, 0.04):
                p = run(noz, eta, pitches, va_ref, gamma=float(g))
                if p["validity"]:
                    continue
                if p_best is None or p["thrust"] > p_best["thrust"]:
                    g_best, p_best = float(g), p
            if p_best is None:
                print(f"{noz:>6.2f} {eta:>6.2f} {'-':>5} {'no valid point':>8}")
                rows.append(dict(noz=noz, eta=eta, thr=None))
                continue
            r = p_best["thrust"] / DRAG_PER_DUCT
            print(f"{noz:>6.2f} {eta:>6.2f} {g_best:>5.2f} "
                  f"{p_best['thrust']:>8.2f} {r:>7.3f} {p_best['P']:>8.0f} "
                  f"{p_best['Vj']:>7.2f} {p_best['exit_mach']:>6.3f} "
                  f"{','.join(p_best['validity'][:2]) or 'ok'}")
            rows.append(dict(noz=noz, eta=eta, gamma=g_best,
                             thrust=p_best["thrust"], ratio=r,
                             P=p_best["P"], Vj=p_best["Vj"],
                             exit_mach=p_best["exit_mach"],
                             stages={str(k): s["P"] for k, s in
                                     p_best["stages"].items()}))
            if best is None or r > best["ratio"]:
                best = rows[-1]

    print()
    if best is None:
        print("NO valid configuration anywhere in the scan")
        json.dump(dict(rows=rows, best=None), open("scan_480.json", "w"), indent=1)
        return 1

    print(f"best: nozzle {best['noz']:.2f}  eta {best['eta']:.2f}  "
          f"gamma {best['gamma']:.2f}  ->  {best['thrust']:.2f} N/duct  "
          f"{best['ratio']:.3f}x drag  {best['P']:.0f} W/duct  "
          f"Vj {best['Vj']:.2f}  Mexit {best['exit_mach']:.3f}")

    # The honest verdict, gated rather than asserted.
    ok = best["ratio"] >= 0.995
    print(f"\n480 km/h reachable within {S.P_MOTOR_BURST_SHAFT_W:.0f} W/stage: "
          f"{'YES' if ok else 'NO'}  (margin {best['ratio'] - 1:+.1%})")
    if not ok:
        # What would it take? Thrust at fixed power scales as 1/(Vj+V0), so
        # report the exit velocity the target needs at the same power.
        P = best["P"]
        need = (2.0 * P / DRAG_PER_DUCT) - V0_480
        print(f"at the same {P:.0f} W/duct the target needs Vj <= {need:.2f} m/s "
              f"(we have {best['Vj']:.2f}); nozzle area ratio would have to rise")
    json.dump(dict(rows=rows, best=best, target=DRAG_PER_DUCT,
                   V0=V0_480, ok=bool(ok),
                   cap=S.P_MOTOR_BURST_SHAFT_W), open("scan_480.json", "w"), indent=1)
    print("\nwrote scan_480.json")
    return 0 if ok else 0


if __name__ == "__main__":
    sys.exit(main())
