"""Momentum-coupled stage evaluation -- the replacement for the free-stream
blade-element path that strip_consistency.py proved breaches momentum theory.

WHY THIS EXISTS

`staged_blades.evaluate_stage` sets

    phi = atan2(Va, vt)      # Va = FREESTREAM

so every blade section is evaluated at the freestream inflow angle. In operation
the flow slows through the disk, incidence falls, and the induced power that
would pay for the extra lift is never charged. Measured result on all three
stages: figure of merit 1.06-1.08, which momentum theory forbids (see
strip_consistency.py, 9/9 checks).

This module does the coupled solve properly. For each stage it finds the axial
induced velocity `vi` such that

    T_blade(Va + vi)  ==  2*rho*A*vi*(Va + vi)          (exact, area-confined)

and then reports thrust and torque AT that equilibrium. That is the same
condition `bemt.solve_rotor` satisfies annulus-by-annulus, applied per stage with
the stage's own blade, sections and pitch.

The two formulations differ in how they distribute induction (whole-disk vs
per-annulus), so they are not identical. Both are admissible; the free-stream
path is not.

WHAT THIS IS NOT

It is not a claim that the answer is now right. It is a claim that the answer is
now inside momentum theory, which is checkable and was not true before. The
figure-of-merit gate is reported on every call so the claim stays falsifiable.
"""

import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import bemt
import staged_blades as S


def figure_of_merit(thrust_n, power_w, mdot_kg_s, va_ms):
    """FM = P_min/P for an actuator disk at this mass flow.

    P_min = T*Va + T^2/(2 mdot). FM > 1 cannot occur in any flow that conserves
    momentum, so it is the falsification test for every thrust claim here.

    STATIC CASE: at Va = 0 an actuator disk still passes mass flow because it
    INDUCES it -- mdot = 2*rho*A*vi, not rho*A*Va. Passing the freestream-based
    mdot here made this divide by zero, which is a modelling error and not a
    numerical inconvenience: hovering is the one case where a duct's thrust is
    bought entirely by induced flow. The caller must supply the induced mass
    flow at Va = 0; `mdot_from_induction` computes it.
    """
    if power_w <= 1e-12:
        return float('inf'), float('inf')
    if mdot_kg_s <= 1e-12:
        raise ValueError(
            'figure_of_merit needs a non-zero mass flow; at Va = 0 that is the '
            'INDUCED mass flow 2*rho*A*vi, not rho*A*Va. Use mdot_from_induction.')
    p_min = thrust_n * va_ms + thrust_n * thrust_n / (2.0 * mdot_kg_s)
    return p_min, p_min / power_w


def mdot_from_induction(rho, area_m2, vi_ms):
    """The mass flow an actuator disk induces at zero freestream: 2*rho*A*vi."""
    return 2.0 * rho * area_m2 * vi_ms


def disk_mdot(rho, area_m2, va_ms, vi_ms):
    """Mass flow THROUGH the disk: rho*A*(Va + vi).

    This is the correct mass flow for the figure of merit, and getting it wrong
    is what made an earlier version of this file report FM = 1.62 at 100 km/h.
    An actuator disk accelerates the flow it passes, so the mass flow is set by
    the velocity AT the disk, not the freestream. The identity then holds
    exactly:

        P_min = T*Va + T^2/(2*mdot) = T*(Va + vi)

    because T = 2*rho*A*vi*(Va + vi) implies T^2/(2*mdot) = T*vi. Using
    rho*A*Va instead understates mdot whenever vi is a significant fraction of
    Va -- i.e. at low speed -- and therefore overstates P_min and the figure of
    merit. At Va = 0 it degenerates to a division by zero.
    """
    return rho * area_m2 * (va_ms + vi_ms)


