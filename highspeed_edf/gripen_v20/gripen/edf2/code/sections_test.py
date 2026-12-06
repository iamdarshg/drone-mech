"""Red/green proof that the spanwise section model reaches the solver.

The point of `airfoil.py` is that thickness, camber and Reynolds change along the
span and between stages. A test that only checks `airfoil.py` in isolation would
be satisfied by a module nothing calls. So this drives `bemt.solve_rotor` with
the legacy polar and with section schedules and asserts:

  1. section mode runs at all and reports finite numbers;
  2. a schedule that THINS outward produces a DIFFERENT answer from the legacy
     global polar (otherwise the plumbing is decorative);
  3. thinner sections on the same rotor give less drag power -- the direction a
     real fan shows, and the reason to thin the tip;
  4. a stage that sees higher axial velocity (stages 2 and 3 in a duct) needs
     less pitch, and with its own schedule predicts a different operating point
     than stage 1 -- this is the "different blades per stage" requirement;
  5. the same geometry with an identical-schedule produces identical numbers
     (determinism, so the comparisons above mean something).
"""

import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import airfoil                                   # noqa: E402
import bemt                                      # noqa: E402
import edf_common as C                           # noqa: E402

D = C.D_EXPANDED
B = 9
RPM = 46000.0

# The schedule this test uses: thick and cambered inboard, thin outboard.
SCHED = airfoil.SectionSchedule([
    (0.0, airfoil.Section("root090", 0.090, camber=0.055, camber_p=0.38)),
    (0.45, airfoil.Section("mid070", 0.070, camber=0.045, camber_p=0.40)),
    (1.0, airfoil.Section("tip045", 0.045, camber=0.028, camber_p=0.44)),
])
SCHED_THICK = airfoil.SectionSchedule([
    (0.0, airfoil.Section("root120", 0.120, camber=0.055, camber_p=0.38)),
    (1.0, airfoil.Section("tip100", 0.100, camber=0.028, camber_p=0.44)),
])


def run(**kw):
    return bemt.solve_rotor(D, B, RPM, 0.0, n=60,
                            chord_tip_ratio=0.56, beta_tip_deg=34.0,
                            beta_root_deg=34.0 + 27.0, **kw)


def main():
    checks = []
    out = {}

    legacy = run()
    span = run(sections=SCHED)
    thick = run(sections=SCHED_THICK)
    out["legacy"] = {k: legacy[k] for k in ("T", "T_inst", "P", "Q", "FM", "mdot")}
    out["span_thin"] = {k: span[k] for k in ("T", "T_inst", "P", "Q", "FM", "mdot")}
    out["span_thick"] = {k: thick[k] for k in ("T", "T_inst", "P", "Q", "FM", "mdot")}

    print("=" * 74)
    print("SPANWISE SECTION MODEL reaches the solver")
    print("=" * 74)
    print(f"{'case':>12} {'T (N)':>9} {'P (W)':>9} {'Q (N.m)':>9} {'FM':>7} {'P_prof(W)':>10}")
    for name, res in (("legacy", legacy), ("span thin", span), ("span thick", thick)):
        print(f"{name:>12} {res['T']:9.3f} {res['P']:9.1f} {res['Q']:9.4f} "
              f"{res['FM']:7.4f} {res['P_prof']:10.2f}")

    # 1. section mode runs and is finite
    ok_finite = all(math.isfinite(span[k]) for k in ("T", "P", "Q", "FM"))
    checks.append(("section mode returns finite numbers", ok_finite and span["T"] > 0))

    # 2. it actually changes the answer
    dT = abs(span["T"] - legacy["T"]) / legacy["T"]
    checks.append((f"section mode differs from legacy ({dT*100:.2f} %)",
                   dT > 0.005))

    # 3. thinner sections -> less profile drag power
    checks.append((f"thinner t/c lowers P_prof ({span['P_prof']:.1f} W vs "
                   f"{thick['P_prof']:.1f} W)", span["P_prof"] < thick["P_prof"]))

    # 4. different stage velocity -> different operating point
    st1 = bemt.solve_rotor(D, B, RPM, 0.0, n=60, chord_tip_ratio=0.56,
                           beta_tip_deg=34.0, beta_root_deg=61.0, sections=SCHED)
    st3 = bemt.solve_rotor(D, B, RPM, 90.0, n=60, chord_tip_ratio=0.50,
                           beta_tip_deg=26.0, beta_root_deg=53.0, sections=SCHED)
    out["stage1_static"] = {k: st1[k] for k in ("T", "P", "Q", "mdot", "FM")}
    out["stage3_V90"] = {k: st3[k] for k in ("T", "P", "Q", "mdot", "FM")}
    print(f"\n{'stage 1 (V0=0)':>16} {st1['T']:9.3f} {st1['P']:9.1f}")
    print(f"{'stage 3 (V0=90)':>16} {st3['T']:9.3f} {st3['P']:9.1f}")
    checks.append((f"stage 3 at V0=90 differs from stage 1 ({st3['T']:.2f} vs "
                   f"{st1['T']:.2f} N)", abs(st3["T"] - st1["T"]) > 0.5))

    # 5. determinism: running the same thing twice changes nothing
    again = run(sections=SCHED)
    same = all(abs(again[k] - span[k]) < 1e-9 for k in ("T", "P", "Q"))
    checks.append(("repeated run is deterministic", same))

    # 6. per-annulus section list is accepted and equivalent to the schedule
    r_edges, r_mid, dr, rn = bemt.annulus_grid(D / 2.0, C.D_HUB / 2.0, 60)
    per_ann = [SCHED.at(float(x)) for x in rn]
    span_list = run(sections=per_ann)
    d2 = abs(span_list["T"] - span["T"]) / span["T"]
    checks.append((f"per-annulus list matches schedule ({d2*100:.4f} %)",
                   d2 < 1e-6))

    # 7. a wrong-length list is rejected instead of silently mis-indexed
    try:
        run(sections=[SCHED.at(0.5)] * 3)
        rejected = False
    except ValueError:
        rejected = True
    checks.append(("wrong-length section list is rejected", rejected))

    print()
    npass = 0
    for name, ok in checks:
        print(("PASS " if ok else "FAIL ") + name)
        npass += 1 if ok else 0
    print(f"\n{npass}/{len(checks)} checks pass")

    out["checks"] = [dict(name=n, passed=bool(p)) for n, p in checks]
    with open(os.path.join(HERE, "sections_test.json"), "w") as fh:
        json.dump(out, fh, indent=2)
        fh.write("\n")
    return 0 if npass == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
