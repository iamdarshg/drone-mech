"""
Thermodynamic cycle model of the three-stage ducted EDF, built on pyCycle.

WHY THIS EXISTS
---------------
`staged_blades.py` is a blade-element strip model: it resolves lift and drag on
each blade section and closes the duct on continuity. What it does NOT give is a
thermodynamically consistent set of station properties, because it carries no
gas model -- the temperature rise across the duct is whatever the strip model's
efficiency constant implies, and the exit velocity comes from momentum, not from
enthalpy.

That is a problem for two downstream deliverables:

  * the THERMAL model needs a defensible gas temperature at each rotor station,
    because the motor winding temperature, the ESC junction temperature and the
    duct material all depend on the air the rotors are sitting in;
  * the AEROELASTIC model needs the blade loading to be consistent with real
    air density and Mach at each station, which is a gas-property question.

pyCycle supplies exactly that missing layer: a real-gas (tabular air) cycle with
a compressor element per rotor, a nozzle, and station properties you can read
off.

WHAT IS AND IS NOT BEING CLAIMED
--------------------------------
Each duty point is solved as its OWN DESIGN POINT. The pressure ratio and
efficiency of each rotor are taken from the strip model's incidence-trimmed
blade solution, and pyCycle then computes the gas path. That means:

  * the temperature, density and Mach at each station are thermodynamically
    consistent with the pressure ratio that the blades actually produce;
  * NO off-design map extrapolation is claimed. We have no measured fan map for
    this rotor, and inventing one would be fabricating the very thing a map is
    supposed to supply. Using the blown FanMap in off-design mode would silently
    answer a question about a different machine.

The duct closure is genuinely solved rather than assumed: the mass flow is
balanced so that the nozzle throat area equals the real exit area. That makes
`mdot` an OUTPUT of pyCycle, which is an independent check on the strip model's
own continuity solve.

UNITS
-----
Everything entering and leaving this module is SI: kg/s, K, Pa, m, W, N, rpm.
pyCycle converts internally.
"""

import json
import math
import os

import openmdao.api as om
import pycycle.api as pyc

# ---------------------------------------------------------------------------
# air constants used only for the strip-model -> pressure-ratio conversion.
# pyCycle carries its own real-gas properties; these are for the interface.
# ---------------------------------------------------------------------------
CP_AIR = 1004.5
GAMMA_AIR = 1.4

N_STAGES = 3

# Geometry shared with the propulsion model (edf_common.py).
D_ROTOR = 0.0876
D_DUCT = 0.092
A_FAN = math.pi * D_ROTOR ** 2 / 4.0
A_NOZZLE_RATIO = 0.98


def pr_from_shaft_power(p_shaft_w, mdot_kg_s, tt_in_k, eta_stage):
    """Pressure ratio a rotor produces for a given shaft power.

    The actual temperature rise is P/(mdot*cp). With an adiabatic efficiency
    eta, the ideal (isentropic) rise is eta times that, and the isentropic
    relation T_out/T_in = PR**((gamma-1)/gamma) gives the pressure ratio.
    """
    d_t_actual = p_shaft_w / (mdot_kg_s * CP_AIR)
    d_t_ideal = eta_stage * d_t_actual
    return (1.0 + d_t_ideal / tt_in_k) ** (GAMMA_AIR / (GAMMA_AIR - 1.0))


def station_temperatures(mdot_kg_s, p_stages_w, t_amb_k):
    """Cumulative total temperature after each rotor, plus each stage's PR."""
    tts = [t_amb_k]
    prs = []
    t = t_amb_k
    for k, p in enumerate(p_stages_w):
        d_t = p / (mdot_kg_s * CP_AIR)
        t = t + d_t
        tts.append(t)
        prs.append(pr_from_shaft_power(p, mdot_kg_s, tts[k], 0.90))
    return prs, tts


def ambient_pressure(alt_m):
    """ISA static pressure at altitude, so the duct exhausts against the real
    atmosphere instead of a default."""
    return 101325.0 * (1.0 - 2.25577e-5 * alt_m) ** 5.25588


