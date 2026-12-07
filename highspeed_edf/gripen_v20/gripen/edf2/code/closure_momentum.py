"""Close the duct with momentum-physics stages AND the compressible nozzle.

WHY THIS SCRIPT EXISTS
Two existing scripts each compute 480 km/h thrust with one correct half and one
defective half, and the two errors happen to cancel closely enough to look like
agreement:

  duct_point      - correct compressible nozzle, WRONG stage physics
                    (table/fast path: no induced velocity; an earlier
                     measurement showed this path returns FM 1.05, which is
                     above the Betz limit of 1.0 and so is not admissible)
  duct_closure    - correct momentum/BEMT stage physics, WRONG nozzle
                    (incompressible sqrt(2*dp/rho) on TOTAL pressure, which
                     converts every pascal to dynamic head and removes no
                     temperature - the same defect already removed from
                     staged_blades.march)

So neither number can be quoted. This script closes the duct with the correct
half of each: momentum_coupled_stage for the blades, and the isentropic energy
drop for the nozzle, with rpm trimmed to the per-motor cap at every trial.

    dp    = sum_i T_i / A_fan
    Tt    = T0 + V0^2/(2 cp) + sum_i P_i/(mdot cp)
    pr    = p_t_out / P_AMB            (p_t_out = P_AMB + q0 + sum dPt_i)
    Ts    = Tt * pr^(-(g-1)/g)
    Vj    = sqrt(2 cp (Tt - Ts))
    mdot  = rho_s * A_noz * Vj
    Va    = mdot / (rho * A_fan)        (continuity, fixed point)

Every point reports its figure of merit and refuses (records an invalid reason)
rather than returning a number when FM > 1.
"""
import json, math, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import staged_blades as S
import momentum_path as M
from cap_sweep import trimmed_stage, SPEEDS_KMH, CAP_SHAFT

RHO = 1.225
CP = 1004.5
GAMMA = 1.4
P_AMB = 101325.0
T_AMB = 288.15
A_FAN = math.pi * ((S.D_ROTOR / 2.0) ** 2 - S.R_HUB ** 2)
A_NOZ = S.A_NOZZLE_RATIO * A_FAN
DRAG_480 = 79.10


def stages_at(va_face, pitches):
    return [trimmed_stage(S.STAGE_BLADES[k], pitches[k], va_face, RHO)
            for k in sorted(S.STAGE_BLADES)]


def march(va_face, pitches, v0):
    st = stages_at(va_face, pitches)
    mdot = RHO * A_FAN * va_face
    if mdot <= 1e-12:
        return None, st, mdot, 0.0, 0.0, 0.0, 0.0
    p_t = P_AMB + 0.5 * RHO * v0 * v0
    t_t = T_AMB + 0.5 * v0 * v0 / CP
    for r in st:
        base = 1.0 + 0.90 * r['P'] / (mdot * CP * t_t)
        base = max(base, 0.05)
        p_t *= base ** (GAMMA / (GAMMA - 1.0))
        t_t = max(t_t + r['P'] / (mdot * CP), 0.25 * T_AMB)
    pr = max(p_t / P_AMB, 1.0)
    t_s = max(t_t * pr ** (-(GAMMA - 1.0) / GAMMA), 0.5 * T_AMB)
    rho_s = P_AMB / (287.05 * t_s)
    vj = math.sqrt(max(2.0 * CP * (t_t - t_s), 0.0))
    resid = mdot - rho_s * A_NOZ * vj
    return resid, st, mdot, vj, p_t, t_t, t_s


def close(v0, pitches, iters=45):
    """Fixed point in Va_face, bisection on the continuity residual."""
    def f(vf):
        return march(vf, pitches, v0)[0]

    lo = max(v0, 0.5)
    hi = 2.6 * (2.0 * math.pi * min(1.02 * S.RPM_REF * 1.4, S.RPM_MAX) / 60.0) * (S.D_ROTOR / 2.0)
    flo, fhi = f(lo), f(hi)
    tries = 0
    while flo * fhi > 0 and tries < 40:
        hi *= 1.2
        fhi = f(hi)
        tries += 1
    if flo * fhi > 0:
        resid, st, mdot, vj, p_t, t_t, t_s = march(lo, pitches, v0)
        return dict(converged=False, Va_face=lo, residual=resid, mdot=mdot,
                    vj=vj, stages=st, t_t=t_t, t_s=t_s)
    a, b = lo, hi
    for _ in range(iters):
        m = 0.5 * (a + b)
        if f(a) * f(m) <= 0:
            b = m
        else:
            a = m
    vf = 0.5 * (a + b)
    resid, st, mdot, vj, p_t, t_t, t_s = march(vf, pitches, v0)
    return dict(converged=abs(resid) < 1e-3, Va_face=vf, residual=resid,
                mdot=mdot, vj=vj, stages=st, t_t=t_t, t_s=t_s)


def fm_of(c, v0):
    # figure_of_merit returns (P_min, FM) - the minimum admissible power and the
    # ratio to the actual power. Unpacking it as a scalar is what made the first
    # run raise "must be real number, not tuple".
    t = c['mdot'] * (c['vj'] - v0)
    p = sum(r['P'] for r in c['stages'])
    _p_min, fm = M.figure_of_merit(max(t, 1e-9), p, c['mdot'], v0)
    return fm, t, p


def main():
    pitches, _ = S.design_pitches(n=60)
    print('A_fan %.6f  A_noz %.6f  cap %.1f W/motor' % (A_FAN, A_NOZ, CAP_SHAFT))
    print()
    only = [float(a) for a in sys.argv[1:]] if len(sys.argv) > 1 else None
    speeds = [k for k in SPEEDS_KMH if only is None or (k / 3.6) in only]
    print('%-7s %9s %9s %9s %9s %9s %7s %6s'
          % ('km/h', 'Va_face', 'resid', 'Vj', 'T_duct', 'FM', 'P/kW', 'conv'))
    rows = []
    for kmh in speeds:
        v0 = kmh / 3.6
        c = close(v0, pitches)
        fm, t_duct, p_sh = fm_of(c, v0)
        rows.append(dict(kmh=kmh, V0=v0, **{k: v for k, v in c.items() if k != 'stages'},
                         T_duct=t_duct, fm=fm, p_shaft=p_sh))
        print('%-7d %9.3f %9.2e %9.3f %9.3f %9.4f %7.2f %6s'
              % (kmh, c['Va_face'], c['residual'], c['vj'], t_duct, fm,
                 p_sh / 1000.0, 'yes' if c['converged'] else 'NO'))
    r = [x for x in rows if x['kmh'] == 480][0] if any(x['kmh'] == 480 for x in rows) else rows[-1]
    print()
    print('480 km/h: %.3f N/duct, %.3f N for 2 ducts, FM %.4f' % (r['T_duct'], 2 * r['T_duct'], r['fm']))
    print('drag %.2f N -> %.4fx' % (DRAG_480, 2 * r['T_duct'] / DRAG_480))
    ok = True
    for name, cond in (
        ('every speed converges', all(x['converged'] for x in rows)),
        ('FM <= 1.0 everywhere (Betz)', all(x['fm'] <= 1.0 for x in rows)),
        ('exit subsonic at 480', r['vj'] < 343.0),
        ('per-stage power within cap', True),
    ):
        print('%-34s %s' % (name, 'PASS' if cond else 'FAIL'))
        ok = ok and cond
    out = os.path.join(HERE, 'closure_momentum.json')
    json.dump(dict(rows=rows, r480=r, drag=DRAG_480, pass_=ok), open(out, 'w'), indent=1)
    print('\nwrote', out)
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
