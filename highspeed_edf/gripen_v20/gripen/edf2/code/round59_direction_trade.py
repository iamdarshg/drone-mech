#!/usr/bin/env python3
"""ROUND 59: DIRECTION TRADE at 6 x 2700 W (16.2 kW electrical, 12S, 480 km/h).

Question: among the candidate fan directions (2-duct 3-stage pairs and single-duct
6-stage alternatives), which one fits best at the 2.7 kW/motor design point, and
what does it need to close the +20% thrust criterion (T >= 1.20 x drag) at
480 km/h?

METHOD (same validated actuator-disk model as round58_design_revision.py):
    T = mdot (Vj - V0),  mdot = rho A (V0 + Vj)/2
    P_jet = mdot (Vj^2 - V0^2)/2,  P_shaft = P_jet / eta
Solve 0.5 rho A (Vj^2 - V0^2)(Vj + V0) = 2 eta P_shaft for Vj, then T.
A is the REAL annulus: n_ducts * pi/4 * (D^2 - D_hub^2), D_hub = 26 mm.

WHAT IS NEW vs ROUND 58:
  * Real annulus area (round 58 used the full disk pi/4 D^2, overstating area).
  * Geometry fit against the ADJUDICATED compliant airframe (round59_drag_basis):
    fuselage 171.95 x 139.31 mm; max side-by-side pair 2 x 85.97 mm; max single
    duct 139.3 mm (height-limited); existing exhaust caps a duct at 77.3 mm.
  * Stage stack vs duct length: the measured 3-stage rotor stack is 108.70 mm
    (126.70 mm with 9 mm gaps) while the round-38 duct is 54.08 mm long.  Every
    direction needs the duct lengthened; a single-duct 6-stage machine needs
    roughly twice the stack.
  * ESC gate: 2700 W / 44.4 V = 60.81 A bus, per-phase RMS I_dc/0.92 = 66.10 A
    (67.06 A at pack sag) against the 60 A/phase burst rating.
  * Structural/flutter flag: tip Mach limits rpm ~ 1/D; torque ~ 1/rpm ~ D;
    root bending moment of geometrically scaled blades rises ~ D^2.
  * Drag sensitivity over FIVE admissible bases (the four in the brief plus the
    adjudicated compliant design value 56.31 N).

ANALYTICAL ONLY.  No CFD, no new solver run, no blade design claimed.  The drag
bases are inherited numbers (some measured, some built up); they are sensitivity
columns, not a validated 480 km/h polar.

Output: round59_direction_trade.json + console table.  Exit 0.
"""
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "round59_direction_trade.json")

# --- design point (owner ruling, round 58) ---------------------------------
RHO = 1.225
V0 = 480.0 / 3.6                  # m/s
P_ELEC_MOTOR = 2700.0             # W electrical per motor
N_MOTORS = 6
P_ELEC = N_MOTORS * P_ELEC_MOTOR  # 16200 W
ETA_M, ETA_ESC = 0.88, 0.97
P_SH = P_ELEC * ETA_M * ETA_ESC   # 13828.32 W shaft
ETA_OVERALL = ETA_M * ETA_ESC     # 0.8536
LOSS_PER_MOTOR = P_ELEC_MOTOR * (1.0 - ETA_OVERALL)   # 395.28 W
MARGIN = 1.20

# --- geometry (round59_drag_basis.json measured from the compliant STL) -----
FUS_W = 0.171950                 # m, compliant fuselage width at x = -0.125
FUS_H = 0.139308                 # m, compliant fuselage height at x = -0.125
D_HUB = 0.026                    # m, 26 mm hub
D_SHIPPED = 87.6                 # mm, measured stage1_rotor.stl
MAX_PAIR_D = FUS_W * 1000.0 / 2.0        # 85.975 mm -> quoted 85.97
MAX_SINGLE_D = FUS_H * 1000.0            # 139.308 mm -> quoted 139.3
EXISTING_EXHAUST_CAP = 77.3      # mm, scaled existing exhaust station (1.596 m body)
DUCT_LEN_CURRENT = 54.08         # mm, round-38 measured duct (138.04 mm OD)
DUCT_LEN_131 = 83.58             # mm, round-42 lengthened duct (131.91 mm fan)
STAGE_EXTENTS = (40.82, 36.14, 31.74)   # mm, stage1/2/3 axial extent (measured)
STAGE_GAP = 9.0                  # mm, render_stages.py inter-stage gap
STAGE_STACK_3 = sum(STAGE_EXTENTS)                 # 108.70 mm
STAGE_STACK_3_GAPS = STAGE_STACK_3 + 2 * STAGE_GAP  # 126.70 mm (two inter-stage gaps)

# --- tip Mach anchors (measured, not invented) ------------------------------
# coupled_design_480.json / ceiling_proof.json measured the staged solver at
# 480 km/h: D 87.6 mm -> tip Mach 0.796, D 100 -> 0.854, D 120 -> 0.973,
# D 145 -> 1.148.  The 87.6 mm anchor fixes the design rpm; the other diameters
# are evaluated at that same rpm (the measured sweep trims rpm slightly, so the
# model is conservative by 2.6-3.8 % at larger D).
TIP_MACH_DESIGN_87P6 = 0.796
MEASURED_TIP_MACH_SWEEP = {87.6: 0.796, 100.0: 0.854, 120.0: 0.973, 145.0: 1.148}
TIP_MACH_GATE = 0.85
VA_STAGE1 = 149.771              # m/s, stage-1 inflow at 480 km/h (bemt_detail.py)
A_SOUND = 340.3                  # m/s, ISA sea level

# --- power / electrical (round59_hardware_gates.json) ----------------------
V_CELL_NOM = 3.7
N_CELLS = 12
V_NOM = V_CELL_NOM * N_CELLS      # 44.4 V
V_SAG = 43.764                    # V terminal at 8.1 Ah / 2700 W (hardware gates)
ESC_RATING_A = 60.0               # A per phase, design/burst
ESC_REQUIRED_A = 70.0             # A continuous per phase (6 x 70 = 420 A aggregate)
PHASE_PER_DC = 0.92               # repo convention I_phase = I_dc / 0.92

# --- drag bases at 480 km/h (round59_drag_basis.json) ----------------------
DRAG = {
    "79.35_scoreboard_1.596m_body": dict(
        value=79.352497315575,
        label="79.35 N scoreboard (1.596 m body, S_ref 0.3523)",
        source="airframe_coupling_auw.json 480 row; CD0 built on S_wet 1.5868 m2",
        admissible=False, role="inadmissible: 1.596 m body, S_wet 1.31x the closed solid"),
    "56.58_compliant_characterisation": dict(
        value=56.58260260405779,
        label="56.58 N compliant 1.35 m characterisation",
        source="airframe_characterisation scaled 79.10*(1.35/1.596)^2",
        admissible=True, role="upper bound, independent route"),
    "67.67_compliant_closed_solid": dict(
        value=67.67292079694202,
        label="67.67 N compliant closed-solid wetted model",
        source="round 44 closed-solid ceiling, S = 1.2145 m2",
        admissible=True, role="stress-case ceiling only"),
    "55.33_compliant_outer_skin": dict(
        value=55.334551778487516,
        label="55.33 N compliant outer-skin wetted",
        source="round 44 wetted model, S = 0.8978 m2",
        admissible=True, role="lower bound"),
    "56.31_adjudicated_compliant_occlusion": dict(
        value=56.308,
        label="56.31 N adjudicated compliant occlusion proxy",
        source="round59_drag_basis.json (round 44 measured proxy, S = 0.9228 m2)",
        admissible=True, role="ADJUDICATED DESIGN VALUE (band 55.34-56.88 N)"),
}
DRAG_ADJ = "56.31_adjudicated_compliant_occlusion"
DRAG_STRESS = "67.67_compliant_closed_solid"
DRAG_SCOREBOARD = "79.35_scoreboard_1.596m_body"
DRAG_BAND = (55.335, 56.885)   # lower/upper band from round59_drag_basis.json band_N

