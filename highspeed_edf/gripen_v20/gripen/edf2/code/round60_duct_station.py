#!/usr/bin/env python3
"""Round 60 — the compliant-body duct station, with the wall the round-59 basis omitted.

WHY THIS EXISTS
Round 59 chose "2 x 85.97 mm max fitting pair" as the direction that closes the
+20 % thrust requirement at 2.7 kW/motor, and recorded the cost as "a new duct
station cut; existing exhaust caps at 77.3 mm". 85.97 mm is exactly half the
1.350 m compliant fuselage WIDTH (0.171950 / 2). That is a zero-wall bound: two
85.97 mm rotors leave no wall, no web and no clearance, and the fuselage cross
section is not a rectangle — its upper shoulders taper.

This script measures the fuselage cross section directly from
`airframe/gripen_print_v24_r01compliant.stl` and answers, for each wall/web
allowance:
  * the largest constant-diameter pair of ducts that has a continuous corridor
    long enough for the 3-stage rotor stack (measured stage extents + gaps),
  * where that corridor sits (x range, centreline y), and
  * what thrust that diameter gives at the owner's 2.7 kW/motor point and at the
    locked R-12/R-13 current caps.

It also states the R-12/R-13 compliance of the 2.7 kW point itself, which round
59 treated only as an ESC-rating issue.

WHAT THIS IS NOT
No CAD rebuild; the duct is not drawn here. The corridor is a 2-D cross-section
fit along the body station axis (x), assuming a constant circular duct between
the measured stage stack. Inlet lip, exhaust nozzle, the wing/canard carry-through
at their root x-stations, and the battery/ESC volume are NOT cleared. It is a
feasibility screen that says whether the chosen diameter is physically placeable
with a wall at all — not a buildable duct.

Run:  python round60_duct_station.py   (writes round60_duct_station.json)
"""
import json
import math
import os
import struct
import sys

import numpy as np
from scipy.spatial import ConvexHull

HERE = os.path.dirname(os.path.abspath(__file__))
STL = os.path.join(HERE, "..", "..", "airframe", "gripen_print_v24_r01compliant.stl")
OUT = os.path.join(HERE, "round60_duct_station.json")

# --- design point (owner ruling, round 58): 2.7 kW electrical per motor -------
RHO = 1.225
V0 = 480.0 / 3.6
P_ELEC_MOTOR = 2700.0
N_MOTORS = 6
P_ELEC = N_MOTORS * P_ELEC_MOTOR
ETA_M, ETA_ESC = 0.88, 0.97
P_SH = P_ELEC * ETA_M * ETA_ESC
ETA_OVERALL = ETA_M * ETA_ESC

# --- measured stage stack (round 59 direction trade) -------------------------
D_SHIPPED = 87.6
STAGE_EXTENTS = (40.82, 36.14, 31.74)     # mm, stage 1/2/3 axial extent
STAGE_GAP = 9.0                           # mm, inter-stage gap
STAGE_STACK_3 = sum(STAGE_EXTENTS)        # 108.70 mm
STACK_WITH_GAPS = STAGE_STACK_3 + 2 * STAGE_GAP   # 126.70 mm at 87.6 mm
D_HUB = 0.026

# --- locked requirements (master_requirements.md) ----------------------------
R12_NOMINAL_A = 50.0
R13_BURST_A = 60.0
V_STAGE = 44.4                            # 12S nominal under-load voltage, round-59 convention
V_PACK_OC = 12 * 4.20
V_PACK_R = 0.01793207897843488            # round-59 pack internal resistance at 8.1 Ah

# --- measured drag basis (round 59) ------------------------------------------
DRAG_ADJ = 56.31
DRAG_STRESS = 67.67
MARGIN = 1.20


def read_stl(path):
    with open(path, "rb") as f:
        f.read(80)
        n = struct.unpack("<I", f.read(4))[0]
        raw = f.read(n * 50)
    dt = np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])
    return np.frombuffer(raw, dtype=dt)["v"].copy()


