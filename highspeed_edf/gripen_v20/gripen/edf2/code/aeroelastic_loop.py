"""Two-way aeroelastic closure: the loads twist the structure, the twist moves the loads.

airframe_coupling.trim_solve() is ONE-WAY. It takes the VLM's rigid-aircraft strip
load, applies it to the beam, and reports what the structure does with it. The
load never comes back. That is fine for reporting deflection and stress, but it
cannot produce an aeroelastic equilibrium, and it cannot show washout or
divergence at all -- for those the loop has to close.

WHAT COUPLES, AND WHAT DOES NOT
This closes the loop through TORSION only. Classical strip theory gives two
paths:

  torsion       phi(y) rotates the section, so local incidence moves by phi.
                This is the path that produces divergence and washout, and it
                is the dominant one for a thin foam/PLA wing.

  bending       the slope dw/dy changes incidence only through the sweep angle
                (delta_alpha = -(dw/dy) * sin(Lambda) in the usual form). These
                components are UNSWEPT, so for a straight beam along the span
                with the flow along x, the bending slope tilts the chord in the
                x-y plane and the incidence is unchanged to first order.

So bending is carried for deflection and stress but does not feed back, and that
is stated rather than silently omitted. Adding it would require the sweep of each
component and the duct/body interference, which is a CFD question, not a beam one.

SIGN CONVENTION, VERIFIED NOT ASSUMED
Lift acts at 0.25c, the elastic axis is taken at 0.45c, so the pitching moment is
mz = -q * (0.45 - 0.25) * c and the resulting twist phi is NOSE-DOWN (negative).
Aft elastic axis is the stabilising arrangement, so the loop must show washout:
more lift -> nose-down twist -> less local incidence -> less lift. If the loop
instead grew on the first pass the sign is wrong, and that is what the gate
checks first (case 1: iteration must contract, not grow).
"""

import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import airframe_coupling as AC
import beam_model as B

RELAX = 0.55           # under-relaxation on the twist update
MAX_ITER = 400
# Convergence tolerance on the change in tip twist per pass. 0.002 deg let the
# loop stop after 2-4 passes with the fixed point still off by 8.6e-3 of the
# rigid load, which is a converged-looking answer that is not converged. The
# tolerance has to be tight enough that the fixed-point residual follows it
# down, and 1e-7 deg does that without costing more than a few dozen passes.
TOL_DEG = 1e-7
GROWTH_LIMIT = 2.0     # twist growing this much per pass is divergence, not a slow loop


def local_lift_slope(case):
    """Per-strip dCL/dalpha in 1/rad, from the solved case itself.

    Using cl_local/alpha rather than a fitted slope keeps this consistent with
    the same VLM solution that supplies the loads. At high speed the case alpha
    is ~0.1 deg, so the division is ill-conditioned; the slope is therefore only
    trusted where alpha is above MIN_ALPHA_DEG and is otherwise taken from the
    lowest-speed case, which is the one with real incidence to measure.
    """
    alpha_rad = math.radians(case["alpha_deg"])
    strips = case["strips"]
    if abs(case["alpha_deg"]) >= 0.5:
        return np.array([s["cl_local"] / alpha_rad for s in strips])
    return None


def slope_from_slow_case(load, v_min=10.0):
    """dCL/dalpha per strip from the slowest solved case with usable incidence."""
    best = None
    for c in sorted(load["cases"], key=lambda c: c["V_mps"]):
        if abs(c["n"] - 1.0) > 1e-9:
            continue
        if abs(c["alpha_deg"]) < 3.0:
            continue
        best = c
        break
    if best is None:
        raise RuntimeError("no VLM case has enough incidence to measure a lift slope")
    a = math.radians(best["alpha_deg"])
    return np.array([s["cl_local"] / a for s in best["strips"]]), best["alpha_deg"], best["V_mps"]


def strip_positions(case):
    return np.array([abs(s["y_model_m"]) for s in case["strips"]])


# The VLM table carries ONE strip set and it is the wing's; each component's own
# share is resolved in airframe_coupling.component_share(), which is the single
# owner of that fact. Nothing here should re-derive it.