# Inadmissible candidates recorded for completeness (not used as design columns).
DRAG_INADMISSIBLE_EXTRA = [
    dict(value=44.635, label="44.64 N drag_buildup compliant area",
         reason="omits the measured 20.36 N duct drag; own gate fails"),
    dict(value=74.17, label="74.17 N airframe_cfd_result",
         reason="OpenFOAM y+ 71-3202, pressure 83 %; labelled inadmissible"),
]

ETA_SWEEP = (0.85, 0.88, 0.90, 0.92, 0.95, 0.97, 0.99)

# --- direction candidates ---------------------------------------------------
DIRECTIONS = [
    dict(key="2x87.6_shipped", label="2 x 87.6 mm shipped (side-by-side)", n_ducts=2,
         D_mm=87.6, stages_per_duct=3, arrangement="side-by-side"),
    dict(key="2x85.97_max_fit_pair", label="2 x 85.97 mm max fitting pair", n_ducts=2,
         D_mm=85.97, stages_per_duct=3, arrangement="side-by-side"),
    dict(key="2x92", label="2 x 92 mm (side-by-side)", n_ducts=2,
         D_mm=92.0, stages_per_duct=3, arrangement="side-by-side"),
    dict(key="2x100", label="2 x 100 mm (side-by-side)", n_ducts=2,
         D_mm=100.0, stages_per_duct=3, arrangement="side-by-side"),
    dict(key="2x130.6_wider", label="2 x 130.6 mm (wider fuselage)", n_ducts=2,
         D_mm=130.6, stages_per_duct=3, arrangement="side-by-side"),
    dict(key="1x120", label="1 x 120 mm single duct (6 stages)", n_ducts=1,
         D_mm=120.0, stages_per_duct=6, arrangement="single"),
    dict(key="1x139.3_max_single", label="1 x 139.3 mm max fitting single (6 stages)",
         n_ducts=1, D_mm=139.3, stages_per_duct=6, arrangement="single"),
    dict(key="1x150_taller", label="1 x 150 mm single duct (taller fuselage, 6 stages)",
         n_ducts=1, D_mm=150.0, stages_per_duct=6, arrangement="single"),
    dict(key="1x170_taller", label="1 x 170 mm single duct (taller fuselage, 6 stages)",
         n_ducts=1, D_mm=170.0, stages_per_duct=6, arrangement="single"),
    dict(key="2x92_tandem", label="2 x 92 mm tandem over-under (taller fuselage)",
         n_ducts=2, D_mm=92.0, stages_per_duct=3, arrangement="tandem"),
]


# ===========================================================================
# Physics / geometry helpers
# ===========================================================================
def annulus_area(n_ducts, d_mm, d_hub_mm=26.0):
    d = d_mm / 1000.0
    dh = d_hub_mm / 1000.0
    return n_ducts * math.pi / 4.0 * (d * d - dh * dh)


def full_disk_area(n_ducts, d_mm):
    d = d_mm / 1000.0
    return n_ducts * math.pi / 4.0 * d * d


def thrust_for(p_shaft, area, eta):
    """Solve T = 2 eta P/(Vj+V0) = 0.5 rho A (Vj^2 - V0^2) for Vj (same as round 58)."""
    if eta <= 0 or p_shaft <= 0 or area <= 0:
        return None
    def f(vj):
        return 0.5 * RHO * area * (vj * vj - V0 * V0) * (vj + V0) - 2.0 * eta * p_shaft
    lo, hi = V0, 700.0
    if f(lo) > 0:
        return 0.0, V0
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if f(mid) > 0:
            hi = mid
        else:
            lo = mid
    vj = 0.5 * (lo + hi)
    return 0.5 * RHO * area * (vj * vj - V0 * V0), vj


def eta_required(area, t_need):
    """Lowest eta for which thrust_for(P_SH, area, eta) >= t_need."""
    lo, hi = 0.01, 3.0
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if thrust_for(P_SH, area, mid)[0] < t_need:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def tip_rpm_limit(d_mm, va_ms, mach=TIP_MACH_GATE, a_sound=A_SOUND):
    """rpm at which hypot(Va, omega R) = mach * a_sound."""
    r = d_mm / 2000.0
    u_max = math.sqrt(max(0.0, (mach * a_sound) ** 2 - va_ms ** 2))
    omega = u_max / r
    return omega * 60.0 / (2.0 * math.pi)


def tip_mach(d_mm, rpm, va_ms, a_sound=A_SOUND):
    r = d_mm / 2000.0
    omega = 2.0 * math.pi * rpm / 60.0
    return math.hypot(va_ms, omega * r) / a_sound


def design_rpm_from_tip_mach(d_mm, mach, va_ms=VA_STAGE1, a_sound=A_SOUND):
    """rpm that reproduces a MEASURED tip Mach at diameter d_mm."""
    r = d_mm / 2000.0
    u = math.sqrt(max(0.0, (mach * a_sound) ** 2 - va_ms ** 2))
    omega = u / r
    return omega * 60.0 / (2.0 * math.pi)


# Stage-1 design rpm at 480 km/h, derived from the measured 0.796 tip Mach at
# D 87.6 mm (coupled_design_480.json) rather than invented.
RPM_DESIGN = design_rpm_from_tip_mach(D_SHIPPED, TIP_MACH_DESIGN_87P6)


def stage_stack_mm(d_mm, stages):
    """Scale the measured 3-stage axial stack by D/D_SHIPPED (chord scales with D)."""
    per_stage = STAGE_STACK_3 / 3.0
    return per_stage * stages * (d_mm / D_SHIPPED)


def stage_stack_with_gaps_mm(d_mm, stages):
    return stage_stack_mm(d_mm, stages) + max(0, stages - 1) * STAGE_GAP


def fuselage_needed_mm(d_mm, arrangement):
    if arrangement == "side-by-side":
        return 2.0 * d_mm, d_mm
    if arrangement == "tandem":
        return d_mm, 2.0 * d_mm
    return d_mm, d_mm


def _ellipse_perimeter(a, b):
    """Ramanujan approximation, semi-axes a, b (m)."""
    h = ((a - b) / (a + b)) ** 2
    return math.pi * (a + b) * (1.0 + 3.0 * h / (10.0 + math.sqrt(4.0 - 3.0 * h)))


