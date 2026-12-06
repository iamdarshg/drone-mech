"""ISOLATE the geom-path error with a synthetic control.

The previous control (control_78mm.py) was INVALID as written: it measured
edf2/blade.stl, which spans r = 20.0 .. 43.8 mm, i.e. the 87.6 mm rotor, and then
compared it against the schedule of the 78.1 mm rotor. Two different articles.
The 17.6 % "bias" it reported is that mismatch, not a property of the code.

A control must not depend on my ability to pick the right file. So this one
generates its own ground truth:

  STEP 1  Take the analytic schedule the solver uses anyway
          (chord = ctip*R*chord_schedule(t), beta = beta_root +
          (beta_tip-beta_root)*t**0.72) and solve it. This IS the reference.

  STEP 2  Sample that same schedule into a 40-row "section table" the way
          measurement would, push it through the SAME resample-and-solve path
          used for the STL, and solve again.

  STEP 3  Compare. If step 2 agrees with step 1, the geom path (interp onto the
          annulus grid, r_edges bracketing) is sound and any error in the STL
          numbers lives in the MEASUREMENT, not the plumbing.

That is a real test because it can fail: if the interpolation or the r_edges
construction is wrong, step 2 diverges from step 1.
"""

import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import bemt            # noqa: E402
import blade           # noqa: E402
import edf_common as C  # noqa: E402

N = 140
N_SECTIONS = 40


def schedule_geom(D, B, rpm, ctip, btip, n=N):
    """The analytic geometry solve_rotor builds when geom=None."""
    r_hub = C.D_HUB / 2.0
    r_tip = D / 2.0
    # annulus_grid(R, r_hub, n) -> (r_edges, r_mid, dr, r_normalised)
    edges, mid, dr, rn = bemt.annulus_grid(r_tip, r_hub, n)
    t = (mid - r_hub) / (r_tip - r_hub)
    chord = ctip * r_tip * np.array([C.chord_schedule(x) for x in t])
    beta_root = math.radians(btip + blade.ROOT_TWIST_ADD)
    beta_tip = math.radians(btip)
    beta = beta_root + (beta_tip - beta_root) * t ** 0.72
    return edges, chord, beta, r_hub, r_tip, t


def rows_from_law(edges, chord, beta, r_hub, r_tip, n_rows=N_SECTIONS):
    """Sample the analytic law into rows the way a measurement would report."""
    r = 0.5 * (edges[:-1] + edges[1:])
    rows = []
    for i in range(n_rows):
        f = (i + 0.5) / n_rows
        rr = r_hub + f * (r_tip - r_hub)
        c = float(np.interp(rr, r, chord))
        b = float(np.interp(rr, r, beta))
        rows.append(dict(r_mm=rr * 1000.0, chord_mm=c * 1000.0,
                         thick_mm=2.0, stagger_deg=math.degrees(b)))
    return rows


def geom_from_rows(rows, r_tip_m, n=N):
    """The same conversion rotor_of_record.py performs on measured rows."""
    r = np.array([x["r_mm"] for x in rows]) / 1000.0
    chord = np.array([x["chord_mm"] for x in rows]) / 1000.0
    beta = np.radians(np.array([x["stagger_deg"] for x in rows], dtype=float))
    edges, grid_r, dr, rn = bemt.annulus_grid(r_tip_m, r[0], n)
    return (edges, np.interp(grid_r, r, chord), np.interp(grid_r, r, beta))


def main():
    D = blade.DESIGN
    for k in ("D", "B", "rpm", "ctip", "btip"):
        assert k in D, f"blade.DESIGN missing {k}"

    print("=" * 68)
    print("SYNTHETIC CONTROL: does the geom plumbing reproduce the schedule?")
    print("=" * 68)
    print(f"rotor: D {D['D']*1000:.2f} mm, {D['B']} blades, {D['rpm']:.0f} rpm")
    print(f"       ctip {D['ctip']}, btip {D['btip']} deg, "
          f"root twist +{blade.ROOT_TWIST_ADD} deg")

    # STEP 1: reference -- the schedule the solver builds itself.
    ref = bemt.solve_rotor(
        D["D"], D["B"], D["rpm"], 0.0, n=N,
        chord_tip_ratio=D["ctip"], beta_tip_deg=D["btip"],
        beta_root_deg=D["btip"] + blade.ROOT_TWIST_ADD, duct_K=1.0,
    )

    # STEP 2: same law, round-tripped through the section-table -> geom path.
    edges, chord, beta, r_hub, r_tip, t = schedule_geom(
        D["D"], D["B"], D["rpm"], D["ctip"], D["btip"])
    rows = rows_from_law(edges, chord, beta, r_hub, r_tip)
    geom = geom_from_rows(rows, r_tip)

    meas = bemt.solve_rotor(
        r_tip * 2.0, D["B"], D["rpm"], 0.0, n=N, duct_K=1.0, geom=geom,
    )

    print()
    print("%-26s %10s %10s %8s" % ("", "schedule", "round-trip", "delta %"))
    for label, key in (("thrust T (N)", "T"),
                       ("installed T_inst (N)", "T_inst"),
                       ("shaft P (W)", "P"),
                       ("torque Q (N.m)", "Q"),
                       ("mdot (kg/s)", "mdot"),
                       ("figure of merit FM", "FM")):
        a, b = ref[key], meas[key]
        pct = (b - a) / a * 100.0 if a else float("nan")
        print("%-26s %10.4f %10.4f %8.2f" % (label, a, b, pct))

    checks = []
    for key, tol in (("T", 1.0), ("P", 1.0), ("mdot", 1.0), ("Q", 1.0)):
        d = abs(meas[key] - ref[key]) / abs(ref[key]) * 100.0
        checks.append((f"round-trip {key} within {tol:.1f} % ({d:.2f} %)", d <= tol))

    print()
    npass = 0
    for name, ok in checks:
        print(("PASS " if ok else "FAIL ") + name)
        npass += 1 if ok else 0
    print(f"\n{npass}/{len(checks)} checks pass")

    verdict = ("GEOM PLUMBING SOUND -- errors in the STL numbers come from the "
               "measurement, not the resample" if npass == len(checks)
               else "GEOM PLUMBING BROKEN")
    print(f"\nVERDICT: {verdict}")

    out = dict(
        provenance="NATIVE (synthetic control, no measured geometry)",
        rotor=dict(D_mm=D["D"] * 1000, B=D["B"], rpm=D["rpm"],
                   ctip=D["ctip"], btip_deg=D["btip"]),
        schedule_arm={k: ref[k] for k in ("T", "T_inst", "P", "Q", "mdot", "FM")},
        roundtrip_arm={k: meas[k] for k in ("T", "T_inst", "P", "Q", "mdot", "FM")},
        checks=[dict(name=n, passed=bool(p)) for n, p in checks],
        verdict=verdict,
    )
    with open(os.path.join(HERE, "control_synthetic.json"), "w") as fh:
        json.dump(out, fh, indent=2)
        fh.write("\n")
    return 0 if npass == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
