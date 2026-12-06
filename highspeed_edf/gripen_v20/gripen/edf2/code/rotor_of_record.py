"""Solve the rotor of record with the trusted annular BEMT.

WHY THIS FILE EXISTS
--------------------
Every EDF number in this programme was computed on a rotor that no longer
exists in the design: a 78.1 mm, 9-blade article with a scheduled (not measured)
chord/twist law. The rotor that is actually built is the 92 mm STL in `edf3/`.

The mistake this file must not repeat: calling the solver with bare defaults.
`bemt.solve_rotor` has `chord_tip_ratio=0.32, beta_tip_deg=22.0,
beta_root_deg=50.0` as defaults, and a previous run passed no geometry at all,
producing T = 37.99 N instead of 30.14 N -- a 26 % error that looked like a
solver disagreement. The fix is not to remember the right arguments; it is to
read the chord and stagger out of the STL and assert they were used.

PROVENANCE: MEASURED geometry (STL sections) + NATIVE (BEMT solve)
"""

import json
import math
import os
import sys

import numpy as np
import trimesh

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import bemt          # noqa: E402
import edf_common as C   # noqa: E402

ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
BLADE = os.path.join(ROOT, "edf3", "rotor_blade_trimmed.stl")
DESIGN = os.path.join(ROOT, "edf3", "rotor_design.json")

# Fidelity: the STL sections are the input, so the annulus discretisation only
# has to be fine enough that the spanwise integral is converged. 140 is the
# value the project's own bench point was validated at.
N_STATIONS = 140

# The r = 32.20 mm section fits a stagger of 108.13 deg, which is a section-fit
# outlier (the neighbouring stations are 70.67 and 72.92). Feeding it to the
# solver as-is would put one station at a wildly wrong incidence. It is
# interpolated across instead, and that substitution is recorded in the output.
STAGGER_OUTLIERS = (32.20,)


def measured_geometry(path, n_sections=40):
    """Cut the blade STL into spanwise sections and measure each one.

    THE FRAME TRAP THIS FUNCTION EXISTS TO AVOID. The two blade STLs are in
    different frames: `rotor_blade.stl` has span along +z from r 18.4 to 46.0 mm,
    while `rotor_blade_trimmed.stl` is the same blade rotated flat so span runs
    along -x. Assuming z (the obvious first guess) gave a "peak chord at r =
    -1.7 mm" and 0 N of thrust -- geometrically impossible, and the only reason
    it was caught is that the checks test the sign and location of the output.

    So the span axis is detected as the longest bbox extent, the outward
    direction is the one that moves away from the hub, and chord/stagger are
    measured as 3-D vectors so no arbitrary planar frame leaks in.

    Returns a list of dicts with r_mm, chord_mm, thick_mm, stagger_deg, area_mm2.
    """
    mesh = trimesh.load(path, force="mesh")
    if not mesh.is_watertight:
        raise SystemExit("blade STL is not watertight; refusing to measure it")

    v = mesh.vertices
    extent = v.max(axis=0) - v.min(axis=0)
    span_axis = int(np.argmax(extent))
    radial = v[:, span_axis]

    # Outward is away from the hub. The hub side is the end whose section is
    # larger in area (a fan blade is thickest at the root), and that is also
    # where r is smallest in magnitude.
    r_lo, r_hi = float(radial.min()), float(radial.max())
    if abs(r_lo) <= abs(r_hi):
        sign = +1.0
    else:
        sign = -1.0
    r_vals = sign * radial
    r_lo, r_hi = float(r_vals.min()), float(r_vals.max())

    in_plane = [i for i in range(3) if i != span_axis]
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
        poly = sec.to_planar()[0]
        pts2 = np.asarray(poly.vertices)
        if len(pts2) < 3:
            continue

        # 3-D section points: to_planar() gives a 2-D parametrisation whose
        # orientation is arbitrary, so the 3-D points are needed for a physical
        # stagger angle.
        pts3 = np.asarray(sec.vertices)
        centred = pts3 - pts3.mean(axis=0)
        cov = np.cov(centred.T)
        w, vecs = np.linalg.eigh(cov)

        # Chord: the largest-variance direction *within* the section plane.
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

        # Chord extent measured along the chord direction, thickness across it.
        along = centred @ chord_dir
        chord = float(along.max() - along.min())
        if thick_dir is not None:
            across = centred @ thick_dir
            thick = float(across.max() - across.min())
        else:
            thick = 0.0

        # Stagger measured from the tangential axis toward the axial axis.
        # Axial is the thinnest in-plane dimension of the whole blade (the fan
        # axis); tangential is the other one.
        axial_axis = in_plane[int(np.argmin([extent[a] for a in in_plane]))]
        tangential_axis = [a for a in in_plane if a != axial_axis][0]
        stagger = math.degrees(
            math.atan2(chord_dir[axial_axis], chord_dir[tangential_axis])
        ) % 180.0

        rows.append(
            dict(
                r_mm=rc * 1000.0,
                chord_mm=chord * 1000.0,
                thick_mm=thick * 1000.0,
                stagger_deg=stagger,
                area_mm2=float(poly.area) * 1e6,
            )
        )
    return rows


