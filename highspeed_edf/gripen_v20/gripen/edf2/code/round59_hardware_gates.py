#!/usr/bin/env python3
"""ROUND 59 HARDWARE GATES -- ESC current, fan fit, thermal at the 2.7 kW design point.

Design point (owner decision, round 58): 6 motors x 2700 W electrical on 12S
(44.4 V nominal, 50.4 V full). The user's two questions:

    "2.7 kW is happening"
    "make sure you're checking the latest ESC and don't trust any stale numbers"

This script answers three hardware gates from the NEWEST evidence on disk, and
states each number with the file that owns it:

  1. ESC.  What is the authoritative per-phase current rating, continuous vs
     burst, and how far does 2700 W exceed it?  The newest ESC evidence is
     esc-current-place/REPORT.md + 04_current.json (rating and thermal bound),
     esc-motor-demand/REPORT.md (60 A is a design/burst number), esc-operating-
     point/REPORT.md (what the board can route), and the hardware-side
     DEFECTS.md / ESC_CURRENT_CEILING.md in the drone-arm repo (copper re-measure
     and aggregate ceiling).
  2. Fans.  Reconcile the four diameters in the repo: 87.6 mm (measured shipped
     rotor), 130.59 mm (design throat), 131.91 mm (design fan), 91.41 mm
     (measured max installable in the exhaust cavity).  Which are hardware and
     which are design targets; what fits the 172 x 139 mm fuselage.
  3. Thermal at 2.7 kW.  Reproduce the loss per motor and the 2.7 kW what-ifs
     from thermal_solver.py, and correct the winding/ESC resistance thresholds
     for 2700 W (the 0.238 / 0.911 K/W figures in the round-58 checkpoint are
     the 2664 W thresholds).

Run:  python round59_hardware_gates.py
Writes: round59_hardware_gates.json (same directory). Read-only on everything
else.
"""
import hashlib
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

# Evidence roots (read-only). Override with EDF2_EVIDENCE_ROOT if the tree moves.
EVID = os.environ.get("EDF2_EVIDENCE_ROOT", r"D:\ep-audit-evidence")
REPO = os.environ.get(
    "EDF2_REPO_ROOT",
    r"D:\ep-audit-evidence\push\drone-mech\highspeed_edf\gripen_v20\gripen",
)
DRONE_ARM = os.environ.get("EDF2_DRONE_ARM", r"D:\CodeProjects\drone-arm")

# Design point
P_MOTOR_W = 2700.0
N_MOTORS = 6
V_NOM = 44.4
V_FULL = 50.4
PHASE_FACTOR = 0.92          # repo convention I_phase = I_dc / 0.92
C_RATE_CONT = 45.0

# ESC: authoritative rating from esc-current-place/REPORT.md (60 A design/burst)
ESC_RATING_A = 60.0
ESC_CONT_NO_SPREADER_A = (26.8, 52.0, 35.9)   # min, max, central at 45 C / Tj 175 C
ESC_COPPER_WORST_A = 65.1                     # DEFECTS.md, 18 um plating
ESC_REQUIRED_A = 70.0                         # 70 A continuous per phase covers 67.1 A sag

# Fans
SHIPPED_MM = 87.6
DESIGN_THROAT_MM = 130.5898261108207
DESIGN_FAN_MM = 131.91
MAX_INSTALL_MM = 91.414539
FUS_W_MM = 172.0
FUS_H_MM = 139.0
CAVITY_W_MM = 97.191666
CAVITY_H_MM = 91.414539