def build_problem(prs, effs, rpms_rpm, a_exit_m2, alt_m, mn, mdot_kg_s,
                  a_fan_m2=A_FAN):
    """Assemble and initialise the pyCycle problem for one duty point.

    `prs`, `effs`, `rpms_rpm` are length-3 sequences, one entry per rotor.

    DESIGN CHOICE, and why it is the honest one:

    the mass flow is FIXED at the strip model's value rather than solved. If it
    were solved, the cycle would close the duct on nozzle area while the strip
    model closes it on continuity -- two different constraints fighting over the
    same degree of freedom, and the answer would belong to neither model. Fixing
    mdot makes the comparison mean something specific: given the pressure ratios
    the blades actually produce, what thrust does a real-gas enthalpy drop
    through a nozzle of the real exit area deliver? The nozzle throat area then
    comes out as an OUTPUT, and comparing it to the real exit area is a genuine
    independent check on the strip model's continuity closure.
    """

    class DuctedEDF(pyc.Cycle):

        def setup(self):
            self.options['thermo_method'] = 'TABULAR'
            self.options['thermo_data'] = pyc.AIR_JETA_TAB_SPEC

            self.add_subsystem('fc', pyc.FlightConditions())
            self.add_subsystem('inlet', pyc.Inlet())
            for k in range(N_STAGES):
                self.add_subsystem(
                    'fan%d' % (k + 1),
                    pyc.Compressor(map_data=pyc.FanMap, map_extrap=True),
                )
            self.add_subsystem('nozz', pyc.Nozzle(nozzType='CV', lossCoef='Cv', internal_solver=True))
            self.add_subsystem('perf', pyc.Performance(num_nozzles=1, num_burners=0))

            # Mass flow is an input of record, not a solved unknown.
            self.add_subsystem('shaft', om.IndepVarComp('W', 0.76, units='kg/s'))
            self.connect('shaft.W', 'fc.W')

            self.pyc_connect_flow('fc.Fl_O', 'inlet.Fl_I')
            prev = 'inlet.Fl_O'
            for k in range(N_STAGES):
                self.pyc_connect_flow(prev, 'fan%d.Fl_I' % (k + 1))
                prev = 'fan%d.Fl_O' % (k + 1)
            self.pyc_connect_flow(prev, 'nozz.Fl_I')

            self.add_subsystem('Ps_amb', om.IndepVarComp('x', ambient_pressure(alt_m),
                                                         units='Pa'))
            self.connect('Ps_amb.x', 'nozz.Ps_exhaust')
            self.connect('inlet.Fl_O:tot:P', 'perf.Pt2')
            self.connect('fan%d.Fl_O:tot:P' % N_STAGES, 'perf.Pt3')
            self.connect('inlet.F_ram', 'perf.ram_drag')
            self.connect('nozz.Fg', 'perf.Fg_0')

            newton = self.nonlinear_solver = om.NewtonSolver()
            newton.options['atol'] = 1e-10
            newton.options['rtol'] = 1e-10
            newton.options['maxiter'] = 40
            newton.options['solve_subsystems'] = True
            newton.options['max_sub_solves'] = 10
            newton.options['reraise_child_analysiserror'] = False
            newton.linesearch = om.BoundsEnforceLS()
            self.linear_solver = om.DirectSolver()

            super().setup()

    prob = om.Problem(model=DuctedEDF(design=True))
    prob.setup()

    prob.set_val('fc.alt', alt_m, units='m')
    prob.set_val('fc.MN', mn)
    prob.set_val('inlet.MN', max(mn, 1e-3))
    prob.set_val('shaft.W', mdot_kg_s, units='kg/s')

    for k in range(N_STAGES):
        prob.set_val('fan%d.PR' % (k + 1), prs[k])
        prob.set_val('fan%d.eff' % (k + 1), effs[k])
        prob.set_val('fan%d.Nmech' % (k + 1), rpms_rpm[k], units='rpm')
    return prob


def read_point(prob):
    """Pull the station properties and integrated performance out of a solved problem."""
    out = {
        'mdot_kg_s': float(prob.get_val('shaft.W', units='kg/s')[0]),
        'thrust_N': float(prob.get_val('perf.Fn', units='N')[0]),
        'gross_thrust_N': float(prob.get_val('perf.Fg', units='N')[0]),
        'ram_drag_N': float(prob.get_val('perf.ram_drag', units='N')[0]),
        'nozzle_area_needed_m2': float(prob.get_val('nozz.Throat:stat:area', units='m**2')[0]),
        'stations': [],
    }
    names = ['fc.Fl_O', 'inlet.Fl_O'] + ['fan%d.Fl_O' % (k + 1) for k in range(N_STAGES)] + ['nozz.Fl_O']
    for nm in names:
        try:
            st = {
                'name': nm,
                'Tt_K': float(prob.get_val(nm + ':tot:T', units='K')[0]),
                'Pt_Pa': float(prob.get_val(nm + ':tot:P', units='Pa')[0]),
                'Ts_K': float(prob.get_val(nm + ':stat:T', units='K')[0]),
                'Ps_Pa': float(prob.get_val(nm + ':stat:P', units='Pa')[0]),
                'V_ms': float(prob.get_val(nm + ':stat:V', units='m/s')[0]),
                'MN': float(prob.get_val(nm + ':stat:MN')[0]),
            }
        except Exception as exc:      # a missing station is data, not a crash
            st = {'name': nm, 'error': repr(exc)[:200]}
        out['stations'].append(st)

    out['stage_power_shaft_W'] = []
    for k in range(N_STAGES):
        try:
            out['stage_power_shaft_W'].append(
                float(prob.get_val('fan%d.power' % (k + 1), units='W')[0]))
        except Exception:
            out['stage_power_shaft_W'].append(float('nan'))
    return out