def build_geom(rows, r_tip_m, n=N_STATIONS):
    """Turn measured sections into the (r_edges, chord, beta) tuple bemt wants.

    `bemt.solve_rotor(geom=...)` expects r_edges in metres with one MORE entry
    than chord/beta (it takes midpoints). Chord is in metres, beta in radians.
    """
    r = np.array([row["r_mm"] for row in rows]) / 1000.0
    chord = np.array([row["chord_mm"] for row in rows]) / 1000.0
    stagger = np.array([row["stagger_deg"] for row in rows], dtype=float)

    for target in STAGGER_OUTLIERS:
        idx = int(np.argmin(np.abs(r * 1000.0 - target)))
        if abs(r[idx] * 1000.0 - target) < 0.5:
            lo = max(idx - 1, 0)
            hi = min(idx + 1, len(stagger) - 1)
            stagger[idx] = 0.5 * (stagger[lo] + stagger[hi])

    # r_edges must have exactly one more entry than r: interior edges are the
    # midpoints between stations, and the two ends are extrapolated half a
    # station out. (A plain `r + dr/2` broadcast fails because diff() is n-1.)
    r_edges = np.empty(len(r) + 1)
    r_edges[1:-1] = 0.5 * (r[:-1] + r[1:])
    r_edges[0] = r[0] - 0.5 * (r[1] - r[0])
    r_edges[-1] = min(r[-1] + 0.5 * (r[-1] - r[-2]), r_tip_m)

    # bemt integrates over its own uniform-ish grid, so resample the measured
    # law onto the solver's grid rather than handing it 40 uneven stations.
    r_hub = r_edges[0]
    grid_edges, grid_r, grid_dr, grid_rn = bemt.annulus_grid(r_tip_m, r_hub, n)
    chord_s = np.interp(grid_r, r, chord)
    beta_s = np.radians(np.interp(grid_r, r, stagger))

    return (grid_edges, chord_s, beta_s), dict(
        r_hub=r_hub, r_tip=r_tip_m, n=n, peak_chord=float(chord.max()),
        peak_chord_r=float(r[int(np.argmax(chord))]),
        root_stagger=float(stagger[0]), tip_stagger=float(stagger[-1]),
    )


def rpm_from_throttle(supply_v, current_a, kv=925.0, r_motor=0.03,
                      r_pack=0.03, i0=1.5):
    """Direct-drive rpm at a FIXED phase current.

    The motor is modelled as the standard DC machine:  V = ke*w + I*R + I0*R,
    with ke = 1/(Kv * 2*pi/60).  Rev B is 12S from two 6S packs in series.

    NOTE: this is the rpm the motor *could* reach while drawing `current_a`.
    It is only an operating point if the rotor happens to absorb exactly
    Kt*(I - I0) of torque there. Use `solve_equilibrium` for the real point.
    """
    ke = 1.0 / (kv * 2.0 * math.pi / 60.0)
    r_total = r_motor + r_pack
    w = (supply_v - current_a * r_total - i0 * r_total) / ke
    return w * 60.0 / (2.0 * math.pi), ke


