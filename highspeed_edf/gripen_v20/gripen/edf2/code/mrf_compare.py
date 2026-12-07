"""Compare the OpenFOAM MRF result against the blade-element model AT THE SAME
OPERATING POINT. This is the whole reason the MRF case exists.

The strip model's job is to design the blade. The MRF run's job is to tell us
whether the strip model's answer survives real 3-D flow with a duct wall, a hub
and 8 blades that see each other's wakes. A comparison is only meaningful if
both are evaluated at the SAME omega and the SAME inlet velocity -- otherwise
the difference is just two different operating points.

Frozen inputs, from edf2/geometry/stage1_blade.stl and the committed design:
    omega = 4765.7 rad/s   (45500 rpm)
    Va    = 149.77 m/s     (stage-1 face velocity at the 350 km/h cut point)

WHAT THE MRF CASE ALREADY PRODUCED (log.simpleFoam, converged, residuals 1e-8)
    axial force on the rotor   Fz = 81.99449 N
    shaft torque about the axis Mz = 6.444043 N.m     -> P = omega*Mz
    inlet pressure rise        dp = 11274.82 Pa (mean p on inlet, outlet = 0)

WHAT IS NOT COMPARABLE AND WHY
    * MRF gives ONE blade row in isolation. The duct's own contraction is not
      in this domain, so the pressure rise is the ROW's, not the whole duct's.
    * The strip model's thrust is the blade element's; the duct adds a separate
      pressure-thrust term. The MRF domain HAS the casing wall, so its Fz
      includes that wall's contribution implicitly.
    Every number below is therefore reported per unit, and the comparison is
    made on the two quantities both models genuinely share: the SHAFT POWER and
    the AXIAL FORCE ON THE BLADES.
"""

import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import staged_blades as S

# ---- the frozen operating point and the measured MRF result -----------------
OMEGA = 4765.7                 # rad/s
RPM = OMEGA * 60.0 / (2.0 * math.pi)
VA = 149.77                    # m/s
RHO = 1.225

MRF = dict(
    axial_force_N=81.99449,
    torque_Nm=6.444043,
    inlet_p_mean_Pa=11274.82,
    outlet_p_mean_Pa=0.0,
    cells=162756,
    final_residual=1.0e-8,
    log='log.simpleFoam (converged at t=532)',
)


def strip_at_point():
    """The blade-element model at exactly the frozen omega and Va."""
    pitches, va_ref = S.design_pitches(n=60)
    out = {}
    for k in S.STAGE_BLADES:
        spec = S.STAGE_BLADES[k]
        beta = pitches[k]
        r = S.evaluate_stage(spec, beta, RPM, VA, RHO)
        out[k] = r
    return out