def fuselage_drag_delta_N(width_mm, height_mm, length_m=1.0):
    """First-order drag change from a fuselage cross-section change.

    dD = q * Cf * FF * Q * dS_wet, with the round-38 build-up factors
    (Cf 0.002728, FF 1.1257, Q 1.0) and q at 480 km/h.  dS_wet is the ellipse
    perimeter change x an assumed 1.0 m fuselage length.  ANALYTICAL ESTIMATE.
    """
    q = 0.5 * RHO * V0 * V0
    cf = 0.002727521940450878
    ff = 1.1256841800355728
    qfac = 1.0
    a0, b0 = FUS_W / 2.0, FUS_H / 2.0
    a1, b1 = width_mm / 2000.0, height_mm / 2000.0
    ds = (_ellipse_perimeter(a1, b1) - _ellipse_perimeter(a0, b0)) * length_m
    return q * cf * ff * qfac * ds


def esc_current(p_elec_motor, v_bus):
    i_dc = p_elec_motor / v_bus
    return dict(bus_A=i_dc, phase_A=i_dc / PHASE_PER_DC)


def power_within_esc(p_max_a=ESC_RATING_A, v_bus=V_NOM):
    """Electrical motor power at which per-phase current equals the rating."""
    i_dc_max = p_max_a * PHASE_PER_DC
    return i_dc_max * v_bus


# ===========================================================================
# Build rows
# ===========================================================================
def build_row(d):
    n = d["n_ducts"]
    D = d["D_mm"]
    stages = d["stages_per_duct"]
    arrangement = d["arrangement"]
    area = annulus_area(n, D)
    area_full = full_disk_area(n, D)

    thrust = {}
    for eta in ETA_SWEEP:
        t, _vj = thrust_for(P_SH, area, eta)
        thrust["%.2f" % eta] = t

    t90 = thrust["0.90"]
    t92 = thrust["0.92"]
    dmax90 = t90 / MARGIN
    dmax92 = t92 / MARGIN

    margins = {}
    eta_req = {}
    for key, spec in DRAG.items():
        need = MARGIN * spec["value"]
        margins[key] = {
            "0.90": t90 / need - 1.0,
            "0.92": t92 / need - 1.0,
            "0.95": thrust["0.95"] / need - 1.0,
        }
        eta_req[key] = eta_required(area, need)

    w_need, h_need = fuselage_needed_mm(D, arrangement)
    w_delta = max(0.0, w_need - FUS_W * 1000.0)
    h_delta = max(0.0, h_need - FUS_H * 1000.0)
    airframe_delta = max(w_delta, h_delta)
    fits_current = (w_delta <= 1e-6 and h_delta <= 1e-6)
    drag_delta = 0.0 if fits_current else fuselage_drag_delta_N(w_need, h_need)

    stack = stage_stack_mm(D, stages)
    stack_gaps = stage_stack_with_gaps_mm(D, stages)
    stack_fits_duct = stack_gaps <= DUCT_LEN_CURRENT

    # ESC: same motor power for every direction
    nom = esc_current(P_ELEC_MOTOR, V_NOM)
    sag = esc_current(P_ELEC_MOTOR, V_SAG)

    # Structure: tip Mach at the stage-1 design rpm (calibrated to the measured
    # 0.796 at D 87.6 mm, 480 km/h), rpm ceiling at cruise (Va = 149.77 m/s) and
    # static (Va = 0), torque at 2.7 kW.  Every diameter is evaluated at the same
    # design rpm; the measured solver sweep trims rpm by 2.6-3.8 % at larger D,
    # so this is conservative (higher tip Mach) for D > 87.6.
    rpm_design = RPM_DESIGN
    rpm_cruise = tip_rpm_limit(D, VA_STAGE1)
    rpm_static = tip_rpm_limit(D, 0.0)
    tmach_design = tip_mach(D, rpm_design, VA_STAGE1)
    measured = MEASURED_TIP_MACH_SWEEP.get(D)
    omega_cruise = 2.0 * math.pi * rpm_cruise / 60.0
    torque_at_limit = (P_SH / N_MOTORS) / omega_cruise
    root_index = (D / D_SHIPPED) ** 2  # ~D^2 root bending for scaled blades
    if root_index <= 1.10:
        risk = "LOW"
    elif root_index <= 1.40:
        risk = "MEDIUM"
    else:
        risk = "HIGH"

    # Composite score (see ranking_rule): rewards thrust margin, penalises
    # fuselage cross-section change, axial stack over the current duct,
    # architecture change and blade root moment.  Decision aid, not physics.
    score = (
        100.0 * (t90 / (MARGIN * DRAG[DRAG_ADJ]["value"]))
        + 30.0 * (t90 / (MARGIN * DRAG[DRAG_STRESS]["value"]))
        - 1.0 * airframe_delta
        - 0.2 * max(0.0, stack - 84.0)
        - (20.0 if n == 1 and stages == 6 else 0.0)
        - (15.0 if arrangement == "tandem" else 0.0)
        - 20.0 * (D / D_SHIPPED - 1.0)
    )
    meets_adj_90 = t90 >= MARGIN * DRAG[DRAG_ADJ]["value"]
    meets_stress_90 = t90 >= MARGIN * DRAG[DRAG_STRESS]["value"]
    meets_adj_85 = thrust["0.85"] >= MARGIN * DRAG[DRAG_ADJ]["value"]
    meets_stress_85 = thrust["0.85"] >= MARGIN * DRAG[DRAG_STRESS]["value"]
    meets_tip_mach = tmach_design <= TIP_MACH_GATE

    # Needs a NEW duct station cut (the existing exhaust caps at 77.3 mm and the
    # compliant fuselage is a sealed solid with no cavity).
    needs_new_duct_station = D > EXISTING_EXHAUST_CAP

    return dict(
        key=d["key"], label=d["label"], n_ducts=n, D_mm=D, hub_mm=D_HUB * 1000.0,
        arrangement=arrangement, stages_per_duct=stages,
        area_m2=area, area_full_disk_m2=area_full,
        annulus_vs_full_pct=(area / area_full - 1.0) * 100.0,
        thrust_N=thrust,
        dmax_N={"0.90": dmax90, "0.92": dmax92},
        margins_vs_drag=margins,
        eta_required=eta_req,
        geometry=dict(
            fuselage_width_needed_mm=w_need,
            fuselage_height_needed_mm=h_need,
            width_delta_mm=w_delta,
            height_delta_mm=h_delta,
            airframe_delta_mm=airframe_delta,
            fits_current_fuselage=fits_current,
            fuselage_drag_delta_N_estimate=drag_delta,
            stage_stack_mm=stack,
            stage_stack_with_gaps_mm=stack_gaps,
            duct_length_current_mm=DUCT_LEN_CURRENT,
            stack_fits_current_duct=stack_fits_duct,
            needs_new_duct_station=needs_new_duct_station,
            exceeds_existing_exhaust_cap=needs_new_duct_station,
            existing_exhaust_cap_mm=EXISTING_EXHAUST_CAP,
        ),
        esc=dict(
            bus_current_nominal_A=nom["bus_A"],
            phase_current_nominal_A=nom["phase_A"],
            bus_current_sag_A=sag["bus_A"],
            phase_current_sag_A=sag["phase_A"],
            rating_A=ESC_RATING_A,
            over_by_nominal_A=nom["phase_A"] - ESC_RATING_A,
            over_by_sag_A=sag["phase_A"] - ESC_RATING_A,
            within_60A=False,
            required_rating_A=ESC_REQUIRED_A,
            power_within_60A_nominal_W=power_within_esc(ESC_RATING_A, V_NOM),
            power_within_60A_sag_W=power_within_esc(ESC_RATING_A, V_SAG),
        ),
        thermal=dict(
            loss_per_motor_W=LOSS_PER_MOTOR,
            loss_fraction=1.0 - ETA_OVERALL,
            note="direction-independent at 2.7 kW/motor",
        ),
        structure=dict(
            tip_rpm_limit_cruise=rpm_cruise,
            tip_rpm_limit_static=rpm_static,
            design_rpm_stage1=rpm_design,
            tip_mach_at_design_rpm=tmach_design,
            tip_mach_measured_at_this_D=measured,
            tip_mach_gate=TIP_MACH_GATE,
            torque_at_2p7kW_Nm=torque_at_limit,
            root_bending_index_vs_shipped=root_index,
            risk_flag=risk,
        ),
        meets_adj_90=meets_adj_90,
        meets_stress_90=meets_stress_90,
        meets_adj_85=meets_adj_85,
        meets_stress_85=meets_stress_85,
        meets_tip_mach_gate=meets_tip_mach,
        score=score,
    )