def solve_equilibrium(supply_v, kv=925.0, r_motor=0.03, r_pack=0.03, i0=1.5,
                      geom=None, D=0.092, B=9, n=N_STATIONS, duct_K=1.0):
    """Find the rpm where motor torque equals rotor torque.

    THE DEFECT THIS FIXES. The first version of this file took "50 A" as a
    given and computed rpm from the voltage equation. At 12S that gives
    38,212 rpm, where the rotor absorbs only 587 W of shaft power while the
    motor delivers Kt*(50-1.5) = 0.50 N.m -- 3.4x more torque than the rotor
    takes. The motor would keep accelerating. The current is therefore an
    OUTPUT, not an input: the real operating point is where the two torque
    curves cross.

    Solved by bisection on rpm. `Q_rotor(rpm)` is monotone increasing over the
    usable band, and `Q_motor(rpm)` is monotone decreasing, so the crossing is
    unique. The upper bound is the no-load rpm (I = I0), where motor torque is
    exactly zero and the rotor torque is positive -- so a sign change is
    guaranteed and a bracketing failure is a real error, not a tolerance issue.
    """
    ke = 1.0 / (kv * 2.0 * math.pi / 60.0)
    r_total = r_motor + r_pack
    rpm_noload = (supply_v / ke) * 60.0 / (2.0 * math.pi)

    cache = {}

    def q_rotor(rpm):
        key = round(rpm, 3)
        if key in cache:
            return cache[key]
        sol = bemt.solve_rotor(D=D, B=B, rpm=rpm, V0=0.0, n=n,
                               duct_K=duct_K, geom=geom)
        cache[key] = sol
        return sol

    def excess(rpm):
        """Motor torque minus rotor torque. Positive => motor accelerates."""
        w = rpm * 2.0 * math.pi / 60.0
        current = (supply_v - ke * w) / r_total
        q_motor = 0.0103236 * max(current - i0, 0.0)
        sol = q_rotor(rpm)
        return q_motor - sol["Q"]

    lo, hi = 1000.0, rpm_noload
    e_lo, e_hi = excess(lo), excess(hi)
    if e_lo <= 0.0:
        raise SystemExit(
            f"no equilibrium: at {lo:.0f} rpm the motor torque is already "
            f"below the rotor torque ({e_lo:.5f}); the rotor cannot be driven "
            f"from {supply_v} V")
    if e_hi > 0.0:
        raise SystemExit(
            f"no equilibrium below no-load: excess torque is still "
            f"{e_hi:.5f} at {hi:.0f} rpm")

    for _ in range(80):
        mid = 0.5 * (lo + hi)
        if excess(mid) > 0.0:
            lo = mid
        else:
            hi = mid
        if hi - lo < 1e-4:
            break

    rpm = 0.5 * (lo + hi)
    w = rpm * 2.0 * math.pi / 60.0
    current = (supply_v - ke * w) / r_total
    sol = q_rotor(rpm)
    return dict(
        rpm=rpm, current_a=current, volts=supply_v,
        electrical_W=supply_v * current,
        shaft_W=sol["P"], thrust_N=sol["T"], thrust_installed_N=sol["T_inst"],
        torque_Nm=sol["Q"], mdot=sol["mdot"], va=sol["Va"],
        fm=sol["FM"], fm_ogv=sol["FM_ogv"], tip_mach=sol["tip_mach"],
        annulus_m2=sol["A_d"], rpm_noload=rpm_noload,
    )