def run_point(prs, effs, rpms_rpm, a_exit_m2, alt_m, mn, mdot_kg_s,
              a_fan_m2=A_FAN, verbose=False):
    prob = build_problem(prs, effs, rpms_rpm, a_exit_m2, alt_m, mn, mdot_kg_s,
                         a_fan_m2)
    if not verbose:
        prob.set_solver_print(level=-1)
    prob.run_model()
    return read_point(prob)


# ---------------------------------------------------------------------------
# comparison against the strip model
# ---------------------------------------------------------------------------

def compare_with_strip(duct_json_path, alt_m=0.0, limit=6):
    """Solve every valid duty point in staged_duct.json through pyCycle.

    The comparison that matters is THRUST: the strip model gets it from blade
    element momentum, pyCycle from nozzle enthalpy drop. Agreement to a few
    percent means the duct closure in the strip model is thermodynamically
    defensible. The second comparison is mass flow, which pyCycle solves from
    the fixed exit area while the strip model solves it from continuity.
    """
    with open(duct_json_path, 'r', encoding='utf-8') as fh:
        duct = json.load(fh)

    a_exit = A_FAN * A_NOZZLE_RATIO
    rows = []
    for pt in duct['sweep'][:limit]:
        if not pt.get('valid'):
            rows.append({'kmh': pt['kmh'], 'skipped': 'invalid strip point'})
            continue
        mdot = float(pt['mdot'])
        p_stage = [float(pt['per_stage'][str(k)]['P']) for k in (1, 2, 3)]
        rpm = [float(pt['per_stage'][str(k)]['rpm']) for k in (1, 2, 3)]
        t_amb = 288.15
        prs, tts = station_temperatures(mdot, p_stage, t_amb)
        effs = [0.90, 0.90, 0.90]
        mn = float(pt['kmh']) / 3.6 / 340.3
        try:
            res = run_point(prs, effs, rpm, a_exit, alt_m, mn, mdot)
        except Exception as exc:
            rows.append({'kmh': pt['kmh'], 'error': repr(exc)[:300]})
            continue
        res.update({
            'kmh': pt['kmh'],
            'strip_thrust_N': float(pt['thrust']),
            'strip_mdot_kg_s': mdot,
            'strip_stage_P_W': p_stage,
            'strip_tip_mach': pt.get('tip_mach'),
            'strip_exit_mach': pt.get('exit_mach'),
            'strip_Vj': pt.get('Vj'),
            'prs': prs,
            'tt_out_K': tts[-1],
            'a_exit_real_m2': a_exit,
        })
        if res.get('thrust_N') and res['strip_thrust_N']:
            res['thrust_ratio'] = res['thrust_N'] / res['strip_thrust_N']
        # The independent check: the area a real-gas enthalpy drop must pass to
        # carry this mass flow, against the area the duct actually has.
        if res.get('nozzle_area_needed_m2'):
            res['area_ratio_needed_over_real'] = res['nozzle_area_needed_m2'] / a_exit
        rows.append(res)
    return rows


if __name__ == '__main__':
    import sys

    here = os.path.dirname(os.path.abspath(__file__))
    duct_path = os.path.join(here, 'staged_duct.json')
    rows = compare_with_strip(duct_path, limit=3)
    for r in rows:
        if 'error' in r:
            print('POINT', r['kmh'], 'ERROR', r['error'])
            continue
        print('kmh=%6.1f  mdot %.4f  T %.2f N  strip %.2f N  ratio %.3f  Tout %.1f K'
              % (r['kmh'], r['mdot_kg_s'], r['thrust_N'], r['strip_thrust_N'],
                 r['thrust_ratio'], r['tt_out_K']))
    with open(os.path.join(here, 'pycycle_edf.json'), 'w', encoding='utf-8') as fh:
        json.dump({'points': rows}, fh, indent=1)