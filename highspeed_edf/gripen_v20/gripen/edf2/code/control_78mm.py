"""CONTROL TEST: does the measured-geometry path reproduce the known-good rotor?

THE SUSPICION
-------------
rotor_of_record.py says the built 92 mm rotor makes 14.22 N of installed thrust
and absorbs 0.162 N.m at 40,115 rpm. The programme's long-standing 78.1 mm
rotor makes 23.71 N and absorbs ~0.46 N.m at 46,000 rpm. A larger rotor at
similar tip speed absorbing a THIRD of the torque is not plausible, so one of
three things is true:

  (a) the 92 mm as-built blade really is poor (pitch badly matched to inflow),
  (b) my section extraction is wrong, or
  (c) the equilibrium solve is wrong.

This script separates them. It runs the SAME extraction + solve path on the
78.1 mm blade (edf2/blade.stl), whose answer is already known from the
project's own solver using its analytic chord/twist schedule:

    T = 30.136 N, P = 2824.4 W, mdot = 0.30306 kg/s at 46,000 rpm, V0 = 0

If the measured path reproduces that, extraction is sound and (a) or (c) holds.
If it does not, extraction is broken and the 92 mm numbers must be withdrawn.

PROVENANCE: NATIVE (both solves run here).
"""

import json
import math
import os
import sys

import numpy as np
import trimesh

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import bemt            # noqa: E402
import blade           # noqa: E402

ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
BLADE_78 = os.path.join(ROOT, "edf2", "blade.stl")

N = 140


def measure(path, n_sections=40):
    """Same extraction as rotor_of_record.py, kept independent so the control
    does not pass merely because it shares a bug with the thing it tests."""
    mesh = trimesh.load(path, force="mesh")
    v = mesh.vertices
    extent = v.max(axis=0) - v.min(axis=0)
    span_axis = int(np.argmax(extent))
    radial = v[:, span_axis]
    sign = +1.0 if abs(float(radial.min())) <= abs(float(radial.max())) else -1.0
    r_vals = sign * radial
    r_lo, r_hi = float(r_vals.min()), float(r_vals.max())

    in_plane = [i for i in range(3) if i != span_axis]
    axial_axis = in_plane[int(np.argmin([extent[a] for a in in_plane]))]
    tangential_axis = [a for a in in_plane if a != axial_axis][0]

    rows = []
    for i in range(n_sections):
        f = (i + 0.5) / n_sections
        rc = r_lo + f * (r_hi - r_lo)
        origin = [0.0, 0.0, 0.0]
        normal = [0.0, 0.0, 0.0]
        origin[span_axis] = sign * rc
        normal[span_axis] = 1.0
        sec = mesh.section(plane_origin=origin, plane_normal=normal)
        if sec is None:
            continue
        pts3 = np.asarray(sec.vertices)
        if len(pts3) < 3:
            continue
        centred = pts3 - pts3.mean(axis=0)
        cov = np.cov(centred.T)
        w, vecs = np.linalg.eigh(cov)
        chord_dir = None
        thick_dir = None
        for j in np.argsort(w)[::-1]:
            cand = vecs[:, j]
            if abs(cand[span_axis]) < 0.9:
                if chord_dir is None:
                    chord_dir = cand
                elif thick_dir is None:
                    thick_dir = cand
        if chord_dir is None:
            continue
        along = centred @ chord_dir
        chord = float(along.max() - along.min())
        thick = float(np.ptp(centred @ thick_dir)) if thick_dir is not None else 0.0
        stagger = math.degrees(
            math.atan2(chord_dir[axial_axis], chord_dir[tangential_axis])
        ) % 180.0
        rows.append(dict(r_mm=rc * 1000.0, chord_mm=chord * 1000.0,
                         thick_mm=thick * 1000.0, stagger_deg=stagger))
    return rows, r_hi


def geom_from(rows, r_tip_m):
    r = np.array([x["r_mm"] for x in rows]) / 1000.0
    chord = np.array([x["chord_mm"] for x in rows]) / 1000.0
    beta = np.radians(np.array([x["stagger_deg"] for x in rows], dtype=float))
    edges, grid_r, dr, rn = bemt.annulus_grid(r_tip_m, r[0], N)
    return (edges, np.interp(grid_r, r, chord), np.interp(grid_r, r, beta)), r


