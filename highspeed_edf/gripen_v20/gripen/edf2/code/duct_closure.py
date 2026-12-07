"""The installed-thrust closure: ONE mass flow through the duct, not a sum.

WHY THIS SCRIPT EXISTS

`cap_sweep.py` reports 90.05 N at 480 km/h by adding the three stages' isolated
thrusts. That number is not the duct's thrust. Inside a duct the three rows pass
the SAME mass flow, each adding pressure, and the thrust is

    T = mdot*(Vj - V0),   Vj = sqrt(V0^2 + 2*dp/rho),   mdot = rho*A_noz*Vj

with dp the SUM of the stage pressure rises. Adding isolated thrusts charges for
the same flow three times, so the series sum is an upper bound and must be
labelled as one.

Adding the stage thrusts is also not even self-consistent, because each stage's
thrust was computed at Va_face = V0. Continuity can require a different face
velocity: a duct that accelerates the flow before the fan has Va_face > V0, and
then every stage thrust must be re-solved at that Va_face.

So the closure is a fixed point in Va_face:

    dp(Va_face) = sum_i T_i(Va_face) / A_fan
    Vj          = sqrt(V0^2 + 2*dp/rho)
    Va_face     = A_noz*Vj / A_fan          (continuity across the annulus)

and at each candidate Va_face the stage rpm are trimmed to the per-motor cap, so
the answer is a machine that respects its motors rather than a free-floating
one. The residual of that fixed point is reported, and a solution that does not
converge is reported as not converged rather than as a thrust.
"""

import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import staged_blades as S
import momentum_path as M
from cap_sweep import trimmed_stage, SPEEDS_KMH, CAP_SHAFT

RHO = 1.225
A_FAN = math.pi * ((S.D_ROTOR / 2.0) ** 2 - S.R_HUB ** 2)
A_NOZ = A_FAN * S.A_NOZZLE_RATIO


def stages_at(va_face, pitches):
    """All three stages trimmed to the cap at this face velocity."""
    out = []
    for k in sorted(S.STAGE_BLADES):
        r = trimmed_stage(S.STAGE_BLADES[k], pitches[k], va_face, RHO)
        out.append(r)
    return out


def dp_of(va_face, pitches):
    st = stages_at(va_face, pitches)
    dp = sum(r['T'] for r in st) / A_FAN
    p_shaft = sum(r['P'] for r in st)
    return dp, st, p_shaft


def close(v0, pitches, lo=0.2, hi=None, iters=60):
    """Solve Va_face = A_noz*Vj/A_fan with dp from the trimmed stages."""
    if hi is None:
        hi = max(3.0 * v0, 200.0)

    def resid(vf):
        dp, _, _ = dp_of(vf, pitches)
        vj = math.sqrt(max(v0 * v0 + 2.0 * dp / RHO, 1.0))
        return A_NOZ * vj / A_FAN - vf, dp, vj

    r_lo, dp_lo, vj_lo = resid(lo)
    r_hi, dp_hi, vj_hi = resid(hi)
    if r_lo * r_hi > 0.0:
        # no bracket: report the closer end with its residual, never a fake root
        best = (lo if abs(r_lo) < abs(r_hi) else hi)
        r, dp, vj = resid(best)
        return dict(converged=False, Va_face=best, residual=r, dp=dp, vj=vj,
                    bracketed=False)

    a, b = lo, hi
    fa = r_lo
    for _ in range(iters):
        mid = 0.5 * (a + b)
        fm, _, _ = resid(mid)
        if fa * fm <= 0.0:
            b = mid
        else:
            a, fa = mid, fm
        if b - a < 1e-6:
            break
    vf = 0.5 * (a + b)
    r, dp, vj = resid(vf)
    return dict(converged=abs(r) < 1e-3, Va_face=vf, residual=r, dp=dp, vj=vj,
                bracketed=True)


def main():
    pitches, _ = S.design_pitches(n=60)
    print('A_fan %.6f m2   A_noz %.6f m2 (ratio %.2f)'
          % (A_FAN, A_NOZ, S.A_NOZZLE_RATIO))
    print()
    print('%-7s %10s %10s %10s %10s %10s %9s %6s'
          % ('km/h', 'Va_face', 'resid', 'dp (Pa)', 'Vj (m/s)', 'T_duct', 'P_shaft', 'conv'))

    rows = []
    for kmh in SPEEDS_KMH:
        v0 = kmh / 3.6
        c = close(v0, pitches)
        mdot = RHO * A_NOZ * c['vj']
        t_duct = mdot * (c['vj'] - v0)
        rows.append(dict(kmh=kmh, V0=v0, **c, mdot=mdot, T_duct=t_duct))
        print('%-7d %10.3f %10.2e %10.1f %10.3f %10.3f %10.1f %6s'
              % (kmh, c['Va_face'], c['residual'], c['dp'], c['vj'],
                 t_duct, sum(x['P'] for x in stages_at(c['Va_face'], pitches))
                 if c['bracketed'] else float('nan'),
                 'yes' if c['converged'] else 'NO'))

    # ---- the honest verdict at 480 ----
    r480 = [r for r in rows if r['kmh'] == 480][0]
    drag = 79.10
    print()
    print('installed thrust at 480 km/h : %.3f N per duct, %.3f N for 2 ducts'
          % (r480['T_duct'], 2.0 * r480['T_duct']))
    print('drag                          : %.2f N' % drag)
    print('ratio                         : %.3fx'
          % (2.0 * r480['T_duct'] / drag))
    print()
    print('series-sum upper bound (cap_sweep.py) : 90.047 N')
    print('proper single-flow closure            : %.3f N  (%.1f%% of the bound)'
          % (2.0 * r480['T_duct'],
             100.0 * (2.0 * r480['T_duct']) / 90.047))

    checks = []
    checks.append(('every speed brackets and converges', 
                   all(r['converged'] for r in rows)))
    checks.append(('installed thrust is below the series-sum bound at 480',
                   2.0 * r480['T_duct'] < 90.047))
    checks.append(('duct exit is subsonic at 480', r480['vj'] < 343.0))
    checks.append(('pressure rise is positive at 480', r480['dp'] > 0.0))
    print()
    ok = True
    for name, good in checks:
        print('%-58s %s' % (name, 'PASS' if good else 'FAIL'))
        ok = ok and good

    out = dict(provenance='NATIVE (momentum-coupled stages + single-flow duct closure)',
               A_fan=A_FAN, A_nozzle=A_NOZ, nozzle_ratio=S.A_NOZZLE_RATIO,
               drag_480_n=drag,
               series_sum_bound_480_n=90.047,
               rows=rows,
               thrust_480_n_2ducts=2.0 * r480['T_duct'],
               ratio_480=2.0 * r480['T_duct'] / drag,
               checks={n: bool(g) for n, g in checks}, pass_=bool(ok))
    with open(os.path.join(HERE, '..', 'duct_closure.json'), 'w',
              encoding='utf-8') as fh:
        json.dump(out, fh, indent=1)
    print()
    print('DUCT CLOSURE %s' % ('PASS' if ok else 'FAIL'))
    return 0 if ok else 1


if __name__ == '__main__':
    raise SystemExit(main())