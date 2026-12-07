"""Prove WHERE the strip model loses momentum theory.

Hypothesis, formed by reading the code rather than guessing: the fast table path
(`evaluate_stage`, which `duct_point` and every gate uses) is a PURE blade-element
integral. It sets

    phi = atan2(Va, omega*r)

with `Va` the freestream, and never solves for the induced velocity `vi`. A blade
evaluated at the freestream sees a larger incidence than it really will in
operation, so it produces more lift than the flow can actually supply -- and the
induced power that would have to be paid for that lift is never charged.

`bemt.solve_rotor` DOES solve the axial momentum equation for `vi`. So the test
is direct: run both at the identical omega, Va, blade and section schedule. If
the pure-blade-element number is higher and its figure of merit exceeds 1 while
the momentum-solving number does not, the hypothesis is confirmed and the fix is
known (use the momentum-coupled path for any absolute thrust claim).

This matters beyond bookkeeping: the earlier "77.20 N at 480 km/h = 0.976x drag"
came out of the fast path, so that claim inherits the same optimism.
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import bemt
import staged_blades as S

OMEGA_RPM = 45509.0
VA = 149.77
RHO = 1.225


def figure_of_merit(thrust, power, mdot, va):
    """FM = P_min/P with P_min = T*Va + T^2/(2 mdot). FM > 1 is impossible."""
    p_min = thrust * va + thrust * thrust / (2.0 * mdot)
    return p_min, (p_min / power if power > 1e-12 else float('inf'))


def main():
    pitches, va_ref = S.design_pitches(n=60)
    omega = 2.0 * math.pi * OMEGA_RPM / 60.0
    a_fan = math.pi * ((S.D_DUCT / 2.0) ** 2 - S.R_HUB ** 2)
    mdot = RHO * a_fan * VA

    print('frozen point: %.0f rpm, Va %.2f m/s, mdot %.5f kg/s'
          % (OMEGA_RPM, VA, mdot))
    print()
    print('%-6s %11s %11s %9s %9s %9s' %
          ('stage', 'T_fast (N)', 'T_bemt (N)', 'ratio', 'FM_fast', 'FM_bemt'))

    rows = {}
    for k in sorted(S.STAGE_BLADES):
        spec = S.STAGE_BLADES[k]
        beta = pitches[k]

        # (1) the fast pure-blade-element path
        fast = S.evaluate_stage(spec, beta, OMEGA_RPM, VA, RHO)
        t_fast = float(fast['T'])
        q_fast = float(fast['Q'])
        p_fast = q_fast * omega

        # (2) the momentum-coupled path, same blade and sections
        got = S.stage_arrays(spec, 60)
        r_edges = got[1]
        chord = got[5]
        secs = got[6]
        beta_rad = [float(b) for b in beta]
        sol = bemt.solve_rotor(
            D=S.D_ROTOR, B=spec['B'], rpm=OMEGA_RPM, V0=VA,
            rho=RHO, n=60, geom=(r_edges, chord, beta_rad), sections=secs,
        )
        t_bemt = float(sol['T'])
        q_bemt = float(sol['Q'])
        p_bemt = q_bemt * omega

        _, fm_fast = figure_of_merit(t_fast, p_fast, mdot, VA)
        _, fm_bemt = figure_of_merit(t_bemt, p_bemt, mdot, VA)
        rows[k] = dict(fast=(t_fast, q_fast, p_fast, fm_fast),
                       bemt=(t_bemt, q_bemt, p_bemt, fm_bemt))
        print('%-6d %11.4f %11.4f %9.3f %9.4f %9.4f'
              % (k, t_fast, t_bemt, t_bemt / t_fast, fm_fast, fm_bemt))

    print()
    checks = []
    for k in sorted(rows):
        tf, _, pf, ff = rows[k]['fast']
        tb, _, pb, fb = rows[k]['bemt']
        checks.append(('stage %d: fast path is optimistic (T_fast > T_bemt)' % k,
                       tf > tb))
        checks.append(('stage %d: fast path violates momentum theory (FM > 1)' % k,
                       ff > 1.0))
        checks.append(('stage %d: momentum path is admissible (FM <= 1)' % k,
                       fb <= 1.0))

    print()
    ok = True
    for name, good in checks:
        print('%-64s %s' % (name, 'PASS' if good else 'FAIL'))
        ok = ok and good

    print()
    if ok:
        print('CONFIRMED: the fast path omits induced velocity, so it is')
        print('optimistic and breaches momentum theory; the momentum-solving')
        print('path stays inside it. Absolute thrust must come from the latter.')
    else:
        print('NOT CONFIRMED: the fast/optimum split above did not behave as')
        print('predicted, so the cause is something else and is still open.')
    return 0 if ok else 1


if __name__ == '__main__':
    raise SystemExit(main())