def solve(name, gm, load, v_mps, n_load=1.0, relax=RELAX, max_iter=MAX_ITER,
          verbose=False):
    """Iterate to a two-way equilibrium for one component at one flight point.

    Returns the converged state, or a record with diverged=True if the twist
    grows instead of settling -- which for a static loop IS divergence, and is
    reported as such rather than as a failure to converge.
    """
    comp = AC.build_component(gm, name)
    x = comp["x"]
    c_at_x = comp["c"]

    cand = [cse for cse in load["cases"] if abs(cse["V_mps"] - v_mps) <= max(1.0, 0.02 * v_mps)]
    if not cand:
        cand = sorted(load["cases"], key=lambda cse: abs(cse["V_mps"] - v_mps))[:2]
    case = min(cand, key=lambda cse: abs(cse["n"] - n_load))
    n_case = float(case.get("n", 1.0)) or 1.0

    x_st, q_base = AC.vlm_strip_load(gm, name, case)
    q_base = q_base * (n_load / n_case)
    ys = strip_positions(case)
    qdyn = case["q_Pa"]

    cla = local_lift_slope(case)
    source = "case"
    if cla is None:
        cla, a_deg, v_used = slope_from_slow_case(load)
        source = "slow case at %.1f m/s, alpha %.3f deg" % (v_used, a_deg)

    # chord and lift slope at the STRUCTURAL stations (the beam's own grid)
    strips_c = np.array([s["span_m"] for s in case["strips"]])
    _ = strips_c
    chord_st = np.interp(x_st, np.sort(ys), np.sort(ys) * 0 + np.interp(np.sort(ys), x, c_at_x))
    cla_st = np.interp(x_st, np.sort(ys), cla[np.argsort(ys)])

    phi_deg = np.zeros_like(x_st)
    hist = []
    diverged = False
    # q_rigid is the load with the structure held straight, and it NEVER changes.
    # The feedback is computed from the current twist and ADDED to q_rigid as an
    # absolute term. Accumulating it into a running q_base double-counts: the
    # fin then drifted to a converged state carrying 0.32x its rigid lift with a
    # twist of 0.0002 deg, which is arithmetically impossible for a linear term
    # and was the tell. A converged result must satisfy q = q_rigid + f(phi)
    # applied once, not q_{n+1} = q_n + f(phi_n).
    q_rigid = q_base.copy()
    for it in range(max_iter):
        mz = -q_base * (0.45 - 0.25) * chord_st
        res = B.solve_beam(x_st, comp["EI"], comp["GJ"], comp["m"], comp["Ip"], q_base, mz)
        phi_new = np.degrees(res["phi"])

        # local incidence change is the twist itself; nose-down is negative, so a
        # stabilising wing reduces lift as it twists
        phi_mix = relax * phi_new + (1.0 - relax) * phi_deg
        q_fb = qdyn * chord_st * cla_st * np.radians(phi_mix)
        q_next = q_rigid + q_fb

        change = np.max(np.abs(phi_new - phi_deg))
        hist.append(float(change))
        if change > GROWTH_LIMIT * max(np.max(np.abs(phi_deg)), 1e-9) and it > 3:
            diverged = True
            phi_deg = phi_new
            break
        phi_deg = phi_new
        q_base = q_next
        if verbose:
            print("  it %2d  dphi %.6f deg  tip %.4f mm  q_tip %.3f N/m"
                  % (it, change, res["w"][-1] * 1000, q_base[-1]))
        if change < TOL_DEG:
            break

    mz = -q_base * (0.45 - 0.25) * chord_st
    res = B.solve_beam(x_st, comp["EI"], comp["GJ"], comp["m"], comp["Ip"], q_base, mz)

    # Residual of the fixed point the loop claims to have solved:
    #     q_applied == q_rigid + qdyn * c * dCL/dalpha * phi
    # measured against the applied load, not against a re-derivation. If the
    # feedback is accumulated instead of applied absolutely, this is large even
    # though the iteration "converged", which is exactly the defect this number
    # exists to expose.
    phi_end = np.radians(np.degrees(res["phi"]))
    q_should = q_rigid + qdyn * chord_st * cla_st * phi_end
    denom = max(float(np.max(np.abs(q_rigid))), 1e-12)
    fp_residual = float(np.max(np.abs(q_base - q_should)) / denom)

    lift = float(np.trapezoid(q_base, x_st) if hasattr(np, "trapezoid") else np.trapz(q_base, x_st))
    lift_rigid = float(np.trapezoid(
        AC.vlm_strip_load(gm, name, case)[1] * (n_load / n_case), x_st)
        if hasattr(np, "trapezoid") else
        np.trapz(AC.vlm_strip_load(gm, name, case)[1] * (n_load / n_case), x_st))

    return dict(
        component=name, V_mps=float(v_mps), n=n_load,
        converged=bool(not diverged and hist and hist[-1] < TOL_DEG),
        diverged=bool(diverged), iterations=len(hist),
        tip_deflection_mm=float(res["w"][-1] * 1000.0),
        tip_twist_deg=float(np.degrees(res["phi"][-1])),
        root_moment_Nm=float(abs(res["reaction_bending_Nm"])),
        lift_N=lift, lift_rigid_N=lift_rigid,
        lift_ratio=(lift / lift_rigid if lift_rigid else None),
        lift_slope_source=source,
        fixed_point_residual=fp_residual,
        relaxation=relax, tol_deg=TOL_DEG,
        history=hist,
        note="torsion-only loop; bending feeds deflection and stress but not "
             "incidence because these components are unswept",
    )


def sweep(gm, load, speeds, name="wing", n_load=1.0, relax=RELAX):
    out = []
    for v in speeds:
        rec = solve(name, gm, load, v, n_load=n_load, relax=relax)
        out.append(rec)
        print("  %-6s %6.1f m/s  n=%.1f  conv %-5s div %-5s  tip %8.4f mm  "
              "twist %8.5f deg  lift x%.5f"
              % (rec["component"], rec["V_mps"], rec["n"],
                 rec["converged"], rec["diverged"], rec["tip_deflection_mm"],
                 rec["tip_twist_deg"], rec["lift_ratio"] or 0.0))
    return out


def main(argv):
    gm = AC.load_json("geometry_measured.json")
    load = AC.load_json("vlm_loads.json")
    speeds = [float(a) for a in argv[1:]] or [15.0, 25.0, 40.0, 60.0, 85.0, 133.33333333333333]

    print("two-way torsion loop, wing")
    rows = sweep(gm, load, speeds, "wing")
    print("two-way torsion loop, canard")
    rows += sweep(gm, load, speeds, "canard")
    print("two-way torsion loop, fin")
    rows += sweep(gm, load, speeds, "fin")

    out = os.path.join(HERE, "aeroelastic_loop.json")
    json.dump(dict(relaxation=RELAX, tol_deg=TOL_DEG, results=rows), open(out, "w"),
              indent=1, default=float)
    print("\nwrote %s" % out)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))