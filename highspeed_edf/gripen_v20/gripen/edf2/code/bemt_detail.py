"""Print the full momentum-coupled result per stage, so every number quoted in
the report is a measurement and not a guess.

The report cites "BEMT with vi: 9.97 N, ~1,990 W" for stage 1. The tilde is a
warning sign -- a quoted figure with a tilde in it is a figure I did not read.
This prints the exact values, and also the induced/profiled split, so the
report can carry measured numbers only.
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import bemt
import staged_blades as S

RPM = 45509.0
VA = 149.77
RHO = 1.225


def main():
    pitches, _ = S.design_pitches(n=60)
    omega = 2.0 * math.pi * RPM / 60.0
    a_fan = math.pi * ((S.D_DUCT / 2.0) ** 2 - S.R_HUB ** 2)
    mdot = RHO * a_fan * VA

    print('%-6s %9s %9s %9s %9s %8s %8s %8s'
          % ('stage', 'T (N)', 'Q (N.m)', 'P (W)', 'FM', 'P_ind', 'P_prof',
             'eta'))
    out = {}
    for k in sorted(S.STAGE_BLADES):
        spec = S.STAGE_BLADES[k]
        got = S.stage_arrays(spec, 60)
        r_edges, chord, secs = got[1], got[5], got[6]
        sol = bemt.solve_rotor(
            D=S.D_ROTOR, B=spec['B'], rpm=RPM, V0=VA, rho=RHO, n=60,
            geom=(r_edges, chord, [float(b) for b in pitches[k]]),
            sections=secs,
        )
        T = float(sol['T'])
        Q = float(sol['Q'])
        P = Q * omega
        p_min = T * VA + T * T / (2.0 * mdot)
        fm = p_min / P if P > 1e-12 else float('inf')
        p_ind = float(sol.get('P_ind', float('nan')))
        p_prof = float(sol.get('P_prof', float('nan')))
        out[k] = dict(T=T, Q=Q, P=P, FM=fm, P_ind=p_ind, P_prof=p_prof,
                      rpm=RPM, Va=VA)
        print('%-6d %9.4f %9.5f %9.2f %9.4f %8.2f %8.2f %8.4f'
              % (k, T, Q, P, fm, p_ind, p_prof, fm))

    print()
    print('mass flow assumed %.5f kg/s (duct face x freestream)' % mdot)
    print()
    # the honest 480 km/h question: what thrust would these stages give there?
    print('NOTE: these are at 45,509 rpm and Va 149.77 only. Do not extrapolate')
    print('to 480 km/h from this table; that needs a fresh momentum-coupled')
    print('solve at the 480 km/h face velocity.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())