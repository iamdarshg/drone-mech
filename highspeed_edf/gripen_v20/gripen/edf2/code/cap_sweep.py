"""What thrust does this machine actually make at each flight speed, WITHIN the
per-motor power cap, using the momentum-coupled path?

This is the question that matters and the one the retired fast path answered
optimistically. The method:

  for each flight speed V0
    for each stage
      trim rpm downward until shaft power <= the cap
        (the momentum equilibrium is re-solved at every rpm, so the trim is a
         real physical operating point, not a scaling)
    report per-stage thrust, total thrust for 6 stages in 2 ducts, total
    shaft and electrical power, and the figure of merit

The cap is applied to SHAFT power, because that is what the blade solver
predicts: P_electrical = P_shaft / (ETA_MOTOR * ETA_ESC). Using the electrical
cap directly against shaft power was the bug fixed in b915fb9 and it must not
come back.

The duct adds the stage thrusts in series at ONE mass flow, so the duct's thrust
is not the sum of the stages' isolated thrusts. The honest quantity available
from a per-stage strip model is the per-stage thrust at the shared flow, and the
duct closure on that flow is done in staged_blades.duct_point. Here we report
per-stage thrust against the shared mdot and flag that the series summation is a
separate (and weaker) assumption.
"""

import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import staged_blades as S
import momentum_path as M

RHO = 1.225
SPEEDS_KMH = [0, 100, 200, 300, 350, 400, 450, 480]
CAP_SHAFT = S.P_MOTOR_BURST_SHAFT_W          # 2,274 W
RPM_LO = 15000.0
RPM_HI = 55000.0


def trimmed_stage(spec, beta, va_face, rho, cap_w=CAP_SHAFT, tol=1.0):
    """Bisect rpm so that the stage's shaft power meets the cap.

    Power rises with rpm, so this is monotone enough to bisect. If even the
    lowest rpm exceeds the cap the stage is returned at RPM_LO with a flag --
    never silently.
    """
    a_fan = math.pi * ((S.D_ROTOR / 2.0) ** 2 - S.R_HUB ** 2)

    def at(rpm):
        # mdot is resolved inside momentum_coupled_stage: freestream flow at
        # speed, induced flow at static, so no division by zero at Va = 0.
        return M.momentum_coupled_stage(spec, beta, rpm, va_face, rho)

    lo, hi = RPM_LO, RPM_HI
    top = at(hi)
    if top['P'] <= cap_w:
        # even the top rpm fits: no trim needed, but report it honestly
        top['trimmed'] = False
        top['rpm_cap_binding'] = False
        return top
    bot = at(lo)
    if bot['P'] > cap_w:
        bot['trimmed'] = True
        bot['rpm_cap_binding'] = True
        bot['note'] = 'cap exceeded even at RPM_LO'
        return bot

    for _ in range(40):
        mid = 0.5 * (lo + hi)
        if at(mid)['P'] > cap_w:
            hi = mid
        else:
            lo = mid
        if hi - lo < tol:
            break
    out = at(lo)
    out['trimmed'] = True
    out['rpm_cap_binding'] = True
    return out


def main():
    pitches, _ = S.design_pitches(n=60)
    rows = []
    print('%-7s %6s %9s %8s %9s %8s %7s %9s'
          % ('km/h', 'stage', 'rpm', 'T (N)', 'P_shaft', 'FM', 'vi', 'alpha_r'))
    for kmh in SPEEDS_KMH:
        v0 = kmh / 3.6
        for k in sorted(S.STAGE_BLADES):
            spec = S.STAGE_BLADES[k]
            r = trimmed_stage(spec, pitches[k], v0, RHO)
            rows.append(dict(kmh=kmh, stage=k, rpm=r['rpm'], T=r['T'],
                             P=r['P'], FM=r['FM'], vi=r['vi'],
                             alpha_root=r['alpha_root'], Va=r['Va'],
                             trimmed=r['trimmed']))
            print('%-7d %6d %9.0f %8.3f %9.1f %8.4f %7.2f %9.2f'
                  % (kmh, k, r['rpm'], r['T'], r['P'], r['FM'], r['vi'],
                     r['alpha_root']))

    # ---- per-speed summary, six stages in two ducts ----
    print()
    print('%-7s %10s %10s %10s %10s %9s'
          % ('km/h', 'T/duct(N)', 'T_total', 'P_shaft', 'P_elec', 'FM_min'))
    summary = []
    for kmh in SPEEDS_KMH:
        sel = [r for r in rows if r['kmh'] == kmh]
        t_duct = sum(r['T'] for r in sel)          # series sum: flagged below
        p_shaft = sum(r['P'] for r in sel)
        p_elec = p_shaft / (S.ETA_MOTOR * S.ETA_ESC)
        fm_min = min(r['FM'] for r in sel)
        summary.append(dict(kmh=kmh, T_per_duct=t_duct, T_total=2.0 * t_duct,
                            P_shaft_6=p_shaft, P_elec_6=p_elec, FM_min=fm_min))
        print('%-7d %10.3f %10.3f %10.1f %10.1f %9.4f'
              % (kmh, t_duct, 2.0 * t_duct, p_shaft, p_elec, fm_min))

    drag_480 = 79.10
    at480 = [s for s in summary if s['kmh'] == 480][0]
    print()
    print('at 480 km/h: T_total %.3f N vs drag %.2f N -> %.3fx drag'
          % (at480['T_total'], drag_480, at480['T_total'] / drag_480))
    print('at 480 km/h: electrical %.0f W total = %.0f W per motor'
          % (at480['P_elec_6'], at480['P_elec_6'] / 6.0))

    checks = []
    checks.append(('every stage stays inside momentum theory (FM <= 1)',
                   all(r['FM'] <= 1.0 for r in rows)))
    checks.append(('every stage inside the per-motor shaft cap',
                   all(r['P'] <= CAP_SHAFT * 1.02 for r in rows)))
    checks.append(('electrical power per motor inside the 2,664 W burst cap',
                   at480['P_elec_6'] / 6.0 <= S.P_MOTOR_BURST_W * 1.02))
    checks.append(('stage 1 thrust is positive at 480 km/h',
                   [r for r in rows if r['kmh'] == 480 and r['stage'] == 1][0]['T'] > 0.0))
    print()
    ok = True
    for name, good in checks:
        print('%-62s %s' % (name, 'PASS' if good else 'FAIL'))
        ok = ok and good

    out = dict(provenance='NATIVE (momentum-coupled strip)',
               cap_shaft_w=CAP_SHAFT, cap_elec_w=S.P_MOTOR_BURST_W,
               eta_motor=S.ETA_MOTOR, eta_esc=S.ETA_ESC,
               rows=rows, summary=summary,
               drag_480_n=drag_480,
               thrust_ratio_480=at480['T_total'] / drag_480,
               caveat=('per-stage thrusts are summed in series across the duct; '
                       'the duct passes ONE mass flow, so this sum overstates '
                       'installed thrust. staged_blades.duct_point does the '
                       'proper single-mass-flow closure.'),
               checks={n: bool(g) for n, g in checks},
               pass_=bool(ok))
    with open(os.path.join(HERE, '..', 'cap_sweep.json'), 'w', encoding='utf-8') as fh:
        json.dump(out, fh, indent=1)
    print()
    print('CAP SWEEP %s' % ('PASS' if ok else 'FAIL'))
    return 0 if ok else 1


if __name__ == '__main__':
    raise SystemExit(main())