def main():
    print("=" * 68)
    print("CONTROL: measured-geometry path on the KNOWN 78.1 mm rotor")
    print("=" * 68)

    rows, r_tip = measure(BLADE_78)
    print(f"measured {len(rows)} sections, tip radius {r_tip*1000:.2f} mm")
    print("%7s %8s %8s %9s" % ("r_mm", "chord", "thick", "stagger"))
    for x in rows[::5]:
        print("%7.2f %8.2f %8.2f %9.2f"
              % (x["r_mm"], x["chord_mm"], x["thick_mm"], x["stagger_deg"]))

    geom, r = geom_from(rows, r_tip)

    D = blade.DESIGN
    for k in ("D", "B", "rpm", "ctip", "btip"):
        assert k in D, f"blade.DESIGN is missing {k}"

    # --- arm 1: the project's own analytic schedule (the reference) ---
    ref = bemt.solve_rotor(
        D["D"], D["B"], D["rpm"], 0.0, n=N,
        chord_tip_ratio=D["ctip"], beta_tip_deg=D["btip"],
        beta_root_deg=D["btip"] + blade.ROOT_TWIST_ADD,
        duct_K=1.0,
    )

    # --- arm 2: the measured STL geometry, same rpm ---
    meas = bemt.solve_rotor(
        r_tip * 2.0, D["B"], D["rpm"], 0.0, n=N, duct_K=1.0, geom=geom,
    )

    print()
    print("%-28s %10s %10s %8s" % ("", "schedule", "measured", "delta %"))
    for label, key in (("thrust T (N)", "T"),
                       ("installed T_inst (N)", "T_inst"),
                       ("shaft P (W)", "P"),
                       ("torque Q (N.m)", "Q"),
                       ("mdot (kg/s)", "mdot"),
                       ("figure of merit FM", "FM")):
        a, b = ref[key], meas[key]
        pct = (b - a) / a * 100.0 if a else float("nan")
        print("%-28s %10.4f %10.4f %8.2f" % (label, a, b, pct))

    print()
    print("Reference values the project publishes for this rotor at 46,000 rpm:")
    print("  T 30.1360 N, P 2824.444 W, mdot 0.30306 kg/s")
    print("  (edf/rotor_design.json: T 30.13596, P 2824.44414, mdot 0.30306)")

    checks = []
    checks.append(("schedule arm reproduces the published T 30.136 N",
                   abs(ref["T"] - 30.136) / 30.136 < 0.01))
    checks.append(("schedule arm reproduces the published mdot 0.30306",
                   abs(ref["mdot"] - 0.30306) / 0.30306 < 0.01))
    # The control only passes if the measured path lands within 10 % of the
    # schedule. Anything worse means extraction is not trustworthy.
    checks.append(("measured arm within 10 % of schedule T",
                   abs(meas["T"] - ref["T"]) / ref["T"] < 0.10))
    checks.append(("measured arm within 15 % of schedule P",
                   abs(meas["P"] - ref["P"]) / ref["P"] < 0.15))

    print()
    npass = 0
    for name, ok in checks:
        print(("PASS " if ok else "FAIL ") + name)
        npass += 1 if ok else 0
    print(f"\n{npass}/{len(checks)} checks pass")

    verdict = "EXTRACTION SOUND" if npass == len(checks) else "EXTRACTION SUSPECT"
    print(f"\nVERDICT: {verdict}")

    out = dict(
        provenance="NATIVE (control solve)",
        blade_78=os.path.relpath(BLADE_78, ROOT).replace("\\", "/"),
        sections=rows,
        schedule_arm={k: ref[k] for k in ("T", "T_inst", "P", "Q", "mdot", "FM")},
        measured_arm={k: meas[k] for k in ("T", "T_inst", "P", "Q", "mdot", "FM")},
        checks=[dict(name=n, passed=bool(p)) for n, p in checks],
        verdict=verdict,
    )
    with open(os.path.join(HERE, "control_78mm.json"), "w") as fh:
        json.dump(out, fh, indent=2)
    return 0 if npass == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