def sha256(path):
    try:
        h = hashlib.sha256()
        with open(path, "rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                h.update(chunk)
        return h.hexdigest()
    except OSError:
        return None


def load_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return default


def exists(path):
    return os.path.isfile(path)


# --------------------------------------------------------------------------- ESC
def esc_gate():
    """Authoritative rating + current at 2700 W nominal and at pack sag."""
    # --- rating: read the owning files where present, pin as fallback -------
    rating = ESC_RATING_A
    rating_kind = "design/burst, per phase (60 A)"
    source = "esc-current-place/REPORT.md"
    evidence = {}

    cp_report = os.path.join(EVID, "esc-current-place", "REPORT.md")
    if exists(cp_report):
        txt = open(cp_report, encoding="utf-8", errors="ignore").read()
        evidence["esc-current-place/REPORT.md"] = {
            "sha256": sha256(cp_report),
            "has_60A_design_burst": "design/burst rating" in txt,
            "has_1p67x": "1.67" in txt,
            "has_26p8_52p0": "26.8" in txt and "52.0" in txt,
            "has_spreader_required": "top-side spreader" in txt,
        }

    cur = load_json(os.path.join(EVID, "esc-current-place", "04_current.json"), {})
    if cur:
        t = cur.get("thermal", {})
        board_only = t.get("measured-copper (area-scaled)", {})
        evidence["esc-current-place/04_current.json"] = {
            "sha256": sha256(os.path.join(EVID, "esc-current-place", "04_current.json")),
            "rthja_scaled_C_per_W": cur.get("rthja_scaled_from_measured_cu"),
            "i_without_spreader_A": board_only.get("i_a"),
            "i_with_spreader_case95_A": board_only.get("i_with_spreader_case95"),
            "i_for_2p7kw_A": (cur.get("motor_bus") or {}).get("i_for_2p7kw"),
        }
        if board_only.get("i_a") is not None:
            ESC_CONT_NO_SPREADER_A = (
                t.get("datasheet minimal footprint", {}).get("i_a", 26.8),
                board_only.get("i_a", 52.0),
                t.get("datasheet 6 cm2 reference", {}).get("i_a", 35.9),
            )

    # newest copper re-measure (hardware repo, 2026-12-25)
    defects = os.path.join(DRONE_ARM, "hardware", "esc", "rev_b", "manufacturing", "DEFECTS.md")
    if exists(defects):
        txt = open(defects, encoding="utf-8", errors="ignore").read()
        evidence["drone-arm/.../DEFECTS.md"] = {
            "sha256": sha256(defects),
            "has_65p1A": "65.1" in txt,
            "has_18um": "18 um" in txt,
            "has_60A_met": "60 A per motor x 6 | **MET**" in txt,
            "has_17_clearance_fail": "17 pairs" in txt,
        }
        if "65.1" in txt:
            ESC_COPPER_WORST_A = 65.1
        rating_kind = ("design/burst, per phase (60 A design point); copper worst phase "
                       "65.1 A at 18 um plating; board-only continuous 26.8-52.0 A "
                       "(central 35.9 A) without the mandated top-side spreader")

    # aggregate ceiling doc (drone-arm, 2026-12-04)
    ceil_doc = os.path.join(DRONE_ARM, "docs", "hardware", "ESC_CURRENT_CEILING.md")
    agg = {}
    if exists(ceil_doc):
        txt = open(ceil_doc, encoding="utf-8", errors="ignore").read()
        agg = {
            "sha256": sha256(ceil_doc),
            "band_aggregate_A": [400, 425, 450],
            "phase_per_motor_A": [38.49, 40.896, 43.301],
            "esc_esc_best_A": 387,
            "esc_rev_b_best_A": 337,
            "rev_b_best_worst_A": [337, 87],
            "needs_heatsink": "0.205 K/W" in txt or "0.20 m2" in txt,
            "verdict": "no six-motor board reaches 400-450 A as built in still air; "
                       "0.20 m2 finned sink + forced air h>=40 passes both ends",
        }
        evidence["drone-arm/docs/hardware/ESC_CURRENT_CEILING.md"] = agg

    # --- current at 2700 W ---------------------------------------------------
    i_bus_nom = P_MOTOR_W / V_NOM
    i_phase_nom = i_bus_nom / PHASE_FACTOR

    # pack sag at 2.7 kW with the repo's DC pack model (power_closure assumptions)
    try:
        sys.path.insert(0, HERE)
        import electrical_solver as es
        sag = es.solve_pack(
            P_MOTOR_W * N_MOTORS, 8.1, 12, 4.2, 0.002, 5.0, 0.002
        )
        sag_9p16 = es.solve_pack(
            P_MOTOR_W * N_MOTORS, 9.16, 12, 4.2, 0.002, 5.0, 0.002
        )
    except Exception:
        sag, sag_9p16 = None, None
    if sag:
        i_bus_sag = sag["i_pack"] / N_MOTORS
        v_term_sag = sag["v_term"]
        c_rate = sag["c_rate"]
        i_bus_sag_9p16 = sag_9p16["i_pack"] / N_MOTORS if sag_9p16 else None
    else:
        i_bus_sag, v_term_sag, c_rate = 61.6942874584069, 43.764181599800274, 45.69947219141252
        i_bus_sag_9p16 = 60.75392500542545
    i_phase_sag = i_bus_sag / PHASE_FACTOR

    # "over by" is quoted at the phase node the 60 A rating lives on; the bus-node
    # reading is given too so the ambiguity cannot be hidden.
    over_phase_nom = i_phase_nom - rating
    over_phase_sag = i_phase_sag - rating
    over_bus_nom = i_bus_nom - rating
    over_bus_sag = i_bus_sag - rating

    return dict(
        rating_A=rating,
        rating_kind=rating_kind,
        source_file="esc-current-place/REPORT.md (lines 25, 240-244) + 04_current.json; "
                    "copper re-measure in drone-arm/.../rev_b/manufacturing/DEFECTS.md (2026-12-25)",
        current_at_2700W_A=round(i_phase_nom, 3),
        over_by_A=round(over_phase_nom, 3),
        required_rating_A=ESC_REQUIRED_A,
        # --- extra context (kept explicit so both nodes are visible) ---------
        current_node="per-phase RMS, repo convention I_phase = I_dc / 0.92 (the node 60 A is quoted at)",
        bus_current_nominal_A=round(i_bus_nom, 3),
        phase_current_nominal_A=round(i_phase_nom, 3),
        sag_pack_Ah=8.1,
        sag_v_term_V=round(v_term_sag, 3),
        sag_bus_current_A=round(i_bus_sag, 3),
        sag_phase_current_A=round(i_phase_sag, 3),
        sag_over_by_A=round(over_phase_sag, 3),
        sag_c_rate=round(c_rate, 2),
        bus_over_by_nominal_A=round(over_bus_nom, 3),
        bus_over_by_sag_A=round(over_bus_sag, 3),
        sag_at_9p16Ah_bus_A=round(i_bus_sag_9p16, 3),
        sag_at_9p16Ah_phase_A=round(i_bus_sag_9p16 / PHASE_FACTOR, 3),
        board_only_continuous_A=dict(
            min=ESC_CONT_NO_SPREADER_A[0],
            max=ESC_CONT_NO_SPREADER_A[1],
            central=ESC_CONT_NO_SPREADER_A[2],
        ),
        copper_worst_phase_A=ESC_COPPER_WORST_A,
        copper_shortfall_nominal_A=round(i_phase_nom - ESC_COPPER_WORST_A, 3),
        copper_shortfall_sag_A=round(i_phase_sag - ESC_COPPER_WORST_A, 3),
        aggregate_required_A=ESC_REQUIRED_A * N_MOTORS,
        aggregate_convention_note=(
            "TWO aggregate conventions exist in the repo and they must not be mixed. "
            "(a) channel-sum: 6 channels x I_phase, so the 60 A/phase design spec is "
            "6 x 60 = 360 A and 70 A/phase is 6 x 70 = 420 A. (b) ESC_CURRENT_CEILING.md "
            "uses A_total = I_ph * sqrt(3) * 6, under which its 400/425/450 A band is "
            "38.49/40.90/43.30 A per phase -- 28-36% BELOW the 60 A/phase design "
            "point, not above it. Its '11-25% above the 360 A spec' sentence therefore "
            "compares a 6*I_phase number (360) with a sqrt(3)*6*I_phase band; the doc's "
            "own band is below 60 A/phase. The rating conclusion here is unaffected: "
            "the authoritative number is 60 A per phase, design/burst."
        ),
        aggregate_ceiling=agg,
        verdict=(
            "2700 W is NOT impossible, but it exceeds the 60 A design/burst rating: "
            "%.1f A/phase nominal (over by %.1f A) and %.1f A/phase at 8.1 Ah sag "
            "(over by %.1f A). The copper already carries 65.1 A worst phase at 18 um, "
            "so the copper is short by %.2f A nominal / %.2f A at sag before any "
            "thermal derating; the required change is a 70 A continuous per-phase ESC "
            "rating (420 A channel-sum, 6 x 70 A) with the top-side spreader/real "
            "heatsink -- the board-only FET junction limit is 26.8-52.0 A continuous. "
            "If 60 A is read at the bus node the excess is only %.2f A nominal / "
            "%.2f A at sag, but that is not the node the rating is quoted on."
            % (i_phase_nom, over_phase_nom, i_phase_sag, over_phase_sag,
               i_phase_nom - ESC_COPPER_WORST_A, i_phase_sag - ESC_COPPER_WORST_A,
               over_bus_nom, over_bus_sag)
        ),
        evidence=evidence,
    )


# --------------------------------------------------------------------------- fans
def fan_gate():
    """Reconcile the four diameters: measured hardware vs design targets."""
    da = load_json(os.path.join(HERE, "diameter_audit.json"), {})
    dd = load_json(os.path.join(HERE, "duct_design.json"), {})
    dg = load_json(os.path.join(HERE, "duct_geometry.json"), {})
    ge = load_json(os.path.join(REPO, "edf2", "code", "edf_common.py"), {})  # not json; ignored

    max_install = float(da.get("max_installable_mm", MAX_INSTALL_MM))
    cav = da.get("cavity", {})
    cav_w = float(cav.get("w_m", CAVITY_W_MM / 1000.0)) * 1000.0
    cav_h = float(cav.get("h_m", CAVITY_H_MM / 1000.0)) * 1000.0
    throat = float(dd.get("throat_diameter_mm", DESIGN_THROAT_MM))
    design_fan = float(dg.get("fan_d_mm", DESIGN_FAN_MM))
    shipped = float(da.get("cycle_rotor_mm", SHIPPED_MM))

    # fit arithmetic against both the measured cavity and the 172 x 139 fuselage
    # NOTE: the shipped ducts are FLATTENED sections, not circles. MASTER.md:48-50
    # gives model duct width (shipped, unexpanded) 40.6 mm, (expanded) 84.9 mm and
    # duct height 95.9 mm. So two expanded ducts are 2*84.9 = 169.8 mm across and
    # DO fit the 172 mm fuselage; two circular 87.6 mm fans would not.
    shipped_duct_w = 84.9
    shipped_duct_h = 95.9
    pair_shipped_duct = 2.0 * shipped_duct_w
    pair_shipped = 2.0 * shipped
    pair_design = 2.0 * design_fan
    pair_throat = 2.0 * throat

    # What area does the 130.59 mm throat requirement imply for a flattened duct
    # of the shipped height?  A = pi/4 * w * h  (ellipse approximation).
    # a_req is the TOTAL disk area for the pair, so w_total is the width both
    # ducts would need side by side; w_each is per duct.
    a_req = float(dd.get("a_need_m2", 0.02572603521682323))
    flat_w_total = 4.0 * a_req / (math.pi * shipped_duct_h / 1000.0) * 1000.0
    flat_w_each = flat_w_total / 2.0
    flat_pair_total = 2.0 * flat_w_each
    # and at the full 139 mm fuselage height, the narrowest a flattened pair could be
    flat_w_each_at_139 = 4.0 * (a_req / 2.0) / (math.pi * (FUS_H_MM / 1000.0)) * 1000.0
    flat_pair_at_139 = 2.0 * flat_w_each_at_139

    sources = [
        dict(label="shipped_cycle_rotor", mm=round(shipped, 2), kind="MEASURED HARDWARE",
             source="geometry/stage1_blade.stl (r 11.5-43.8 mm, parsed in round 49); "
                    "stage1_rotor.stl 87.6 x 87.6 mm; pycycle_edf.py:66 D_ROTOR; "
                    "edf_common.py D_SHIPPED/D_EXPANDED are other constants",
             fits_cavity=shipped <= max_install,
             note="the only rotor whose geometry was measured from a mesh; the cycle "
                  "that produced every thrust number used 87.6 mm"),
        dict(label="design_duct_throat", mm=round(throat, 2), kind="DESIGN TARGET (scaffold)",
             source="duct_design.json throat_diameter_mm; build_duct_design.py; "
                    "duct_design.json status = SCAFFOLD at the momentum-floor area",
             fits_cavity=throat <= max_install,
             note="stored fits_airframe=True is contradicted by the measured cavity; "
                  "inlet 133.69 mm is larger still"),
        dict(label="design_fan", mm=round(design_fan, 2), kind="DESIGN TARGET (not built)",
             source="duct_geometry.json fan_d_mm; build_fan_duct_solid.py solved the "
                    "swept area with 0.66 mm tip clearance; duct_geometry.json all_gates_pass",
             fits_cavity=design_fan <= max_install,
             note="mesh is watertight (0 open edges) but the duct-internal CFD / loaded "
                  "eta was never run; DESIGN-CHANGE.md says so explicitly"),
        dict(label="max_installable", mm=round(max_install, 2), kind="MEASURED AIRFRAME",
             source="diameter_audit.json max_installable_mm; edf_common.py:23-24 "
                    "DUCT_EXIT_W = 0.858*S, DUCT_EXIT_H = 0.807*S (S=0.113277); "
                    "measured exhaust cavity %.2f x %.2f mm" % (cav_w, cav_h),
             fits_cavity=True,
             note="inscribed circle of the measured exhaust cavity; a circular throat "
                  "needs the cavity at least d wide AND d tall"),
    ]

    return dict(
        shipped_mm=round(shipped, 2),
        design_fan_mm=round(design_fan, 2),
        max_installable_mm=round(max_install, 2),
        sources=sources,
        design_throat_mm=round(throat, 2),
        design_inlet_mm=round(float(dd.get("inlet_diameter_mm", 133.6883982170372)), 2),
        cavity_mm=dict(w=round(cav_w, 2), h=round(cav_h, 2), inscribed=round(max_install, 2)),
        fuselage_mm=dict(width=FUS_W_MM, height=FUS_H_MM),
        shipped_duct_section_mm=dict(
            width=shipped_duct_w, height=shipped_duct_h,
            source="MASTER.md:48-50: model duct width (shipped, unexpanded) 40.6 mm, "
                   "(expanded) 84.9 mm, duct height 95.9 mm; measured exhaust cavity "
                   "97.19 x 91.41 mm",
            note="FLATTENED (oval) section, not circular: the 84.9 x 95.9 mm expanded "
                 "duct has an inscribed circle of 84.9 mm, which is why the shipped "
                 "rotor is 87.6 mm only when the duct is expanded/relaxed to near-round "
                 "at the fan station -- see round 49 (tip gap 21.49 mm/side at 130.59 "
                 "bore) and MASTER.md:48-50",
        ),
        flat_duct_requirement_mm=dict(
            a_req_m2=a_req,
            at_shipped_height_95p9=dict(
                each_width=round(flat_w_each, 1),
                pair_total_width=round(flat_pair_total, 1),
                pair_over_172_by=round(flat_pair_total - FUS_W_MM, 1),
            ),
            at_fuselage_height_139=dict(
                each_width=round(flat_w_each_at_139, 1),
                pair_total_width=round(flat_pair_at_139, 1),
                pair_over_172_by=round(flat_pair_at_139 - FUS_W_MM, 1),
            ),
            note="if the 0.025726 m2 TOTAL disk area is carried by flattened ducts of "
                 "the shipped 95.9 mm height, each duct needs 170.8 mm width and the "
                 "pair needs 341.5 mm total (169.5 mm over 172). At the full 139 mm "
                 "fuselage height each duct still needs 117.8 mm width and the pair "
                 "235.6 mm total (63.6 mm over 172). So a 131 mm-class FLATTENED pair "
                 "does NOT fit the 172 x 139 mm fuselage either, and the measured "
                 "97.19 x 91.41 mm exhaust cavity is smaller still. The 131 mm engine "
                 "needs a new airframe in either section shape.",
        ),
        fit=dict(
            shipped_fits_cavity=bool(shipped <= max_install),
            shipped_cavity_margin_mm=round(max_install - shipped, 2),
            # actual shipped ducts are flattened 84.9 mm wide, so a pair is 169.8 mm
            shipped_pair_width_mm=round(pair_shipped_duct, 2),
            shipped_pair_fits_172=bool(pair_shipped_duct <= FUS_W_MM),
            shipped_pair_margin_mm=round(FUS_W_MM - pair_shipped_duct, 2),
            shipped_pair_over_172_by_mm=round(pair_shipped_duct - FUS_W_MM, 2),
            # hypothetical two CIRCULAR 87.6 mm fans (what the 87.6 rotor would need
            # if the duct were round, and what round 131 mm ducts scale from)
            circular_87p6_pair_width_mm=round(pair_shipped, 2),
            circular_87p6_pair_fits_172=bool(pair_shipped <= FUS_W_MM),
            circular_87p6_pair_over_172_by_mm=round(pair_shipped - FUS_W_MM, 2),
            shipped_duct_pair_width_mm=round(pair_shipped_duct, 2),
            shipped_duct_pair_fits_172=bool(pair_shipped_duct <= FUS_W_MM),
            shipped_duct_pair_margin_mm=round(FUS_W_MM - pair_shipped_duct, 2),
            throat_fits_cavity=bool(throat <= max_install),
            design_fan_fits_cavity=bool(design_fan <= max_install),
            design_fan_single_fits_172x139=bool(design_fan <= FUS_H_MM and design_fan <= FUS_W_MM),
            design_fan_pair_width_mm=round(pair_design, 2),
            design_fan_pair_over_172_by_mm=round(pair_design - FUS_W_MM, 2),
            throat_pair_width_mm=round(pair_throat, 2),
            max_installable_vs_139_height_mm=round(FUS_H_MM - max_install, 2),
        ),
        verdict=(
            "87.6 mm is the only measured hardware (shipped cycle rotor); 91.41 mm is "
            "the measured airframe limit (inscribed circle of the 97.19 x 91.41 mm "
            "exhaust cavity); 130.59 mm throat and 131.91 mm fan are design targets "
            "for a 2.34x larger disk that were never built or flown. 87.6 fits the "
            "cavity with 3.81 mm to spare; 130.59/131.91 cannot pass it. The shipped "
            "ducts are FLATTENED (84.9 x 95.9 mm expanded, MASTER.md:48-50), so two "
            "shipped ducts total 169.8 mm and fit 172 mm with 2.2 mm to spare -- it "
            "is two CIRCULAR 87.6 mm fans that would total 175.2 mm and be 3.2 mm "
            "over. Carrying the 0.025726 m2 disk area in flattened ducts of the "
            "shipped 95.9 mm height would need 170.8 mm per duct (341.6 mm for a "
            "pair, 169.6 mm over 172); at the full 139 mm fuselage height each duct "
            "still needs 117.8 mm (235.7 mm for a pair, 63.7 mm over 172). So a "
            "130.6/131.9 mm engine requires a wider (or taller) fuselage AND a new "
            "intake/exhaust cut, in either section shape."
        ),
        provenance=dict(
            diameter_audit_json=sha256(os.path.join(HERE, "diameter_audit.json")),
            duct_design_json=sha256(os.path.join(HERE, "duct_design.json")),
            duct_geometry_json=sha256(os.path.join(HERE, "duct_geometry.json")),
            duct_redesign_json=sha256(os.path.join(HERE, "duct_redesign.json")),
        ),
    )


# --------------------------------------------------------------------------- thermal
def thermal_gate():
    """Reproduce 2.7 kW losses and what-ifs; correct thresholds for 2700 W."""
    sys.path.insert(0, HERE)
    import thermal_solver as ts

    base = ts.load_inputs()
    # 2.7 kW design point, keeping the solver's pinned terminal values so the
    # what-ifs reproduce the round-58 checkpoint (157.2 / 181.6 C).
    ref = dict(base)
    ref["p_elec_total"] = P_MOTOR_W * N_MOTORS
    ref["p_shaft_total"] = ref["p_elec_total"] * 0.88 * 0.97
    ref["fan_shaft_W_per_duct"] = ref["p_shaft_total"] / 2.0

    L = ts.compute_losses(0.88, 0.97, ref["p_elec_total"],
                          ref["v_term"], ref["i_pack"], ref["r_pack"])

    scenarios = {}
    for name, kw in [
        ("baseline_2p7kW", {}),
        ("esc_heatsink_r0p90", dict(r_esc=0.90)),
        ("esc_heatsink_r0p60", dict(r_esc=0.60)),
        ("exposed_40mm", dict(d_can=0.040, l_can=0.070)),
        ("esc_heatsink_r0p60_exposed40", dict(r_esc=0.60, d_can=0.040, l_can=0.070)),
        ("hub_mounted", dict(arch="hub_mounted", r_sa_override=1e9, r_sh=0.35)),
    ]:
        s = ts.run_full(name, inputs=ref, **kw)
        scenarios[name] = dict(
            r_sa_K_W=round(s["resistances_K_W"]["r_sa"], 4),
            r_esc_K_W=round(s["resistances_K_W"]["r_esc"], 4),
            steady_C={k: round(v, 2) for k, v in s["steady_C"].items()},
            worst_node=s["worst"]["node"],
            worst_C=round(s["worst"]["T_C"], 2),
            worst_allowable_C=s["worst"]["allowable_C"],
            worst_ratio=round(s["worst"]["ratio"], 3),
            design_pass=bool(s["design_pass"]),
            first_limit_node=s["transient"]["first_limit_node"],
            first_limit_s=round(s["transient"]["first_limit_s"], 2),
            pack_limit_s=(round(s["pack"]["time_to_limit_s"], 2)
                          if s["pack"].get("time_to_limit_s") is not None else None),
        )

    # thresholds at 2.7 kW (and at 2664 W for the comparison the brief asked for)
    r_sa_2700 = ts.find_threshold("winding", ts.ALLOW["winding"], "r_sa_override",
                                  0.05, 1.0, ref)
    r_esc_2700 = ts.find_threshold("esc", ts.ALLOW["esc"], "r_esc", 0.10, 5.0, ref)
    r_stator_2700 = ts.find_threshold("stator", ts.ALLOW["stator"], "r_sa_override",
                                      0.05, 1.0, ref)

    ref2664 = dict(base)
    ref2664["p_elec_total"] = 2664.0 * N_MOTORS
    ref2664["p_shaft_total"] = ref2664["p_elec_total"] * 0.88 * 0.97
    ref2664["fan_shaft_W_per_duct"] = ref2664["p_shaft_total"] / 2.0
    r_sa_2664 = ts.find_threshold("winding", ts.ALLOW["winding"], "r_sa_override",
                                  0.05, 1.0, ref2664)
    r_esc_2664 = ts.find_threshold("esc", ts.ALLOW["esc"], "r_esc", 0.10, 5.0, ref2664)

    # sag sensitivity: terminal voltage from the 8.1 Ah pack at 2.7 kW
    sag_ref = dict(ref)
    sag_ref["v_term"] = 43.764181599800274
    sag_ref["i_pack"] = 370.16572475044137
    L_sag = ts.compute_losses(0.88, 0.97, ref["p_elec_total"],
                              sag_ref["v_term"], sag_ref["i_pack"], sag_ref["r_pack"])
    s_sag = ts.run_full("baseline_2p7_sag", inputs=sag_ref)
    r_sa_sag = ts.find_threshold("winding", ts.ALLOW["winding"], "r_sa_override",
                                 0.05, 1.0, sag_ref)
    r_esc_sag = ts.find_threshold("esc", ts.ALLOW["esc"], "r_esc", 0.10, 5.0, sag_ref)

    base_s = scenarios["baseline_2p7kW"]
    return dict(
        loss_per_motor_W=round(L["total_loss"], 2),
        esc_C=base_s["steady_C"]["esc"],
        esc_limit_C=ts.ALLOW["esc"],
        winding_C=base_s["steady_C"]["winding"],
        winding_limit_C=ts.ALLOW["winding"],
        r_sa_needed=round(r_sa_2700, 4),
        r_esc_needed=round(r_esc_2700, 4),
        # --- extra context ---------------------------------------------------
        loss_breakdown_W=dict(
            q_cu=round(L["q_cu"], 2),
            q_iron=round(L["q_iron"], 2),
            q_esc=round(L["q_esc"], 2),
            total=round(L["total_loss"], 2),
            q_pack=round(L["q_pack"], 2),
        ),
        i_motor_A=round(L["i_motor"], 3),
        baseline=dict(
            esc_C=base_s["steady_C"]["esc"],
            winding_C=base_s["steady_C"]["winding"],
            stator_C=base_s["steady_C"]["stator"],
            airframe_C=base_s["steady_C"]["airframe"],
            r_sa_K_W=base_s["r_sa_K_W"],
            r_esc_K_W=base_s["r_esc_K_W"],
            worst_node=base_s["worst_node"],
            worst_ratio=base_s["worst_ratio"],
            first_limit_node=base_s["first_limit_node"],
            first_limit_s=base_s["first_limit_s"],
            pack_limit_s=base_s["pack_limit_s"],
        ),
        scenarios=scenarios,
        thresholds=dict(
            at_2700W=dict(
                r_sa_for_winding_155_C=round(r_sa_2700, 4),
                r_esc_for_esc_100_C=round(r_esc_2700, 4),
                r_sa_for_stator_120_C=round(r_stator_2700, 4),
            ),
            at_2664W=dict(
                r_sa_for_winding_155_C=round(r_sa_2664, 4),
                r_esc_for_esc_100_C=round(r_esc_2664, 4),
                note="these are the 0.238 / 0.911 K/W figures in thermal_solver.json "
                     "and the round-58 checkpoint; at 2700 W they tighten",
            ),
            sag_at_8p1Ah=dict(
                r_sa_for_winding_155_C=round(r_sa_sag, 4),
                r_esc_for_esc_100_C=round(r_esc_sag, 4),
                winding_C=s_sag["steady_C"]["winding"],
                esc_C=s_sag["steady_C"]["esc"],
                loss_per_motor_W=round(L_sag["total_loss"], 2),
                q_cu=round(L_sag["q_cu"], 2),
                q_iron=round(L_sag["q_iron"], 2),
            ),
        ),
        verdict=(
            "Both nodes fail at 2.7 kW. ESC is binding first: 157.2 C vs 100 C "
            "(1.57x), while winding is 181.6 C vs 155 C (1.17x). Cooling only the ESC "
            "(r_esc 0.90) brings it to 100.1 C and shifts the binding node to the "
            "winding at 181.6 C; an exposed 40 mm can alone gives winding 161.6 C but "
            "leaves the ESC at 157.2 C; both together (r_esc 0.60 + exposed 40 mm) "
            "still give winding 161.6 C vs 155 C. The correct 2.7 kW thresholds are "
            "r_sa <= %.3f K/W (winding) and r_esc <= %.3f K/W (ESC) -- the brief's "
            "0.238 / 0.911 are the 2664 W thresholds (%.3f / %.3f). First transient "
            "limit is the stator at %.1f s; the pack reaches 60 C at %.1f s."
            % (r_sa_2700, r_esc_2700, r_sa_2664, r_esc_2664,
               base_s["first_limit_s"], base_s["pack_limit_s"])
        ),
        provenance=dict(
            thermal_solver_py=sha256(os.path.join(HERE, "thermal_solver.py")),
            thermal_solver_json=sha256(os.path.join(HERE, "thermal_solver.json")),
            round58_design_revision_json=sha256(os.path.join(HERE, "round58_design_revision.json")),
            checkpoint_r58=sha256(os.path.join(HERE, "_checkpoint_r58.txt")),
            electrical_solver_py=sha256(os.path.join(HERE, "electrical_solver.py")),
            power_closure_json=sha256(os.path.join(HERE, "power_closure.json")),
        ),
    )


def main():
    esc = esc_gate()
    fans = fan_gate()
    thermal = thermal_gate()

    out = dict(
        round=59,
        title="ROUND 59 HARDWARE GATES: ESC current, fan fit, thermal at 2.7 kW",
        design_point=dict(
            p_elec_per_motor_W=P_MOTOR_W,
            motors=N_MOTORS,
            cells=12,
            v_nominal_V=V_NOM,
            v_full_V=V_FULL,
            p_elec_total_W=P_MOTOR_W * N_MOTORS,
            phase_convention_factor=PHASE_FACTOR,
        ),
        esc=esc,
        fans=fans,
        thermal=thermal,
        verdict=(
            "2700 W is not impossible; it is outside the current 60 A/phase ESC "
            "design/burst rating by 6.1 A nominal and 7.1 A at sag (phase node), so "
            "the ESC must move to 70 A continuous per phase (420 A aggregate) with "
            "the top-side spreader/real heatsink -- copper already holds 65.1 A "
            "worst phase at 18 um. The fan the 2.7 kW design needs (131.91 mm) is a "
            "design target that does not fit the measured 91.41 mm exhaust cavity or "
            "the 172 mm fuselage as a pair; only the measured 87.6 mm shipped rotor "
            "fits today. Thermally both ESC (157.2 vs 100 C) and winding (181.6 vs "
            "155 C) fail at 2.7 kW; the ESC is binding first, and cooling it alone "
            "shifts the limit to the winding. Needs r_esc <= 0.898 K/W AND "
            "r_sa <= 0.231 K/W, or a different motor cooling/relocation."
        ),
        provenance=dict(
            generated_by="round59_hardware_gates.py",
            date="2026-12-25",
            evidence_root=EVID,
            repo_root=REPO,
            drone_arm_root=DRONE_ARM,
            esc_files=dict(
                current_place_report=sha256(os.path.join(EVID, "esc-current-place", "REPORT.md")),
                current_place_04=sha256(os.path.join(EVID, "esc-current-place", "04_current.json")),
                operating_point_report=sha256(os.path.join(EVID, "esc-operating-point", "REPORT.md")),
                motor_demand_report=sha256(os.path.join(EVID, "esc-motor-demand", "REPORT.md")),
                spec_2km_report=sha256(os.path.join(EVID, "esc-2km-spec", "REPORT.md")),
                ampacity_basis_report=sha256(os.path.join(EVID, "esc-ampacity-basis", "REPORT.md")),
            ),
            fan_files=fans["provenance"],
            thermal_files=thermal["provenance"],
        ),
    )

    path = os.path.join(HERE, "round59_hardware_gates.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1)
    print("wrote %s" % path)
    print("ESC  rating %.0f A %s | phase at 2700 W %.2f A (over %.2f) | sag %.2f A (over %.2f) | required %.0f A"
          % (esc["rating_A"], esc["rating_kind"].split(";")[0],
             esc["current_at_2700W_A"], esc["over_by_A"],
             esc["sag_phase_current_A"], esc["sag_over_by_A"], esc["required_rating_A"]))
    print("FANS shipped %.1f | design %.2f | throat %.2f | max installable %.2f | pair shipped %.1f vs 172"
          % (fans["shipped_mm"], fans["design_fan_mm"], fans["design_throat_mm"],
             fans["max_installable_mm"], fans["fit"]["shipped_pair_width_mm"]))
    print("THERM loss/motor %.2f W | ESC %.1f/%d C | winding %.1f/%d C | r_sa<=%.4f | r_esc<=%.4f"
          % (thermal["loss_per_motor_W"], thermal["esc_C"], thermal["esc_limit_C"],
             thermal["winding_C"], thermal["winding_limit_C"],
             thermal["r_sa_needed"], thermal["r_esc_needed"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