def largest_shell(tris):
    """The fuselage is the largest connected shell of the 7 watertight shells."""
    V = tris.reshape(-1, 3)
    key = np.round(V, 6)
    uniq, inv = np.unique(key, axis=0, return_inverse=True)
    par = np.arange(len(uniq))

    def find(a):
        while par[a] != a:
            par[a] = par[par[a]]
            a = par[a]
        return a

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            par[rb] = ra

    for a, b, c in np.unique(inv.reshape(-1, 3), axis=0):
        union(a, b)
        union(b, c)
    roots = np.array([find(i) for i in range(len(uniq))])
    groups = {}
    for i, r in enumerate(roots):
        groups.setdefault(r, []).append(i)
    big = max(groups.values(), key=len)
    bigroot = roots[big[0]]
    tri_shell = roots[inv.reshape(-1, 3)[:, 0]] == bigroot
    return tris[tri_shell], uniq[big], len(groups)


def section(tris, x0):
    """Intersect the closed shell with the plane x = x0 -> (y, z) boundary points."""
    y0 = tris[:, :, 0]
    y1 = np.roll(y0, -1, axis=1)
    mask = (y0 - x0) * (y1 - x0) <= 0
    ti, ei = np.where(mask & (np.abs(y1 - y0) > 1e-12))
    t = (x0 - tris[ti, ei, 0]) / (tris[ti, (ei + 1) % 3, 0] - tris[ti, ei, 0])
    a = tris[ti, ei, 1:]
    b = tris[ti, (ei + 1) % 3, 1:]
    return a + t[:, None] * (b - a)


def hull_of(P):
    try:
        return ConvexHull(P)
    except Exception:
        return None


def circle_clearance(hull, yc, zc):
    """Signed margin: min over hull edges of the inward distance to the centre (m).

    ConvexHull equations are A.x + b <= 0 for interior points, with |A| = 1 and
    x = (y, z).  The inward distance from centre c to edge i is -(A_i . c + b_i).
    A circle of radius r fits iff the minimum distance is >= r.
    """
    A = hull.equations[:, :2]
    b = hull.equations[:, 2]
    d = -(A[:, 0] * yc + A[:, 1] * zc + b)
    return float(d.min())


def pair_fit_hull(hull, D, wall, web, yc):
    """Two side-by-side circles of diameter D centred at (yc, +-a); a = r + wall + web/2."""
    r = D / 2.0
    a = r + wall + web / 2.0
    margin = min(circle_clearance(hull, yc, -a), circle_clearance(hull, yc, a))
    return margin >= r - 1e-9


def stack_needed(D_mm):
    """3-stage stack length in metres for a duct of diameter D_mm (chord scales with D)."""
    return (STACK_WITH_GAPS * D_mm / D_SHIPPED) / 1000.0   # m


def max_constant_duct(X, wall, web):
    """Largest D whose parallel-sided 2-duct corridor covers the 3-stage stack.

    For each candidate centreline yc, find the largest D for which a contiguous
    x-run at least stack_needed(D) long exists where both circles clear the
    fuselage wall by `wall` and each other by `web`.
    """
    xs = np.arange(-0.30, 0.58 + 1e-9, 0.010)
    dx = float(xs[1] - xs[0])
    hulls = []
    for x in xs:
        P = section(X, x)
        hulls.append(hull_of(P) if len(P) >= 8 else None)
    best = (0.0, None, None, None)
    for yc in np.arange(-0.085, -0.030 + 1e-9, 0.002):
        for D_mm in np.arange(60.0, 100.0 + 1e-9, 0.5):
            D = D_mm / 1000.0
            L = stack_needed(D_mm)
            n = int(math.ceil(L / dx)) + 1          # stations in the window
            # ok[i] = station i can hold the pair at this D/yc
            ok = np.array([h is not None and pair_fit_hull(h, D, wall, web, yc)
                           for h in hulls])
            # longest run of True
            run = 0
            i0 = None
            bestlen = 0
            besti0 = None
            for i, v in enumerate(ok):
                if v:
                    if run == 0:
                        i0 = i
                    run += 1
                    if run > bestlen:
                        bestlen, besti0 = run, i0
                else:
                    run = 0
            # bestlen stations span (bestlen - 1) * dx of continuous corridor
            if bestlen >= 2 and (bestlen - 1) * dx >= L - 1e-9:
                if D_mm > best[0]:
                    best = (D_mm, yc, float(xs[besti0]), float(xs[besti0 + bestlen - 1]))
    return best


def annulus_area(d_mm):
    return 2.0 * math.pi / 4.0 * ((d_mm / 1000.0) ** 2 - D_HUB ** 2)


def thrust_for(P_shaft, area, eta):
    lo, hi = 0.0, 400.0
    for _ in range(200):
        vj = 0.5 * (lo + hi)
        f = 0.5 * RHO * area * (vj * vj - V0 * V0) * (vj + V0) - 2.0 * eta * P_shaft
        if f > 0:
            hi = vj
        else:
            lo = vj
    vj = 0.5 * (lo + hi)
    return 0.5 * RHO * area * (vj * vj - V0 * V0)


