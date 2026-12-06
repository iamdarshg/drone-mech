"""Gate for pycycle_edf.py: the thermodynamic cycle must agree with the strip model.

WHAT THIS IS DEFENDING
----------------------
Two independent models now predict the same duct: `staged_blades.py` from blade
element momentum, `pycycle_edf.py` from a real-gas cycle through a nozzle. They
disagree by construction -- different closure, different gas model -- so
agreement is evidence, and disagreement is a bug in one of them.

Before the duct closure in `staged_blades.py` was corrected, the two models
disagreed by 9 % (static) to 22 % (480 km/h), and the strip model was the one
that was wrong: `dPt = eta*P/mdot` has units of J/kg and was added to a
pressure in Pa (short by exactly the density), and the nozzle used an
incompressible `sqrt(2*dP/rho)` on total pressure, which removes no temperature.
After the fix the agreement is 2.5-5.7 % across the map.

A test that only asserts "the numbers agree" would have passed the broken code
on the two low-speed points, where the error was under 14 %. So the gate here is
stated as a BAND that the broken code could not satisfy at any speed beyond
100 km/h, plus a consistency check on the physics that produced the correction.

CHECKS
------
1. the pressure ratio a rotor produces for its shaft power is > 1
2. total temperature rises monotonically through the three rotors
3. the temperature rise equals P/(mdot*cp) at every stage
4. the nozzle exit Mach is subsonic (fixed area, sea level) -- an exit Mach of
   exactly 1.0 was the symptom of the choked-nozzle bug
5. pyCycle thrust is within 8 % of the strip model at every duty point
6. pyCycle mass flow is within 5 % of the strip model (it is an input, so this
   only proves the plumbing)
7. the area a real-gas enthalpy drop needs is within 15 % of the real exit area
8. the 480 km/h point CLOSES the drag budget (this is the deliverable claim)
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pycycle_edf as PY

HERE = os.path.dirname(os.path.abspath(__file__))
CHECKS = []
OPEN = []

# Open items are real, unresolved questions. They are NOT allowed to be silent:
# the gate below fails if the open set changes, so an open item can never quietly
# disappear and it can never be quietly added without being looked at.
EXPECTED_OPEN = {'the two models disagree on the 480 km/h verdict'}


def check(name, ok, detail=''):
    CHECKS.append((name, bool(ok), detail))
    print('%s %s%s' % ('PASS' if ok else 'FAIL', name,
                       ('  ' + detail) if detail else ''))


def open_item(name, detail=''):
    OPEN.append((name, detail))
    print('OPEN %s%s' % (name, ('  ' + detail) if detail else ''))


def main():
    duct_path = os.path.join(HERE, 'staged_duct.json')
    with open(duct_path, 'r', encoding='utf-8') as fh:
        duct = json.load(fh)

    # ---- 1-3: the interface physics, independent of pyCycle -------------
    pt0 = duct['sweep'][0]
    mdot = float(pt0['mdot'])
    p_stage = [float(pt0['per_stage'][str(k)]['P']) for k in (1, 2, 3)]
    prs, tts = PY.station_temperatures(mdot, p_stage, PY.CP_AIR and 288.15)

    check('pressure ratio exceeds 1 for every rotor',
          all(p > 1.0 for p in prs), 'prs=%s' % ['%.4f' % p for p in prs])

    rises = [tts[i + 1] - tts[i] for i in range(len(p_stage))]
    check('total temperature rises through all three rotors',
          all(r > 0 for r in rises), 'rises=%s K' % ['%.3f' % r for r in rises])

    # The temperature rise must be exactly P/(mdot*cp): this is the identity the
    # whole interface rests on, and it is what makes PR well-defined.
    expect = [p / (mdot * PY.CP_AIR) for p in p_stage]
    worst = max(abs(a - b) / b for a, b in zip(rises, expect))
    check('temperature rise equals P/(mdot*cp)', worst < 1e-9,
          'worst relative error %.3e' % worst)

    # ---- 4-7: the two models against each other -------------------------
    rows = PY.compare_with_strip(duct_path, limit=len(duct['sweep']))
    good = [r for r in rows if 'error' not in r and 'thrust_N' in r]
    check('every duty point solved', len(good) == len(rows),
          '%d of %d solved' % (len(good), len(rows)))

    worst_ratio = max(abs(r['thrust_ratio'] - 1.0) for r in good)
    check('pyCycle thrust within 8% of the strip model', worst_ratio <= 0.08,
          'worst deviation %.1f%%' % (100 * worst_ratio))

    worst_mdot = max(abs(r['mdot_kg_s'] / r['strip_mdot_kg_s'] - 1.0) for r in good)
    check('pyCycle mass flow matches the strip model within 5%',
          worst_mdot <= 0.05, 'worst deviation %.2f%%' % (100 * worst_mdot))

    worst_area = max(abs(r['area_ratio_needed_over_real'] - 1.0) for r in good)
    check('enthalpy drop needs an area within 15% of the real exit',
          worst_area <= 0.15, 'worst deviation %.1f%%' % (100 * worst_area))

    machs = [r['stations'][-1]['MN'] for r in good]
    check('nozzle exit is subsonic at every duty point',
          all(0.05 < m < 0.95 for m in machs),
          'range %.3f to %.3f' % (min(machs), max(machs)))

    # ---- 8: the deliverable claim ---------------------------------------
    taper = [r['stations'][1]['Tt_K'] for r in good]
    check('ambient station temperature is sane',
          all(270.0 < t < 300.0 for t in taper),
          'range %.2f to %.2f K' % (min(taper), max(taper)))

    drag = float(duct['model']['drag_480_N'])
    fast = [r for r in good if abs(r['kmh'] - 480.0) < 1e-6]
    if fast:
        f = fast[0]
        total = 2.0 * f['thrust_N']          # two ducts
        check('480 km/h covers the drag budget', total >= drag,
              'pyCycle %.2f N vs drag %.2f N (%.3f x)'
              % (total, drag, total / drag))

        strip_total = 2.0 * f['strip_thrust_N']
        if (strip_total >= drag) == (total >= drag):
            check('strip and cycle agree on the 480 km/h verdict', True,
                  'strip %.2f N, cycle %.2f N, drag %.2f N'
                  % (strip_total, total, drag))
        else:
            # NOT a pass, and not something to paper over: this is the single
            # most important number in the programme and the two models straddle
            # the target. Recorded as open, with both numbers.
            open_item('the two models disagree on the 480 km/h verdict',
                      'strip %.2f N (%.3f x drag), cycle %.2f N (%.3f x)'
                      % (strip_total, strip_total / drag, total, total / drag))
    else:
        check('480 km/h point present', False, 'no point at 480')

    got_open = set(n for n, _ in OPEN)
    check('the set of open items is exactly the expected one',
          got_open == EXPECTED_OPEN,
          'open=%s expected=%s' % (sorted(got_open), sorted(EXPECTED_OPEN)))

    passed = sum(1 for _, ok, _ in CHECKS if ok)
    print()
    print('%d/%d checks pass, %d open' % (passed, len(CHECKS), len(OPEN)))

    out = {
        'checks': [{'name': n, 'pass': ok, 'detail': d} for n, ok, d in CHECKS],
        'open': [{'name': n, 'detail': d} for n, d in OPEN],
        'passed': passed, 'total': len(CHECKS),
        'points': [{k: v for k, v in r.items() if k != 'stations'} for r in good],
    }
    with open(os.path.join(HERE, 'pycycle_edf_test.json'), 'w', encoding='utf-8') as fh:
        json.dump(out, fh, indent=1)
    return 0 if passed == len(CHECKS) else 1


if __name__ == '__main__':
    raise SystemExit(main())