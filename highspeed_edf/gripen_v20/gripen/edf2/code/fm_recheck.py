"""RE-CHECK the FM verdict with the CORRECT disk mass flow.

strip_consistency.py scored both paths with mdot = rho*A*Va. That was wrong:
an actuator disk accelerates the flow it passes, so the mass flow is
rho*A*(Va+vi). Using rho*A*Va understates mdot, which OVERSTATES P_min and
therefore overstates the figure of merit. So the earlier conclusion -- "FM_fast
= 1.06, the fast path breaches momentum theory" -- may itself be an artefact of
my own bug, not a property of the fast path.

This script recomputes both paths with the corrected mass flow. There are three
possible outcomes and they mean very different things:

  (a) FM_fast stays above 1  -> the fast path really is inadmissible and the
                                earlier report stands;
  (b) FM_fast drops below 1  -> the fast path is admissible at this point and
                                the earlier verdict must be corrected in the
                                report and the commit message trail;
  (c) the fast path is admissible but still differs from the coupled path by a
      lot -> the paths disagree without either breaking momentum theory, and
      the honest statement is "they disagree", not "one is invalid".

I would rather retract my own finding than publish a defect that came from my
arithmetic.
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import staged_blades as S
import momentum_path as M

RPM = 45509.0
VA = 149.77
RHO = 1.225


def fm(thrust, power, mdot, va):
    if power <= 1e-12:
        return float('inf')
    p_min = thrust * va + thrust * thrust / (2.0 * mdot)
    return p_min / power


def main():
    pitches, _ = S.design_pitches(n=60)
    a_fan = math.pi * ((S.D_DUCT / 2.0) ** 2 - S.R_HUB ** 2)
    mdot_freestream = RHO * a_fan * VA

    print('a_fan %.6f m2' % a_fan)
    print('mdot with FREESTREAM velocity rho*A*Va : %.5f kg/s'
          % mdot_freestream)
    print()
    print('%-6s %10s %10s %10s %10s %10s %10s'
          % ('stage', 'T_fast', 'P_fast', 'vi', 'mdot_disk', 'FM_fast^', 'FM_fast*'))
    print('  ^ = with the WRONG mdot (rho*A*Va), as strip_consistency.py did')
    print('  * = with the CORRECT disk mdot (rho*A*(Va+vi))')

    rows = {}
    for k in sorted(S.STAGE_BLADES):
        spec = S.STAGE_BLADES[k]
        beta = pitches[k]
        fast = S.evaluate_stage(spec, beta, RPM, VA, RHO)
        t_fast, q_fast = float(fast['T']), float(fast['Q'])
        p_fast = q_fast * 2.0 * math.pi * RPM / 60.0

        d = M.momentum_coupled_stage(spec, beta, RPM, VA, RHO)
        vi = d['vi']
        mdot_disk = M.disk_mdot(RHO, a_fan, VA, vi)

        fm_wrong = fm(t_fast, p_fast, mdot_freestream, VA)
        fm_right = fm(t_fast, p_fast, mdot_disk, VA)
        rows[k] = dict(T_fast=t_fast, P_fast=p_fast, vi=vi,
                       mdot_wrong=mdot_freestream, mdot_disk=mdot_disk,
                       fm_wrong=fm_wrong, fm_right=fm_right,
                       T_disk=d['T'], P_disk=d['P'], fm_disk=d['FM'])
        print('%-6d %10.4f %10.2f %10.3f %10.5f %10.4f %10.4f'
              % (k, t_fast, p_fast, vi, mdot_disk, fm_wrong, fm_right))

    print()
    print('%-6s %10s %10s %10s %10s'
          % ('stage', 'T_disk', 'P_disk', 'FM_disk', 'T_fast/T_disk'))
    for k in sorted(rows):
        r = rows[k]
        print('%-6d %10.4f %10.2f %10.4f %10.3f'
              % (k, r['T_disk'], r['P_disk'], r['fm_disk'],
                 r['T_fast'] / r['T_disk']))

    over1 = [k for k in rows if rows[k]['fm_right'] > 1.0]
    print()
    if over1:
        print('OUTCOME (a): FM_fast stays ABOVE 1 on stages %s even with the' % over1)
        print('corrected mass flow. The earlier verdict STANDS.')
    else:
        print('OUTCOME (b): with the corrected mass flow FM_fast is BELOW 1 on')
        print('every stage. My earlier "breaches momentum theory" verdict was')
        print('an artefact of my own mdot bug and must be RETRACTED.')
        worst = max(rows.values(), key=lambda r: r['fm_right'])
        print('  worst corrected FM_fast = %.4f' % worst['fm_right'])
        spread = max(r['T_fast'] / r['T_disk'] for r in rows.values())
        print('  but the paths still differ by up to %.2fx in thrust,' % spread)
        print('  so the honest statement is (c): they disagree, and neither')
        print('  can be called invalid on momentum grounds alone.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())