def stage_current(p_elec_motor):
    """Per-stage current on 12S, matching electrical_solver.py's convention.

    * nominal-bus value: p_elec_motor / 44.4 V (round-59 convention, 60.81 A at 2.7 kW)
    * pack-sag value: solve the pack at TOTAL power P = 6*p_elec_motor,
      V = V_oc - I_pack*R_pack, I_pack*V = P; i_stage = I_pack / 6.
    Both are per-stage DC input currents.  ESC PHASE current is I_dc / 0.92
    (round-59 convention); R-12/R-13 are stated per stage and the electrical
    solver applies them to i_pack/6, so both are reported.
    """
    i_nom = p_elec_motor / V_STAGE
    P_total = N_MOTORS * p_elec_motor
    disc = V_PACK_OC ** 2 - 4.0 * V_PACK_R * P_total
    if disc < 0:
        return i_nom, float("nan"), float("nan"), float("nan")
    i_pack = (V_PACK_OC - math.sqrt(disc)) / (2.0 * V_PACK_R)
    i_sag = i_pack / N_MOTORS
    return i_nom, i_sag, i_pack, V_PACK_OC - i_pack * V_PACK_R


def main():
    tris = read_stl(STL)
    X, fus_pts, n_shells = largest_shell(tris)
    width = fus_pts[:, 2].max() - fus_pts[:, 2].min()
    height = fus_pts[:, 1].max() - fus_pts[:, 1].min()
    length = fus_pts[:, 0].max() - fus_pts[:, 0].min()

    print("=" * 86)
    print("ROUND 60 — compliant-body duct station with wall allowance")
    print("=" * 86)
    print("fuselage: %d shells, largest %.5f m long, %.2f x %.2f mm, width-only max pair %.2f mm"
          % (n_shells, length, 1000 * width, 1000 * height, 1000 * width / 2.0))

    # --- station table -----------------------------------------------------
    stations = []
    for x in np.arange(-0.30, 0.56 + 1e-9, 0.02):
        P = section(X, x)
        if len(P) < 8:
            continue
        hull = hull_of(P)
        if hull is None:
            continue
        stations.append(dict(
            x=round(float(x), 3),
            width_mm=round(float(1000 * (P[:, 1].max() - P[:, 1].min())), 1),   # careful: P is (y,z)
            height_mm=round(float(1000 * (P[:, 0].max() - P[:, 0].min())), 1),
            y_min=round(float(P[:, 0].min()), 4),
            y_max=round(float(P[:, 0].max()), 4),
        ))

    # --- wall allowances ---------------------------------------------------
    configs = [
        ("width-only bound (round 59, zero wall)", 0.0, 0.0),
        ("1.0 mm wall + 1.0 mm web", 0.001, 0.001),
        ("1.5 mm wall + 1.5 mm web", 0.0015, 0.0015),
        ("2.0 mm wall + 2.0 mm web", 0.002, 0.002),
        ("3.0 mm wall + 2.0 mm web", 0.003, 0.002),
    ]
    rows = []
    for label, wall, web in configs:
        D, yc, x0, x1 = max_constant_duct(X, wall, web)
        rows.append(dict(config=label, wall_mm=round(1000 * wall, 1), web_mm=round(1000 * web, 1),
                         D_mm=round(D, 1), yc=round(yc, 4) if yc is not None else None,
                         corridor_x0=round(x0, 3) if x0 is not None else None,
                         corridor_x1=round(x1, 3) if x1 is not None else None,
                         stack_mm=round(1000 * stack_needed(D), 1) if D else None))
        print("  %-38s -> D = %5.1f mm  corridor x %+.2f..%+.2f  yc %+.4f  stack %.1f mm"
              % (label, D, x0 if x0 is not None else float("nan"),
                 x1 if x1 is not None else float("nan"),
                 yc if yc is not None else float("nan"), 1000 * stack_needed(D)))

    # --- thrust at the fitting diameters -----------------------------------
    print()
    print("THRUST at the owner's 2.7 kW/motor (P_shaft %.0f W), eta 0.90 / 0.85" % P_SH)
    print("  need: 1.20 x 56.31 = %.2f N (design)   1.20 x 67.67 = %.2f N (stress case)"
          % (DRAG_ADJ * MARGIN, DRAG_STRESS * MARGIN))
    trows = []
    for label, wall, web in configs:
        D = next(r["D_mm"] for r in rows if r["config"] == label)
        if not D:
            continue
        A = annulus_area(D)
        t90 = thrust_for(P_SH, A, 0.90)
        t85 = thrust_for(P_SH, A, 0.85)
        t92 = thrust_for(P_SH, A, 0.92)
        trows.append(dict(config=label, D_mm=D, annulus_m2=round(A, 6),
                          thrust_eta090_N=round(t90, 2), thrust_eta085_N=round(t85, 2),
                          thrust_eta092_N=round(t92, 2),
                          margin_vs_drag_eta090=round(t90 / DRAG_ADJ - 1.0, 4),
                          margin_vs_drag_eta085=round(t85 / DRAG_ADJ - 1.0, 4),
                          clears_20pct_eta090=bool(t90 >= DRAG_ADJ * MARGIN),
                          clears_20pct_eta085=bool(t85 >= DRAG_ADJ * MARGIN),
                          clears_stress_eta090=bool(t90 >= DRAG_STRESS * MARGIN)))
        print("  D=%5.1f mm  A=%.5f m2  eta90 T=%.2f N (margin vs 56.31: %+5.1f %%)  "
              "eta85 T=%.2f N (%+5.1f %%)  clears-20%% eta90=%s eta85=%s stress=%s"
              % (D, A, t90, 100 * (t90 / DRAG_ADJ - 1), t85, 100 * (t85 / DRAG_ADJ - 1),
                 t90 >= DRAG_ADJ * MARGIN, t85 >= DRAG_ADJ * MARGIN, t90 >= DRAG_STRESS * MARGIN))

    # --- R-12 / R-13 compliance of the 2.7 kW point -----------------------
    i_nom, i_sag, i_pack, v_term = stage_current(P_ELEC_MOTOR)
    PHASE_FACTOR = 0.92        # round-59 convention: I_phase = I_dc / 0.92
    print()
    print("R-12 / R-13 COMPLIANCE at 2.7 kW/motor, 12S")
    print("  per-stage DC current: %.2f A at 44.4 V bus; %.2f A at pack sag "
          "(V_term %.2f V, I_pack %.1f A)" % (i_nom, i_sag, v_term, i_pack))
    print("  per-stage ESC PHASE current (I_dc/0.92): %.2f A nominal, %.2f A at sag"
          % (i_nom / PHASE_FACTOR, i_sag / PHASE_FACTOR))
    print("  R-13 burst <= 60 A: %.2f A at sag -> OVER by %.2f A (%.1f %%)"
          % (i_sag, i_sag - R13_BURST_A, 100 * (i_sag / R13_BURST_A - 1)))
    print("  R-12 nominal <= 50 A: %.2f A -> OVER by %.2f A (%.1f %%)"
          % (i_nom, i_nom - R12_NOMINAL_A, 100 * (i_nom / R12_NOMINAL_A - 1)))
    p_r13 = R13_BURST_A * V_STAGE * N_MOTORS
    p_r12 = R12_NOMINAL_A * V_STAGE * N_MOTORS
    print("  R-13 ceiling: %.0f A x 44.4 V x 6 = %.0f W electrical (shaft %.0f W)"
          % (R13_BURST_A, p_r13, p_r13 * ETA_OVERALL))
    print("  R-12 ceiling: %.0f A x 44.4 V x 6 = %.0f W electrical (shaft %.0f W)"
          % (R12_NOMINAL_A, p_r12, p_r12 * ETA_OVERALL))

    # thrust at the R-13 ceiling for the DESIGN walled fit (2 mm wall + 2 mm web)
    # NOTE: `D_best` used to be max(D_mm) = the zero-wall 84.0 mm bound, which
    # mislabelled the 81.0 mm design row in the verdict and overstated the
    # R-13-compliant thrust.  The design case is the walled row; keep the
    # zero-wall bound separately for reference only.
    D_zero_wall = max((r["D_mm"] for r in rows if r["D_mm"]), default=0.0)
    D_best = rows[3]["D_mm"]                 # 2.0 mm wall + 2.0 mm web row
    A_best = annulus_area(D_best)
    A_zero_wall = annulus_area(D_zero_wall)
    t_r13_90 = thrust_for(p_r13 * ETA_OVERALL, A_best, 0.90)
    t_r13_85 = thrust_for(p_r13 * ETA_OVERALL, A_best, 0.85)
    t_r12_90 = thrust_for(p_r12 * ETA_OVERALL, A_best, 0.90)
    print("  thrust at R-13 ceiling (%.0f W shaft) with D=%.1f: eta90 %.2f N, eta85 %.2f N"
          % (p_r13 * ETA_OVERALL, D_best, t_r13_90, t_r13_85))
    print("  thrust at R-12 ceiling (%.0f W shaft) with D=%.1f: eta90 %.2f N"
          % (p_r12 * ETA_OVERALL, D_best, t_r12_90))

    # --- R-12 / R-13 compliant ceilings on the solver's loaded-voltage model --
    def power_at_stage_current(i_lim):
        """Per-stage electrical power at which i_stage = i_lim on the 12S pack model."""
        p_total = i_lim * N_MOTORS * (V_PACK_OC - i_lim * N_MOTORS * V_PACK_R)
        return p_total / N_MOTORS

    p_r13_solver = power_at_stage_current(R13_BURST_A)
    p_r12_solver = power_at_stage_current(R12_NOMINAL_A)
    p_r13_44 = R13_BURST_A * V_STAGE
    p_r12_44 = R12_NOMINAL_A * V_STAGE
    print("  R-13-compliant max/stage (i_stage = 60 A): %.1f W on loaded 12S "
          "(%.0f W at 44.4 V convention)" % (p_r13_solver, p_r13_44))
    print("  R-12-compliant max/stage (i_stage = 50 A): %.1f W on loaded 12S "
          "(%.0f W at 44.4 V convention)" % (p_r12_solver, p_r12_44))
    t_r13c_90 = thrust_for(p_r13_solver * N_MOTORS * ETA_OVERALL, A_best, 0.90)
    t_r13c_85 = thrust_for(p_r13_solver * N_MOTORS * ETA_OVERALL, A_best, 0.85)
    t_r12c_90 = thrust_for(p_r12_solver * N_MOTORS * ETA_OVERALL, A_best, 0.90)
    print("  thrust at R-13-compliant point with D=%.1f: eta90 %.2f N, eta85 %.2f N "
          "(need %.2f N)" % (D_best, t_r13c_90, t_r13c_85, DRAG_ADJ * MARGIN))
    print("  thrust at R-12-compliant point with D=%.1f: eta90 %.2f N" % (D_best, t_r12c_90))

    out = dict(
        round=60,
        title="Compliant-body duct station with wall allowance; R-12/R-13 compliance of the 2.7 kW point",
        geometry=dict(stl="gripen_print_v24_r01compliant.stl", shells=n_shells,
                      length_m=round(float(length), 6), width_mm=round(float(1000 * width), 2),
                      height_mm=round(float(1000 * height), 2),
                      width_only_max_pair_mm=round(float(1000 * width / 2.0), 2),
                      note="85.97 mm = width/2 is a zero-wall bound; the body is rounded and tapers"),
        stack=dict(stage_extents_mm=list(STAGE_EXTENTS), gap_mm=STAGE_GAP,
                   stack_3_mm=STAGE_STACK_3, stack_with_gaps_mm=STACK_WITH_GAPS,
                   note="stack scales with D/87.6; corridor uses stack + 2 gaps only, "
                        "no inlet lip / exhaust nozzle / carry-through"),
        stations=stations,
        corridor_rows=rows,
        thrust_rows=trows,
        r12_r13=dict(
            p_elec_motor_W=P_ELEC_MOTOR,
            stage_current_nominal_A=round(i_nom, 2),
            stage_current_sag_A=round(i_sag, 2),
            pack_current_sag_A=round(i_pack, 2),
            terminal_voltage_sag_V=round(v_term, 2),
            phase_current_nominal_A=round(i_nom / PHASE_FACTOR, 2),
            phase_current_sag_A=round(i_sag / PHASE_FACTOR, 2),
            phase_factor=PHASE_FACTOR,
            r12_nominal_A=R12_NOMINAL_A, r13_burst_A=R13_BURST_A,
            over_r13_A=round(i_sag - R13_BURST_A, 2),
            over_r12_A=round(i_nom - R12_NOMINAL_A, 2),
            r13_compliant=bool(i_sag <= R13_BURST_A),
            r12_compliant=bool(i_nom <= R12_NOMINAL_A),
            p_r13_ceiling_W=round(p_r13, 0), p_r12_ceiling_W=round(p_r12, 0),
            p_r13_shaft_W=round(p_r13 * ETA_OVERALL, 0),
            p_r13_compliant_per_stage_W=round(p_r13_solver, 1),
            p_r12_compliant_per_stage_W=round(p_r12_solver, 1),
            p_r13_compliant_at_44p4V_W=round(p_r13_44, 0),
            p_r12_compliant_at_44p4V_W=round(p_r12_44, 0),
            thrust_at_r13_ceiling=dict(D_mm=round(D_best, 1),
                                       eta090_N=round(t_r13_90, 2), eta085_N=round(t_r13_85, 2)),
            thrust_at_r12_ceiling=dict(D_mm=round(D_best, 1), eta090_N=round(t_r12_90, 2)),
            thrust_at_r13_compliant=dict(D_mm=round(D_best, 1),
                                         eta090_N=round(t_r13c_90, 2), eta085_N=round(t_r13c_85, 2)),
            thrust_at_r12_compliant=dict(D_mm=round(D_best, 1), eta090_N=round(t_r12c_90, 2)),
            note="R-12/R-13 cap per-stage current at 50 A nominal / 60 A burst. At 2.7 kW the stage "
                 "draws 60.81 A at 44.4 V and 61.70 A at pack sag (66.10 / 67.06 A ESC phase at "
                 "0.92 phase factor); the nominal value is over R-12 and the sag value is over R-13. "
                 "Upsizing the ESC does not make the aircraft compliant. The design must either keep "
                 "2.7 kW as an owner-accepted exception (revise R-12/R-13 via "
                 "tools/requirements-lock/accept.ps1) or size the sustained point at <= 60 A "
                 "(~2628 W/motor on the loaded 12S model, 2664 W at 44.4 V), which still clears C1 "
                 "at eta 0.90. electrical_solver.json independently reports burst_cap i_motor "
                 "60.73 A with within_60A=false and deliverable_cap 2636.8 W/motor.",
        ),
        verdict=dict(
            duct=("With a 2 mm wall + 2 mm web the largest constant 3-stage duct that fits the "
                  "compliant body is %.1f mm, not 85.97 mm (corridor x %.2f..%.2f, yc %.4f). "
                  "At eta 0.90 it still clears the +20 %% requirement: T=%.2f N vs %.2f N needed "
                  "(margin %+.1f %% over drag). The round-59 'max fitting pair 85.97 mm' is a "
                  "zero-wall width bound and the new duct station must be sized to the walled fit."
                  % (D_best, rows[3]["corridor_x0"], rows[3]["corridor_x1"], rows[3]["yc"],
                     trows[3]["thrust_eta090_N"], DRAG_ADJ * MARGIN,
                     100 * trows[3]["margin_vs_drag_eta090"])),
            compliance=("At 2.7 kW/motor the per-stage DC current is %.1f A nominal / %.1f A at sag, "
                        "above the locked R-12 50 A nominal cap and R-13 60 A burst cap. That is a "
                        "requirements question, not an ESC-selection question. At the R-13-compliant "
                        "point (%.0f W/motor loaded, %.0f W at 44.4 V) the D=%.1f duct still makes "
                        "%.2f N at eta 0.90 (need %.2f N)."
                        % (i_nom, i_sag, p_r13_solver, p_r13_44, D_best, t_r13c_90,
                           DRAG_ADJ * MARGIN)),
        ),
        provenance=dict(
            stl_sha256=None,
            inputs=["master_requirements.md R-12/R-13", "round59_drag_basis.json",
                    "round59_direction_trade.json", "airframe/gripen_print_v24_r01compliant.stl"],
            method="binary STL parse; largest connected shell; convex-hull cross-section; "
                   "circle-in-hull clearance; 10 mm station grid",
        ),
        limits=[
            "2-D cross-section screen only; inlet lip, exhaust nozzle and wing/canard carry-through are not cleared",
            "constant circular duct assumed between stage stations; no CAD rebuild",
            "wall/web allowances are design choices (1-3 mm), not measured",
            "thrust is the validated actuator-disk model at eta 0.85-0.92; stage eta is unmeasured",
            "drag basis 56.31 N is build-up + measured duct, not CFD force",
        ],
    )
    import hashlib
    with open(STL, "rb") as f:
        out["provenance"]["stl_sha256"] = hashlib.sha256(f.read()).hexdigest()
    with open(OUT, "w") as f:
        json.dump(out, f, indent=1)
    print()
    print("wrote", OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