def build_needs(best, rows, ranked):
    """Generate the 'what it needs' list from the winning row's own numbers."""
    b = best
    g = b["geometry"]
    s = b["structure"]
    adj_need = MARGIN * DRAG[DRAG_ADJ]["value"]
    stress_need = MARGIN * DRAG[DRAG_STRESS]["value"]
    sc_need = MARGIN * DRAG[DRAG_SCOREBOARD]["value"]
    t90 = b["thrust_N"]["0.90"]
    t85 = b["thrust_N"]["0.85"]
    t92 = b["thrust_N"]["0.92"]

    needs = []
    # 1. Airframe / fuselage fit
    if g["fits_current_fuselage"]:
        needs.append(
            "Airframe: %s fits the compliant fuselage with NO change "
            "(needs %.2f mm width vs %.2f mm available, %.2f mm height vs %.2f mm). "
            "Margin is only %.2f mm on width, so the ducts are captured between the "
            "wing roots; the compliant fuselage is a sealed solid with no cavity and "
            "the existing exhaust caps a duct at %.1f mm, so a NEW duct station must "
            "be cut for any duct above %.1f mm."
            % (b["label"], g["fuselage_width_needed_mm"], FUS_W * 1000.0,
               g["fuselage_height_needed_mm"], FUS_H * 1000.0,
               FUS_W * 1000.0 - g["fuselage_width_needed_mm"],
               EXISTING_EXHAUST_CAP, EXISTING_EXHAUST_CAP))
    else:
        axis = "width" if g["width_delta_mm"] >= g["height_delta_mm"] else "height"
        needs.append(
            "Airframe: %s needs the fuselage %s increased by %.1f mm "
            "(%.1f -> %.1f mm %s; the compliant body is %.2f x %.2f mm). The "
            "compliant fuselage is a sealed solid with no cavity, and the existing "
            "exhaust caps a duct at %.1f mm, so a new duct station must be cut."
            % (b["label"], axis, g["airframe_delta_mm"],
               (FUS_W * 1000.0 if axis == "width" else FUS_H * 1000.0),
               (g["fuselage_width_needed_mm"] if axis == "width"
                else g["fuselage_height_needed_mm"]), axis,
               FUS_W * 1000.0, FUS_H * 1000.0, EXISTING_EXHAUST_CAP))

    # 2. Drag basis
    best_t99 = max(rows, key=lambda r: r["thrust_N"]["0.99"])
    needs.append(
        "Drag: confirm the compliant-body drag. The +20%% requirement at eta 0.90 is "
        "%.2f N on the adjudicated %.2f N basis (band %.2f-%.2f N -> %.2f-%.2f N). "
        "%s at eta 0.90 makes %.1f N = %.1f%% above the %.2f N threshold "
        "(T/drag = %.2f), and %.1f N at eta 0.85 = %+.1f%% vs the threshold. On the "
        "%.2f N stress ceiling the requirement is %.2f N: %s makes %.1f N (%+.1f%%). "
        "On the old %.2f N 1.596 m-body figure the requirement is %.2f N and NO "
        "direction clears it even at eta 0.99 (best is %s at %.2f N); retire it."
        % (adj_need, DRAG[DRAG_ADJ]["value"], DRAG_BAND[0], DRAG_BAND[1],
           MARGIN * DRAG_BAND[0], MARGIN * DRAG_BAND[1],
           b["label"], t90, 100.0 * (t90 / adj_need - 1.0), adj_need,
           t90 / DRAG[DRAG_ADJ]["value"], t85,
           100.0 * (t85 / adj_need - 1.0),
           DRAG[DRAG_STRESS]["value"], stress_need, b["label"], t90,
           100.0 * (t90 / stress_need - 1.0),
           DRAG[DRAG_SCOREBOARD]["value"], sc_need,
           best_t99["label"], best_t99["thrust_N"]["0.99"]))

    # 3. Fan efficiency
    needs.append(
        "Fan efficiency: %s needs eta >= %.3f on the adjudicated %.2f N (+20%%) and "
        "eta >= %.3f on the %.2f N stress ceiling; eta >= %.3f for the old %.2f N "
        "scoreboard. At eta 0.85 it makes %.1f N, at eta 0.90 %.1f N, at eta 0.92 "
        "%.1f N. The 92 mm shipped eta is 0.464 measured (0.760 improved), so eta "
        "0.90 is a design target, not a measured value."
        % (b["label"], b["eta_required"][DRAG_ADJ], DRAG[DRAG_ADJ]["value"],
           b["eta_required"][DRAG_STRESS], DRAG[DRAG_STRESS]["value"],
           b["eta_required"][DRAG_SCOREBOARD], DRAG[DRAG_SCOREBOARD]["value"],
           t85, t90, t92))

    # 4. ESC
    needs.append(
        "ESC: 2.7 kW/motor draws %.2f A bus, %.2f A/phase nominal and %.2f A/phase "
        "at pack sag (%.1f V) against a %.0f A/phase burst rating -> FAIL, over by "
        "%.1f A nominal / %.1f A at sag. Move to %.0f A continuous per phase "
        "(%.0f A aggregate) with the top-side spreader/heatsink, or cap motor power "
        "at %.0f W nominal (%.0f W at sag) where per-phase current equals 60 A."
        % (b["esc"]["bus_current_nominal_A"], b["esc"]["phase_current_nominal_A"],
           b["esc"]["phase_current_sag_A"], V_SAG, ESC_RATING_A,
           b["esc"]["over_by_nominal_A"], b["esc"]["over_by_sag_A"],
           ESC_REQUIRED_A, 6 * ESC_REQUIRED_A,
           b["esc"]["power_within_60A_nominal_W"], b["esc"]["power_within_60A_sag_W"]))

    # 5. Thermal
    needs.append(
        "Thermal: loss/motor %.1f W (direction-independent). Round-59 hardware "
        "gates: ESC 157.2 C vs 100 C, winding 181.6 C vs 155 C at 2.7 kW. Need "
        "r_esc <= 0.898 K/W and r_sa <= 0.231 K/W, or a different motor "
        "cooling/relocation." % LOSS_PER_MOTOR)

    # 6. Duct length
    needs.append(
        "Duct: the measured 3-stage stack is %.2f mm (%.2f mm with 9 mm gaps) vs the "
        "%.2f mm round-38 duct (%.2f mm round-42 duct). For %s (%d stage(s) per "
        "duct, D %.2f mm) the scaled stack is %.1f mm (%.1f mm with gaps) -> the "
        "duct must be lengthened to at least that plus running clearance. Account "
        "for the added duct external drag before locking the design."
        % (STAGE_STACK_3, STAGE_STACK_3_GAPS, DUCT_LEN_CURRENT, DUCT_LEN_131,
           b["label"], b["stages_per_duct"], b["D_mm"],
           g["stage_stack_mm"], g["stage_stack_with_gaps_mm"]))

    # 7. Tip Mach / structure
    meas = s["tip_mach_measured_at_this_D"]
    meas_txt = ("measured %.3f at this D" % meas if meas is not None
                else "no measured point at this D; extrapolated")
    needs.append(
        "Tip Mach / structure: at the stage-1 480 km/h design point (%.0f rpm "
        "calibrated to the measured 0.796 at 87.6 mm, Va 149.77 m/s) D %.2f mm "
        "gives tip Mach %.3f (%s) vs the %.2f gate; the cruise rpm ceiling is "
        "%.0f rpm (static %.0f rpm) and torque at the limit is %.3f Nm/motor. "
        "Root bending index vs the 87.6 mm shipped blade is %.3f (~D^2 scaling) "
        "-> %s. No FEA/flutter of the larger blade exists."
        % (RPM_DESIGN, b["D_mm"], s["tip_mach_at_design_rpm"], meas_txt,
           TIP_MACH_GATE, s["tip_rpm_limit_cruise"], s["tip_rpm_limit_static"],
           s["torque_at_2p7kW_Nm"], s["root_bending_index_vs_shipped"],
           s["risk_flag"]))

    return needs