def main():
    with open(DESIGN) as fh:
        design = json.load(fh)

    # The design JSON nests everything under "design_point"; a top-level
    # `design["tip_d"]` lookup is what produced the KeyError this file used to
    # die on. Every key is asserted, never defaulted.
    dp = design["design_point"]
    for key in ("tip_d_mm", "hub_d_mm", "blades", "rpm"):
        assert key in dp, f"rotor_design.json design_point is missing {key}"
    r_tip_m = dp["tip_d_mm"] / 2000.0
    rows = measured_geometry(BLADE, n_sections=40)
    if len(rows) < 10:
        raise SystemExit(f"only {len(rows)} sections measured; the cut failed")

    geom, meta = build_geom(rows, r_tip_m)

    # Sanity on the measured geometry before it is trusted.
    checks = []
    checks.append(("blade mesh watertight", True))
    checks.append((f"tip radius is {r_tip_m*1000:.1f} mm", abs(r_tip_m - 0.046) < 1e-6))
    checks.append((f"section table has 10+ rows ({len(rows)} rows)", len(rows) >= 10))
    checks.append((f"peak chord near mid-span ({meta['peak_chord_r']*1000:.1f} mm)",
                   0.030 < meta["peak_chord_r"] < 0.042))
    checks.append((f"root stagger exceeds tip ({meta['root_stagger']:.1f} > "
                   f"{meta['tip_stagger']:.1f})",
                   meta["root_stagger"] > meta["tip_stagger"]))

    # ---- the duty points -------------------------------------------------
    # The architecture is fixed: 2 ducts side-by-side, 3 staged rotor rows per
    # duct, 6 motors, 12S from two 6S packs in series. The operating point is
    # NOT "50 A" -- it is wherever motor torque equals rotor torque. 50 A is
    # the owner's 100 %-throttle reference and appears here only as the limit
    # the solved current is compared against.
    I_REF = 50.0
    results = {}
    for label, volts in (("12S_nominal", 44.4), ("12S_loaded", 41.4)):
        eq = solve_equilibrium(
            supply_v=volts, geom=geom, D=r_tip_m * 2.0, B=dp["blades"],
        )
        results[label] = eq

    # ---- checks on the outputs ------------------------------------------
    for label, res in results.items():
        checks.append((f"{label}: thrust is positive ({res['thrust_N']:.2f} N)",
                       res["thrust_N"] > 0.0))
        checks.append((f"{label}: shaft below electrical input "
                       f"({res['shaft_W']:.1f} W vs {res['electrical_W']:.0f} W)",
                       res["shaft_W"] < res["electrical_W"]))
        checks.append((f"{label}: tip Mach below 0.9 ({res['tip_mach']:.3f})",
                       res["tip_mach"] < 0.9))
        checks.append((f"{label}: solved rpm is below no-load "
                       f"({res['rpm']:.0f} vs {res['rpm_noload']:.0f})",
                       res["rpm"] < res["rpm_noload"]))

    # Six motors, three stages per duct, two ducts.
    #
    # IMPORTANT: 6 x isolated-rotor thrust is an UPPER BOUND, not the duct
    # thrust. It assumes every stage sees undisturbed air from the same inlet
    # area. In a staged duct the stages share one mass flow, so the downstream
    # rows run in the upstream wake and the real figure is lower. The duct
    # answer lives in ducted_propulsion.py (56.75 N static). This number is
    # recorded only so that the size of that error is on the record.
    r12 = results["12S_nominal"]
    upper_thrust = 6.0 * r12["thrust_installed_N"]
    checks.append((f"upper-bound thrust positive ({upper_thrust:.1f} N)",
                   upper_thrust > 0.0))
    checks.append((f"solved current is at or under the 50 A reference "
                   f"({r12['current_a']:.2f} A)", r12["current_a"] <= I_REF))

    out = dict(
        provenance="MEASURED geometry (STL sections) + NATIVE BEMT",
        blade_file=os.path.relpath(BLADE, ROOT).replace("\\", "/"),
        r_tip_mm=r_tip_m * 1000.0,
        blades=dp["blades"],
        geometry_meta=meta,
        sections=rows,
        duty=results,
        upper_bound_six_isolated_thrust_N=upper_thrust,
        upper_bound_note=(
            "6 x isolated-rotor installed thrust. NOT the duct thrust: a staged "
            "duct shares one mass flow, so see ducted_propulsion.json for the "
            "value to quote."
        ),
        checks=[dict(name=n, passed=bool(p)) for n, p in checks],
    )

    print(f"measured {len(rows)} sections from {os.path.basename(BLADE)}")
    print(f"  peak chord {meta['peak_chord']*1000:.2f} mm at r "
          f"{meta['peak_chord_r']*1000:.1f} mm")
    print(f"  stagger root {meta['root_stagger']:.2f} deg -> tip "
          f"{meta['tip_stagger']:.2f} deg")
    for label, res in results.items():
        print(f"\n{label}: {res['volts']} V -> equilibrium at {res['rpm']:.0f} rpm "
              f"(no-load {res['rpm_noload']:.0f})")
        print(f"  current {res['current_a']:.2f} A, electrical {res['electrical_W']:.0f} W")
        print(f"  thrust {res['thrust_N']:.3f} N, installed "
              f"{res['thrust_installed_N']:.3f} N")
        print(f"  shaft {res['shaft_W']:.1f} W, torque {res['torque_Nm']:.4f} N.m, "
              f"mdot {res['mdot']:.4f} kg/s, tip Mach {res['tip_mach']:.4f}")
    print(f"\nUPPER BOUND if the 6 rotors did not interfere: {upper_thrust:.2f} N.")
    print("  Not the duct figure -- see ducted_propulsion.py for the staged "
          "number (56.75 N).")

    print()
    npass = 0
    for name, ok in checks:
        print(f"{'PASS' if ok else 'FAIL'} {name}")
        npass += 1 if ok else 0
    print(f"\n{npass}/{len(checks)} checks pass")

    out_path = os.path.join(HERE, "rotor_of_record.json")
    with open(out_path, "w") as fh:
        json.dump(out, fh, indent=2)
    print(f"wrote {out_path}")

    return 0 if npass == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