def main():
    print('frozen point: omega %.1f rad/s (%.0f rpm), Va %.2f m/s'
          % (OMEGA, RPM, VA))
    print()

    st = strip_at_point()
    print('%-7s %10s %10s %10s %9s %9s' %
          ('stage', 'T (N)', 'Q (N.m)', 'P (W)', 'a_root', 'a_tip'))
    for k in sorted(st):
        r = st[k]
        print('%-7d %10.4f %10.5f %10.3f %9.3f %9.3f'
              % (k, float(r['T']), float(r['Q']), float(r['P']),
                 float(r['alpha_root']), float(r['alpha_tip'])))

    s1 = st[1]
    strip_T = float(s1['T'])
    strip_Q = float(s1['Q'])
    strip_P = float(s1['P'])

    mrf_T = MRF['axial_force_N']
    mrf_Q = MRF['torque_Nm']
    mrf_P = OMEGA * mrf_Q

    print()
    print('%-22s %12s %12s %8s' % ('quantity', 'strip', 'MRF', 'ratio'))
    print('%-22s %12.4f %12.4f %8.3f'
          % ('axial force (N)', strip_T, mrf_T, mrf_T / strip_T))
    print('%-22s %12.5f %12.5f %8.3f'
          % ('torque (N.m)', strip_Q, mrf_Q, mrf_Q / strip_Q))
    print('%-22s %12.3f %12.3f %8.3f'
          % ('shaft power (W)', strip_P, mrf_P, mrf_P / strip_P))

    dp = MRF['inlet_p_mean_Pa'] - MRF['outlet_p_mean_Pa']
    # ideal pressure rise for one row at this power and mass flow
    a_fan = math.pi * (S.D_DUCT ** 2 - (2.0 * S.R_HUB) ** 2) / 4.0
    mdot = RHO * a_fan * VA
    dp_ideal = S.ETA_STAGE * mrf_P / max(mdot, 1e-9)
    print()
    print('duct face area          %.6f m2' % a_fan)
    print('mass flow               %.5f kg/s' % mdot)
    print('measured dp (inlet)     %.2f Pa' % dp)
    print('ideal dp from MRF power %.2f Pa  (eta %.2f)' % (dp_ideal, S.ETA_STAGE))
    print('dp ratio measured/ideal %.3f' % (dp / dp_ideal if dp_ideal else float('nan')))

    # ------------------------------------------------------------------
    # ACTUATOR-DISK (MOMENTUM THEORY) BOUND -- no blade model can escape it.
    #
    # For a disk of area A passing mass flow mdot at freestream Va, momentum
    # balance gives  T = mdot*(Vj - Va)  and the minimum shaft power that can
    # produce that thrust in inviscid flow is
    #     P_min = 0.5*mdot*(Vj^2 - Va^2) = T*Va + T^2/(2*mdot).
    # The figure of merit is FM = P_min/P, and FM > 1 is not a small error:
    # it means the claimed thrust/power pair cannot exist in any flow that
    # conserves momentum. Any model reporting FM > 1 is optimistic, and its
    # thrust at fixed power is unusable.
    # ------------------------------------------------------------------
    def fm(thrust_n, power_w):
        vj = VA + thrust_n / mdot
        p_min = 0.5 * mdot * (vj * vj - VA * VA)
        return p_min, (p_min / power_w if power_w > 1e-9 else float('inf')), vj

    p_min_strip, fm_strip, vj_strip = fm(strip_T, strip_P)
    p_min_mrf, fm_mrf, vj_mrf = fm(mrf_T, mrf_P)
    print()
    print('%-26s %12s %12s' % ('actuator disk', 'strip', 'MRF'))
    print('%-26s %12.2f %12.2f' % ('exit velocity Vj (m/s)', vj_strip, vj_mrf))
    print('%-26s %12.1f %12.1f' % ('P_min from momentum (W)', p_min_strip, p_min_mrf))
    print('%-26s %12.1f %12.1f' % ('P claimed (W)', strip_P, mrf_P))
    print('%-26s %12.4f %12.4f' % ('figure of merit', fm_strip, fm_mrf))

    checks = []
    checks.append(('MRF converged (final residual <= 1e-7)',
                   MRF['final_residual'] <= 1e-7))
    checks.append(('MRF torque is positive (rotor absorbs power)', mrf_Q > 0.1))
    checks.append(('MRF axial force is positive (rotor pushes flow)', mrf_T > 1.0))
    # the strip model has no duct wall; on axial force it should be lower than
    # the MRF because the casing wall contributes thrust. A factor beyond 2 in
    # either direction is not a modelling difference, it is a defect.
    ratio_T = mrf_T / strip_T
    checks.append(('axial force within a factor of 2', 0.5 <= ratio_T <= 2.0))
    ratio_P = mrf_P / strip_P
    checks.append(('shaft power within a factor of 2', 0.5 <= ratio_P <= 2.0))
    checks.append(('pressure rise is positive', dp > 0))
    # both models should agree that one stage is far under the motor cap
    checks.append(('MRF power within the per-motor shaft cap',
                   mrf_P <= S.P_MOTOR_BURST_SHAFT_W))
    # The decisive physics gate. Momentum theory is model-independent, so a
    # figure of merit above 1 condemns that model's thrust/power pair outright.
    checks.append(('MRF figure of merit <= 1 (momentum theory)',
                   fm_mrf <= 1.0))
    checks.append(('strip figure of merit <= 1 (momentum theory)',
                   fm_strip <= 1.0))

    print()
    ok = True
    for name, good in checks:
        print('%-58s %s' % (name, 'PASS' if good else 'FAIL'))
        ok = ok and good

    receipt = dict(provenance='NATIVE (OpenFOAM 2406 simpleFoam MRF) vs SURROGATE (strip)',
                   operating_point=dict(omega_rad_s=OMEGA, rpm=RPM, va_ms=VA,
                                        rho=RHO),
                   mrf=MRF,
                   strip=dict(axial_force_N=strip_T, torque_Nm=strip_Q,
                              shaft_power_W=strip_P),
                   ratios=dict(axial_force=ratio_T, torque=mrf_Q / strip_Q,
                               shaft_power=ratio_P),
                   pressure=dict(measured_dp_Pa=dp, ideal_dp_Pa=dp_ideal,
                                 mass_flow_kg_s=mdot, face_area_m2=a_fan),
                   actuator_disk=dict(
                       strip=dict(Vj=vj_strip, P_min_W=p_min_strip,
                                  figure_of_merit=fm_strip),
                       mrf=dict(Vj=vj_mrf, P_min_W=p_min_mrf,
                                figure_of_merit=fm_mrf)),
                   checks={n: bool(g) for n, g in checks},
                   pass_=bool(ok))
    with open(os.path.join(HERE, '..', 'mrf_compare.json'), 'w',
              encoding='utf-8') as fh:
        json.dump(receipt, fh, indent=1)
    print()
    print('MRF COMPARISON %s' % ('PASS' if ok else 'FAIL'))
    return 0 if ok else 1


if __name__ == '__main__':
    raise SystemExit(main())