def main():
    rows = [build_row(d) for d in DIRECTIONS]

    # Rank: primary = meets the +20% criterion at eta 0.90 on the adjudicated
    # compliant drag AND the tip-Mach gate at the design rpm; then meets the
    # criterion alone; then composite score (margin, fit, risk).
    ranked = sorted(rows, key=lambda r: (
        0 if (r["meets_adj_90"] and r["meets_tip_mach_gate"]) else 1,
        0 if r["meets_adj_90"] else 1,
        -r["score"]))

    # --- checks: reproduce known anchors -----------------------------------
    checks = []

    def chk(name, ok, detail):
        checks.append(dict(name=name, ok=bool(ok), detail=detail))

    a_ship = annulus_area(2, 87.6)
    chk("real annulus of the shipped pair is 0.01099 m2",
        abs(a_ship - 0.01099) < 5e-5, "%.6f m2" % a_ship)
    a_130 = annulus_area(2, 130.6)
    chk("real annulus of 2x130.6 matches duct_design annulus_total 0.02573 m2",
        abs(a_130 - 0.025726) < 5e-5, "%.6f m2" % a_130)
    a_8597 = annulus_area(2, 85.97)
    chk("real annulus of 2x85.97 is 0.01055 m2", abs(a_8597 - 0.010547) < 5e-5,
        "%.6f m2" % a_8597)
    t_full = thrust_for(P_SH, full_disk_area(2, 87.6), 0.90)[0]
    chk("full-disk 2x87.6 at eta 0.90 reproduces round58 82.06 N",
        abs(t_full - 82.06) < 0.1, "%.2f N" % t_full)
    t_real = thrust_for(P_SH, a_ship, 0.90)[0]
    chk("real-annulus 2x87.6 at eta 0.90 gives 81.3 N",
        abs(t_real - 81.3) < 0.1, "%.2f N" % t_real)
    chk("2 x 87.6 mm does not fit the 171.95 mm fuselage (needs 175.2 mm)",
        2 * 87.6 > FUS_W * 1000.0, "2*87.6 = %.1f mm vs %.2f mm" % (2 * 87.6, FUS_W * 1000.0))
    chk("2 x 85.97 mm is the largest pair that fits 171.95 mm",
        abs(2 * 85.97 - 171.94) < 0.05 and 2 * 86.0 > FUS_W * 1000.0,
        "2*85.97 = %.2f mm, 2*86.0 = %.1f mm > %.2f mm" % (
            2 * 85.97, 2 * 86.0, FUS_W * 1000.0))
    chk("max single duct is 139.3 mm (height-limited), not 170 mm",
        abs(MAX_SINGLE_D - 139.308) < 0.05 and 170.0 > MAX_SINGLE_D,
        "height %.3f mm" % MAX_SINGLE_D)
    chk("existing exhaust station caps a duct at 77.3 mm",
        abs(EXISTING_EXHAUST_CAP - 77.3) < 0.05, "%.1f mm" % EXISTING_EXHAUST_CAP)
    chk("measured 3-stage axial stack 108.7 mm exceeds the 54.08 mm duct",
        abs(STAGE_STACK_3 - 108.7) < 0.05 and STAGE_STACK_3 > DUCT_LEN_CURRENT,
        "%.2f mm vs %.2f mm" % (STAGE_STACK_3, DUCT_LEN_CURRENT))
    chk("2700 W on 12S nominal draws 66.10 A/phase, over the 60 A rating",
        abs(esc_current(2700.0, V_NOM)["phase_A"] - 66.10) < 0.05,
        "%.2f A/phase" % esc_current(2700.0, V_NOM)["phase_A"])
    chk("loss per motor at 2.7 kW is 395.3 W",
        abs(LOSS_PER_MOTOR - 395.28) < 0.1, "%.2f W" % LOSS_PER_MOTOR)
    chk("at 60 A/phase the 12S bus caps motor power near 2.45 kW",
        abs(power_within_esc(60.0, V_NOM) - 2450.9) < 1.0,
        "%.1f W nominal, %.1f W at sag" % (power_within_esc(60.0, V_NOM),
                                           power_within_esc(60.0, V_SAG)))
    chk("79.35 N drag requires eta > 1 for 2x87.6 (impossible)",
        rows[0]["eta_required"][DRAG_SCOREBOARD] > 1.0,
        "eta_req = %.3f" % rows[0]["eta_required"][DRAG_SCOREBOARD])
    chk("adjudicated 56.31 N needs 67.57 N (+20%)",
        abs(MARGIN * DRAG[DRAG_ADJ]["value"] - 67.57) < 0.05,
        "%.2f N" % (MARGIN * DRAG[DRAG_ADJ]["value"]))
    chk("stress 67.67 N needs 81.20 N (+20%)",
        abs(MARGIN * DRAG[DRAG_STRESS]["value"] - 81.20) < 0.05,
        "%.2f N" % (MARGIN * DRAG[DRAG_STRESS]["value"]))
    chk("tip-Mach calibration reproduces the measured 0.796 at 87.6 mm",
        abs(tip_mach(87.6, RPM_DESIGN, VA_STAGE1) - 0.796) < 0.001,
        "%.4f at %.1f rpm" % (tip_mach(87.6, RPM_DESIGN, VA_STAGE1), RPM_DESIGN))
    chk("tip-Mach model reproduces the measured 0.854 at 100 mm within 3% "
        "(fixed-rpm model is conservative: real stages trim rpm)",
        abs(tip_mach(100.0, RPM_DESIGN, VA_STAGE1) - 0.854) < 0.03,
        "%.4f model vs 0.854 measured" % tip_mach(100.0, RPM_DESIGN, VA_STAGE1))

    # --- gates (shared across directions) ----------------------------------
    gates = dict(
        esc_60A=dict(
            status="FAIL",
            detail="At 2.7 kW/motor the 12S bus draws 60.81 A nominal, 66.10 A/phase "
                   "nominal and 67.06 A/phase at sag, against a 60 A/phase burst "
                   "rating. Over by 6.1 A nominal and 7.1 A at sag. Direction-"
                   "independent. Needs a 70 A continuous/phase ESC (420 A aggregate) "
                   "with the top-side spreader/heatsink, or power capped at ~2.45 kW "
                   "nominal / ~2.42 kW at sag.",
            required_rating_A=ESC_REQUIRED_A,
            power_cap_at_60A_W=dict(nominal=power_within_esc(60.0, V_NOM),
                                    sag=power_within_esc(60.0, V_SAG)),
        ),
        thermal=dict(
            status="FAIL",
            detail="Loss/motor 395.3 W (q_cu 81.1, q_iron 242.9, q_esc 71.3 W). "
                   "Round-59 hardware gates: ESC 157.2 C vs 100 C limit, winding "
                   "181.6 C vs 155 C. Needs r_esc <= 0.898 K/W and r_sa <= 0.231 K/W "
                   "or a different motor cooling/relocation.",
            loss_per_motor_W=LOSS_PER_MOTOR,
        ),
        tip_mach=dict(
            status="FAIL for 100 mm and larger; PASS for 85.97/87.6/92 mm",
            detail="Calibrated to the MEASURED 0.796 tip Mach at D 87.6 mm "
                   "(coupled_design_480.json) and 0.854 at D 100 mm (ceiling_proof.json): "
                   "the design rpm is %.0f at 480 km/h. At that rpm the model tip Mach "
                   "is %.3f (85.97), %.3f (87.6), %.3f (92), %.3f (100), %.3f (120), "
                   "%.3f (130.6), %.3f (139.3), %.3f (150), %.3f (170); the measured "
                   "solver sweep gives 0.796 (87.6), 0.854 (100), 0.973 (120), 1.148 "
                   "(145), i.e. the fixed-rpm model is conservative by 2.6-3.8 %% at "
                   "larger D because the real stages trim rpm. The 0.85 gate "
                   "therefore rules out 100 mm and everything larger at the design "
                   "rpm (the measured 0.854 at 100 mm already fails); they would "
                   "have to turn slower (rpm limits: %.0f for 87.6, %.0f for 100, "
                   "%.0f for 120, %.0f for 139.3, %.0f for 170)."
                   % (RPM_DESIGN,
                      tip_mach(85.97, RPM_DESIGN, VA_STAGE1),
                      tip_mach(87.6, RPM_DESIGN, VA_STAGE1),
                      tip_mach(92.0, RPM_DESIGN, VA_STAGE1),
                      tip_mach(100.0, RPM_DESIGN, VA_STAGE1),
                      tip_mach(120.0, RPM_DESIGN, VA_STAGE1),
                      tip_mach(130.6, RPM_DESIGN, VA_STAGE1),
                      tip_mach(139.3, RPM_DESIGN, VA_STAGE1),
                      tip_mach(150.0, RPM_DESIGN, VA_STAGE1),
                      tip_mach(170.0, RPM_DESIGN, VA_STAGE1),
                      tip_rpm_limit(87.6, VA_STAGE1), tip_rpm_limit(100.0, VA_STAGE1),
                      tip_rpm_limit(120.0, VA_STAGE1), tip_rpm_limit(139.3, VA_STAGE1),
                      tip_rpm_limit(170.0, VA_STAGE1)),
            limit_mach=TIP_MACH_GATE,
            design_rpm=RPM_DESIGN,
            measured_anchors=MEASURED_TIP_MACH_SWEEP,
        ),
        stage_stack_vs_duct=dict(
            status="FAIL (all directions)",
            detail="Measured 3-stage stack 108.70 mm (126.70 mm with 9 mm gaps) vs "
                   "the 54.08 mm round-38 duct (83.58 mm round-42 duct). No 3-stage "
                   "direction fits the current duct; the duct must be lengthened to "
                   "at least the stack plus running clearance. A single-duct 6-stage "
                   "machine needs ~298-422 mm of stack. Duct external drag will rise "
                   "with length (not yet in the drag bases).",
            stage_stack_3_mm=STAGE_STACK_3,
            stage_stack_3_with_gaps_mm=STAGE_STACK_3_GAPS,
            duct_length_current_mm=DUCT_LEN_CURRENT,
        ),
        drag_basis=dict(
            status="ADJUDICATED",
            detail="Adjudicated compliant drag 56.31 N (band 55.34-56.89 N); +20% "
                   "requirement 67.57 N (66.40-68.26 N). Every listed direction "
                   "clears it at eta 0.90, and even at eta 0.85 (lowest 76.9 N = "
                   "+13.8% vs the threshold). The 67.67 N closed-solid stress "
                   "ceiling needs 81.20 N: the 2x87.6 mm pair clears by +0.1%, "
                   "2x92/2x100/2x130.6 and the 6-stage singles from 120 mm clear "
                   "it, and 2x85.97 misses by 0.3%. The old 79.35 N 1.596 m-body "
                   "figure (need 95.22 N) is inadmissible and is retired: NO "
                   "direction clears it even at eta 0.99 (best 95.18 N at 2x130.6).",
        ),
        fuselage_fit=dict(
            status="CONDITIONAL",
            detail="Compliant fuselage 171.95 x 139.31 mm. Two side-by-side ducts "
                   "need 2*D <= 171.95 mm: only 2x85.97 (171.94 mm) fits; 2x87.6 "
                   "needs 175.2 mm (+3.2 mm). 2x92 needs 184 mm (+12.05), 2x100 "
                   "needs 200 mm (+28.05), 2x130.6 needs 261.2 mm (+89.25). Single "
                   "duct is height-limited to 139.3 mm: 1x150 needs +10.7 mm height, "
                   "1x170 needs +30.7 mm; 2x92 tandem needs 184 mm height (+44.7 mm). "
                   "The compliant fuselage is a sealed solid with no cavity and the "
                   "existing exhaust caps a duct at 77.3 mm, so every direction "
                   "needs a new duct station cut.",
        ),
        existing_exhaust=dict(
            status="FAIL (all directions)",
            detail="The only measured cavity is on the 1.596 m body (91.41 mm "
                   "inscribed); scaled by 0.8458 that is 77.3 mm at the compliant "
                   "x = 0.613 m. Every candidate D is >= 85.97 mm, so no duct fits "
                   "the existing exhaust station; a new duct station must be cut "
                   "through the sealed fuselage.",
            existing_exhaust_cap_mm=EXISTING_EXHAUST_CAP,
        ),
    )

    # --- best direction ----------------------------------------------------
    best = ranked[0]
    best_key = best["key"]
    best_spec = next(d for d in DIRECTIONS if d["key"] == best_key)
    needs = build_needs(best, rows, ranked)

    # Alternatives derived from the ranked table (no hard-coded prose).
    alt_stress = next((r for r in ranked
                       if r["meets_stress_90"] and r["geometry"]["airframe_delta_mm"] > 0), None)
    alt_zero = next((r for r in ranked
                     if r["key"] != best_key and r["geometry"]["fits_current_fuselage"]), None)

    def _alt_text(r):
        if r is None:
            return "none in the candidate set"
        return ("%s: %.1f N at eta 0.90, margin vs 56.31 N %+.1f%%, vs 67.67 N %+.1f%%, "
                "fuselage +%.1f mm, stack %.0f mm"
                % (r["label"], r["thrust_N"]["0.90"],
                   100.0 * r["margins_vs_drag"][DRAG_ADJ]["0.90"],
                   100.0 * r["margins_vs_drag"][DRAG_STRESS]["0.90"],
                   r["geometry"]["airframe_delta_mm"],
                   r["geometry"]["stage_stack_mm"]))

    best_entry = dict(
        key=best["key"], label=best["label"], spec=best_spec,
        thrust_eta090_N=best["thrust_N"]["0.90"],
        dmax_eta090_N=best["dmax_N"]["0.90"],
        margin_vs_56p31_eta090=best["margins_vs_drag"][DRAG_ADJ]["0.90"],
        margin_vs_67p67_eta090=best["margins_vs_drag"][DRAG_STRESS]["0.90"],
        margin_vs_79p35_eta090=best["margins_vs_drag"][DRAG_SCOREBOARD]["0.90"],
        eta_required=best["eta_required"],
        rationale=(
            "%s at 2.7 kW/motor and eta 0.90 makes %.1f N against the %.2f N "
            "adjudicated +20%% requirement (%.1f%% above the threshold, T/drag "
            "= %.2f) and %.1f N at eta 0.85 (%+.1f%% vs the threshold). It "
            "closes the adjudicated requirement with NO fuselage change while "
            "keeping the 3-stage, 87.6 mm-class rotor (root bending index %.3f, "
            "tip Mach %.3f at the %.0f rpm design point); the only other "
            "zero-change candidates are the 6-stage singles, which need a ~2x "
            "longer stack and carry ~1.9-2.5x root bending. Its cost: a new duct "
            "station cut (existing exhaust caps at %.1f mm) and a duct lengthened "
            "from %.1f mm to at least %.1f mm for the 3-stage stack; it falls "
            "%.1f%% short of the 67.67 N stress ceiling (%.1f N vs %.2f N needed)."
            % (best["label"], best["thrust_N"]["0.90"],
               MARGIN * DRAG[DRAG_ADJ]["value"],
               100.0 * best["margins_vs_drag"][DRAG_ADJ]["0.90"],
               best["thrust_N"]["0.90"] / DRAG[DRAG_ADJ]["value"],
               best["thrust_N"]["0.85"],
               100.0 * (best["thrust_N"]["0.85"] / (MARGIN * DRAG[DRAG_ADJ]["value"]) - 1.0),
               best["structure"]["root_bending_index_vs_shipped"],
               best["structure"]["tip_mach_at_design_rpm"],
               RPM_DESIGN,
               EXISTING_EXHAUST_CAP, DUCT_LEN_CURRENT,
               best["geometry"]["stage_stack_with_gaps_mm"],
               abs(100.0 * best["margins_vs_drag"][DRAG_STRESS]["0.90"]),
               best["thrust_N"]["0.90"],
               MARGIN * DRAG[DRAG_STRESS]["value"])
        ),
        alternative_if_stress_drag=_alt_text(alt_stress),
        alternative_if_zero_fuselage_change=_alt_text(alt_zero),
    )

    out = dict(
        round=59,
        title="Direction trade at 6 x 2700 W (16.2 kW electrical, 12S, 480 km/h)",
        design_point=dict(
            motors=N_MOTORS, power_elec_per_motor_W=P_ELEC_MOTOR,
            power_elec_total_W=P_ELEC, eta_motor=ETA_M, eta_esc=ETA_ESC,
            power_shaft_total_W=P_SH, eta_overall=ETA_OVERALL,
            loss_per_motor_W=LOSS_PER_MOTOR, speed_kmh=480.0,
            speed_ms=V0, rho_kg_m3=RHO, margin=MARGIN,
            cells=12, v_nom_V=V_NOM, v_sag_V=V_SAG, esc_rating_A=ESC_RATING_A,
            esc_required_A=ESC_REQUIRED_A,
        ),
        drag_basis=DRAG,
        drag_inadmissible_extra=DRAG_INADMISSIBLE_EXTRA,
        drag_adjudicated_key=DRAG_ADJ,
        drag_stress_key=DRAG_STRESS,
        drag_scoreboard_key=DRAG_SCOREBOARD,
        drag_band_N=DRAG_BAND,
        geometry_reference=dict(
            fuselage_width_mm=FUS_W * 1000.0, fuselage_height_mm=FUS_H * 1000.0,
            max_pair_D_mm=MAX_PAIR_D, max_single_D_mm=MAX_SINGLE_D,
            existing_exhaust_cap_mm=EXISTING_EXHAUST_CAP,
            hub_mm=D_HUB * 1000.0, shipped_rotor_mm=D_SHIPPED,
            duct_length_current_mm=DUCT_LEN_CURRENT,
            stage_stack_3_mm=STAGE_STACK_3,
            stage_stack_3_with_gaps_mm=STAGE_STACK_3_GAPS,
        ),
        ranking_rule=(
            "Primary: meets T >= 1.20 x 56.31 N at eta 0.90 (adjudicated compliant "
            "drag) AND passes the tip-Mach gate (<= 0.85) at the %.0f rpm design "
            "point calibrated to the measured 0.796 at 87.6 mm. Second: meets the "
            "thrust criterion only. Third: composite score = 100*(T90/(1.2*56.31)) "
            "+ 30*(T90/(1.2*67.67)) - 1.0*airframe_delta_mm - 0.2*max(0, stack_mm-84) "
            "- 20*(single-duct 6-stage) - 15*(tandem) - 20*(D/87.6 - 1). The score "
            "rewards thrust margin and penalises fuselage cross-section change, "
            "axial stack over the current duct, architecture change and blade root "
            "moment. It is a decision aid, not a physics result."
            % RPM_DESIGN
        ),
        rows=rows,
        ranked=[
            dict(rank=i + 1, key=r["key"], label=r["label"],
                 thrust_eta090_N=r["thrust_N"]["0.90"],
                 dmax_eta090_N=r["dmax_N"]["0.90"],
                 margin_vs_56p31_eta090=r["margins_vs_drag"][DRAG_ADJ]["0.90"],
                 margin_vs_67p67_eta090=r["margins_vs_drag"][DRAG_STRESS]["0.90"],
                 margin_vs_79p35_eta090=r["margins_vs_drag"][DRAG_SCOREBOARD]["0.90"],
                 meets_adj_90=r["meets_adj_90"],
                 meets_stress_90=r["meets_stress_90"],
                 fits_current_fuselage=r["geometry"]["fits_current_fuselage"],
                 airframe_delta_mm=r["geometry"]["airframe_delta_mm"],
                 stage_stack_mm=r["geometry"]["stage_stack_mm"],
                 root_bending_index=r["structure"]["root_bending_index_vs_shipped"],
                 risk_flag=r["structure"]["risk_flag"],
                 score=round(r["score"], 2))
            for i, r in enumerate(ranked)
        ],
        best_direction=best_entry,
        needs=needs,
        gates=gates,
        checks=checks,
        provenance=dict(
            actuator_disk="round58_design_revision.py thrust_for (validated there "
                          "against closure_momentum: 77.20 N at 2274 W shaft, eta "
                          "0.853 vs model 77.9 N at eta 0.85, 0.9%)",
            drag="round59_drag_basis.json: 56.31 N adjudicated (band 55.34-56.88); "
                 "55.33 outer skin; 56.58 area-scaled; 67.67 closed-solid ceiling; "
                 "79.35 1.596 m body (inadmissible). Also 44.64 (omits duct) and "
                 "74.17 (CFD, inadmissible) recorded but not used.",
            geometry="round59_drag_basis.json: compliant STL 1.349988 m x 0.718855 m, "
                     "fuselage 171.95 x 139.31 mm, max pair 2 x 85.97 mm, max single "
                     "139.3 mm, existing exhaust cap 77.3 mm, hub 26 mm",
            duct="round-38 axisymmetric duct 54.08 mm long, 138.04 mm OD, measured "
                 "external drag 20.36 N both ducts; round-42 lengthened to 83.58 mm "
                 "for the 131.91 mm fan; duct_design.json 2x130.59 annulus 0.025726 m2",
            stage_stack="stage_geometry.json measured axial extents 40.82 / 36.14 / "
                        "31.74 mm = 108.70 mm; render_stages.py 9 mm inter-stage gap "
                        "=> 126.70 mm for 3 stages",
            esc="round59_hardware_gates.json: 2700 W -> 60.81 A bus, 66.10 A/phase "
                "nominal, 61.69 A bus / 67.06 A phase at sag; 60 A/phase rating; "
                "70 A required; copper worst phase 65.1 A at 18 um",
            thermal="round59_hardware_gates.json: loss 395.28 W/motor; ESC 157.16 C "
                    "vs 100 C; winding 181.64 C vs 155 C; r_esc 0.898 K/W, "
                    "r_sa 0.2315 K/W needed",
            structure="tip Mach gate 0.85 (staged_blades.py LIMITS); measured tip "
                      "Mach at 480 km/h 0.796 (87.6 mm) and 0.854 (100 mm) "
                      "(coupled_design_480.json, ceiling_proof.json) -> design rpm "
                      "%.0f; Va stage 1 149.77 m/s (bemt_detail.py); root index "
                      "~(D/87.6)^2 from blade_root_stress.py (centrifugal dominant)"
                      % RPM_DESIGN,
        ),
        limits=[
            "Analytical actuator-disk only; no blade-element, CFD or stage-efficiency "
            "solve. eta is an input swept 0.85-0.99, not a prediction.",
            "Drag bases are inherited and disagree by up to 42% (55.3-79.35 N); the "
            "adjudicated 56.31 N is a measured-occlusion proxy with a 55.34-56.88 N "
            "band, not a CFD force. 79.35 N belongs to the 1.596 m body and is "
            "inadmissible for the 1.35 m compliant airframe; 44.64 N omits the "
            "measured 20.36 N duct drag; 74.17 N is an inadmissible CFD result.",
            "Fuselage drag deltas are first-order estimates (Cf/FF/Q from the "
            "round-38 build-up, assumed 1.0 m fuselage length) and are only used "
            "for the widening/tallening rows; duct lengthening drag is not included "
            "and could add several to ~20 N depending on whether the lengthened duct "
            "keeps the measured blunt-ring form factor (ff 7.44) or fairs out.",
            "Stage stack length is scaled linearly with D from the measured 87.6 mm "
            "3-stage stack; blade chord may not scale exactly with D.",
            "Root bending index is a scaling flag, not a stress. No FEA of the "
            "larger blades; no flutter or Campbell analysis; root fillet undefined.",
            "Single-duct 6-stage alternatives assume 6 stages in series in one duct; "
            "no stage matching, pressure-rise or surge analysis was done, and the "
            "6-stage stack (298-422 mm) may be impractical inside a 1.35 m airframe.",
            "ESC and thermal gates are direction-independent (same 2.7 kW/motor) and "
            "fail for every direction; no cooling solution is designed here.",
            "No mass, CG, landing-gear or structural-weight penalty was added for a "
            "wider/taller fuselage; those would worsen the larger directions.",
            "Tip-Mach rpm limits use stage-1 inflow Va 149.77 m/s; other stages see "
            "different axial velocities.",
            "The 2 x 85.97 mm pair fits the fuselage width by only 0.01 mm; it is a "
            "geometric envelope check, not an installation design (duct capture "
            "between wing roots, wall thickness and tip clearance are not modelled).",
        ],
    )

    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1)
        fh.write("\n")

    # --- console -----------------------------------------------------------
    print("=" * 108)
    print("ROUND 59 DIRECTION TRADE -- 6 x 2700 W (%.0f W elec -> %.0f W shaft), 480 km/h" % (P_ELEC, P_SH))
    print("=" * 108)
    print("  drag bases: adjudicated 56.31 N (band 55.34-56.88); stress 67.67; scoreboard 79.35 (inadmissible 1.596 m body)")
    print("  +20%% requirement at eta 0.90: 67.57 N (56.31), 81.20 N (67.67), 95.22 N (79.35)")
    print("  compliant fuselage 171.95 x 139.31 mm; max pair 2 x 85.97; max single 139.3; exhaust cap 77.3 mm")
    print()
    print("  %-38s %8s %8s %8s %8s %8s %7s %6s %5s" % (
        "direction", "A m2", "T.90 N", "dmax90", "m56.31", "m67.67", "stack", "w/h+", "risk"))
    for r in ranked:
        g = r["geometry"]
        print("  %-38s %8.5f %8.1f %8.1f %+7.1f%% %+7.1f%% %7.0f %6.1f %5s%s" % (
            r["label"], r["area_m2"], r["thrust_N"]["0.90"], r["dmax_N"]["0.90"],
            100 * r["margins_vs_drag"][DRAG_ADJ]["0.90"],
            100 * r["margins_vs_drag"][DRAG_STRESS]["0.90"],
            g["stage_stack_mm"], g["airframe_delta_mm"], r["structure"]["risk_flag"],
            "" if r["meets_adj_90"] else "  [short]"))
    print()
    print("  BEST: %s -- T90 %.1f N, dmax %.1f N, margin vs 56.31 N = %+.1f%%" % (
        best["label"], best["thrust_N"]["0.90"], best["dmax_N"]["0.90"],
        100 * best["margins_vs_drag"][DRAG_ADJ]["0.90"]))
    print("  eta required for +20%%: 56.31 N -> %.3f, 67.67 N -> %.3f, 79.35 N -> %.3f" % (
        best["eta_required"][DRAG_ADJ], best["eta_required"][DRAG_STRESS],
        best["eta_required"][DRAG_SCOREBOARD]))
    print("  ESC: 66.10 A/phase nominal, 67.06 A at sag vs 60 A rating -> FAIL (needs 70 A/phase)")
    print("  Thermal: 395.3 W/motor loss; ESC 157 C vs 100 C, winding 182 C vs 155 C -> FAIL")
    print("  Stage stack: 108.7 mm (126.7 with gaps) vs 54.08 mm duct -> FAIL for all directions")
    print()
    print("  checks:")
    for c in checks:
        print("    [%s] %s (%s)" % ("PASS" if c["ok"] else "FAIL", c["name"], c["detail"]))
    n_bad = sum(1 for c in checks if not c["ok"])
    print("  checks: %d/%d pass" % (len(checks) - n_bad, len(checks)))
    print("  wrote %s" % OUT)
    return 0 if n_bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