def momentum_coupled_stage(spec, beta, rpm, va_face, rho, n=60,
                           D=S.D_ROTOR, r_hub=S.R_HUB, mdot=None):
    """Solve one stage at the momentum equilibrium and report the result.

    Directly evaluates the stage's own blade at the coupled inflow, rather than
    going through any cached table, so nothing here can inherit the free-stream
    approximation.

    Returns a dict with T, Q, P, vi, and the momentum-theory diagnostics.
    """
    omega = 2.0 * math.pi * rpm / 60.0
    R = D / 2.0
    a_fan = math.pi * (R * R - r_hub * r_hub)

    # the exact area-confined momentum relation, as in induced_velocity()
    vi, T, Q, alpha, cl, cd = S.induced_velocity(
        spec, beta, omega, va_face, rho, a_fan, n=n, D=D, r_hub=r_hub)

    # The disk accelerates the flow it passes: the mass flow that sets the
    # momentum balance is rho*A*(Va+vi), NOT rho*A*Va. See disk_mdot().
    if mdot is None:
        mdot = disk_mdot(rho, a_fan, va_face, vi)

    P = Q * omega
    p_min, fm = figure_of_merit(T, P, mdot, va_face)
    return dict(T=float(T), Q=float(Q), P=float(P), vi=float(vi),
                P_min=float(p_min), FM=float(fm), mdot=float(mdot),
                a_fan=float(a_fan), rpm=float(rpm), Va=float(va_face),
                alpha_root=float(alpha[0]) if len(alpha) else float('nan'),
                alpha_tip=float(alpha[-1]) if len(alpha) else float('nan'),
                cl_mean=float(np.mean(cl)), cd_mean=float(np.mean(cd)))


def momentum_coupled_rotor(spec, beta, rpm, va_face, rho, n=60,
                           D=S.D_ROTOR, r_hub=S.R_HUB):
    """The same point via bemt's per-annulus momentum solve, for cross-check.

    This is a DIFFERENT induction distribution (each annulus solves its own
    axial balance) rather than one uniform disk value, so agreement here is
    corroboration, not tautology.
    """
    got = S.stage_arrays(spec, n, D, r_hub)
    r_edges, chord, secs = got[1], got[5], got[6]
    omega = 2.0 * math.pi * rpm / 60.0
    sol = bemt.solve_rotor(
        D=D, B=spec['B'], rpm=rpm, V0=va_face, rho=rho, n=n,
        geom=(r_edges, chord, [float(b) for b in beta]), sections=secs)
    T = float(sol['T'])
    Q = float(sol['Q'])
    P = Q * omega
    a_fan = math.pi * ((D / 2.0) ** 2 - r_hub ** 2)
    mdot = rho * a_fan * va_face
    _, fm = figure_of_merit(T, P, mdot, va_face)
    return dict(T=T, Q=Q, P=P, FM=fm, mdot=mdot, rpm=rpm, Va=va_face)


def main():
    """Demonstration: every stage at one point, all three formulations."""
    rpm = 45509.0
    va = 149.77
    rho = 1.225
    pitches, _ = S.design_pitches(n=60)

    a_fan = math.pi * ((S.D_DUCT / 2.0) ** 2 - S.R_HUB ** 2)
    mdot = rho * a_fan * va

    print('point: %.0f rpm, Va %.2f m/s, mdot %.5f kg/s' % (rpm, va, mdot))
    print()
    print('%-6s %10s %10s %10s %9s %9s %9s'
          % ('stage', 'T_disk(N)', 'P_disk(W)', 'T_bemt(N)', 'FM_disk', 'FM_bemt',
             'vi(m/s)'))
    checks = []
    rows = {}
    for k in sorted(S.STAGE_BLADES):
        spec = S.STAGE_BLADES[k]
        beta = pitches[k]
        d = momentum_coupled_stage(spec, beta, rpm, va, rho, mdot=mdot)
        b = momentum_coupled_rotor(spec, beta, rpm, va, rho)
        rows[k] = (d, b)
        print('%-6d %10.4f %10.2f %10.4f %9.4f %9.4f %9.3f'
              % (k, d['T'], d['P'], b['T'], d['FM'], b['FM'], d['vi']))

    print()
    for k in sorted(rows):
        d, b = rows[k]
        checks.append(('stage %d disk: admissible (FM <= 1)' % k, d['FM'] <= 1.0))
        checks.append(('stage %d bemt: admissible (FM <= 1)' % k, b['FM'] <= 1.0))
        checks.append(('stage %d: the two momentum paths agree within 2.5x' % k,
                       1.0 / 2.5 <= (b['T'] / d['T'] if d['T'] > 0 else 0.0) <= 2.5))
        checks.append(('stage %d: induced velocity is positive' % k, d['vi'] > 0.0))

    print()
    ok = True
    for name, good in checks:
        print('%-58s %s' % (name, 'PASS' if good else 'FAIL'))
        ok = ok and good

    print()
    print('MOMENTUM-COUPLED PATH %s' % ('PASS' if ok else 'FAIL'))
    return 0 if ok else 1


if __name__ == '__main__':
    raise SystemExit(main())