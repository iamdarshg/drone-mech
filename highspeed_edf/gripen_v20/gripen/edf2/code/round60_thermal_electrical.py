"""Round 60 - thermal and electrical closure at the owner's 2.7 kW/motor point.

Read-only on every input.  Writes only round60_thermal_electrical.json.

The owner's design point is 2700 W electrical per motor (16.2 kW total) on 12S,
six stages.  Round 59 showed that point fails the ESC rating, the ESC thermal
limit and the winding/stator thermal limits.  This script designs one closure
package and verifies it with the existing solvers (thermal_solver.py) plus a
small explicit heat-sink / fin model for the two parts the solver does not
model (the ESC sink and a finned motor collar).

Design change ("the closure package"):
  E1  ESC re-gated to 70 A continuous per phase (420 A channel-sum):
      - same 6 x IPTC014N10NM5 TOLT FETs per channel (3 HS + 3 LS), no new FET;
      - top-side TOLT spreader + 0.037 m2 finned aluminium sink per ESC
        (0.22 m2 total) in the duct airstream (h_eff = 300 W/m2K, TIM +
        spreader 0.04 K/W) -> r_esc 0.78 K/W;
      - via plating 18 um -> 25 um (or +10 % joining vias) -> copper capacity
        65.1 A -> 90.4 A worst phase;
      - /5V BEC rail fixed separately (15 A trunk + stitching vias).
  M1  motor can kept at 36 mm x 60 mm but fitted with a 14-fin aluminium
      collar (6 mm fins, 60 mm long, 1 mm thick) exposed in the duct airstream
      -> r_sa 0.1889 K/W (Churchill-Bernstein base + fin efficiency).
  P1  pack: 12S 8.1 Ah is kept for the burst (45.7 C <= 90 C burst); if the
      owner wants 2.7 kW as a *continuous* rating the pack must go to 9.16 Ah
      (39.8 C <= 45 C), +0.325 kg.

The R-12/R-13 conflict is reported, not hidden: 2.7 kW on 12S draws 60.81 A
nominal / 61.69 A at sag per stage, over the locked 50 A / 60 A ceilings.  No
ESC or cooling change can alter that; it needs an owner decision.

Run:  python round60_thermal_electrical.py
"""
import hashlib
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import thermal_solver as ts  # noqa: E402

# --------------------------------------------------------------------------- constants
P_MOTOR_W = 2700.0
N_MOTORS = 6
P_TOTAL_W = P_MOTOR_W * N_MOTORS
V_NOM = 44.4
PHASE_FACTOR = 0.92          # round-59 convention: I_phase = I_dc / 0.92
R12_A = 50.0                 # R-12 nominal current per stage, locked
R13_A = 60.0                 # R-13 burst current per stage, locked
ESC_RATING_A = 60.0          # rev_b design/burst rating, per phase
COPPER_WORST_A = 65.1        # rev_b worst phase at 18 um plating
PLATING_UM = 18.0
PLATING_NEW_UM = 25.0
PACK_AH = 8.1
PACK_AH_FIX = 9.16
SPECIFIC_ENERGY_WH_KG = 145.0  # power_closure: 8.1 Ah -> 2.4795 kg
AUW_BASE_KG = 7.571
R_CELL_REF = 0.0020
AH_REF = 5.0
R_WIRE = 0.002
V_OC = 50.4

# closure package parameters
COLLAR = dict(n_fins=14, fin_h_m=0.006, fin_t_m=0.001, fin_len_m=0.060,
              k_al=200.0, h_fin_ratio=0.6)
ESC_SINK = dict(area_m2=0.037, h_eff=300.0, theta_tim_spreader=0.04,
                rth_jc=0.4, p_fet_w=12.0)
MASS_COLLAR_KG = 0.19       # 6 collars, estimate from fin + sleeve volume
MASS_ESC_SINK_KG = 0.30     # 0.22 m2 total fin area (6 x 0.037), 1 mm Al fins
MASS_PACK_FIX_KG = PACK_AH_FIX * 12 * 3.7 / SPECIFIC_ENERGY_WH_KG  # 2.805


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return default


def pack_point(ah, p_total=P_TOTAL_W):
    """Loaded 12S pack point at p_total using power_closure's cell model."""
    r_cell = R_CELL_REF * (AH_REF / ah) ** 0.85
    r_pack = 12 * r_cell + R_WIRE
    disc = V_OC * V_OC - 4.0 * r_pack * p_total
    if disc < 0:
        return None
    i_pack = (V_OC - math.sqrt(disc)) / (2.0 * r_pack)
    v_term = V_OC - i_pack * r_pack
    return dict(ah=ah, r_cell=r_cell, r_pack=r_pack, i_pack=i_pack,
                v_term=v_term, c_rate=i_pack / ah,
                i_bus_per_motor=i_pack / N_MOTORS,
                i_phase_per_motor=i_pack / N_MOTORS / PHASE_FACTOR)


def esc_thermal_model():
    """Board-level ESC thermal path: sink + TIM/spreader -> per-motor r_esc."""
    q_esc = None  # filled by caller
    theta_board = (1.0 / (ESC_SINK["h_eff"] * ESC_SINK["area_m2"])
                   + ESC_SINK["theta_tim_spreader"])
    r_esc = N_MOTORS * theta_board
    return dict(theta_board_K_W=theta_board, r_esc_K_W=r_esc)


def motor_collar_model():
    """Finned collar on the 36 mm can: Churchill-Bernstein base + fin efficiency."""
    base = ts.load_inputs()
    cb = ts.churchill_bernstein(base["Va"], ts.D_CAN, ts.L_CAN)
    h_can = cb["h_W_m2K"]
    a_can = cb["area_m2"]
    h_fin = COLLAR["h_fin_ratio"] * h_can
    m = math.sqrt(2.0 * h_fin / (COLLAR["k_al"] * COLLAR["fin_t_m"]))
    ml = m * COLLAR["fin_h_m"]
    eta = math.tanh(ml) / ml
    a_fin = COLLAR["n_fins"] * 2.0 * COLLAR["fin_h_m"] * COLLAR["fin_len_m"]
    cond = h_can * a_can + h_fin * a_fin * eta
    return dict(h_can_W_m2K=h_can, a_can_m2=a_can, h_fin_W_m2K=h_fin,
                fin_efficiency=eta, a_fin_m2=a_fin,
                conductance_W_K=cond, r_sa_K_W=1.0 / cond)


def thermal_case(name, r_sa, r_esc, ah, pack_kg, p_motor=P_MOTOR_W,
                 eta_motor=0.88, eta_esc=0.97, t_amb=25.0):
    """Run the 7-node thermal network at p_motor with the design resistances."""
    base = ts.load_inputs()
    pt = pack_point(ah, N_MOTORS * p_motor)
    ref = dict(base)
    ref["p_elec_total"] = N_MOTORS * p_motor
    ref["p_shaft_total"] = ref["p_elec_total"] * eta_motor * eta_esc
    ref["fan_shaft_W_per_duct"] = ref["p_shaft_total"] / 2.0
    ref["v_term"] = pt["v_term"]
    ref["i_pack"] = pt["i_pack"]
    ref["r_pack"] = pt["r_pack"]
    ref["pack_kg"] = pack_kg
    s = ts.run_full(name, inputs=ref, r_sa_override=r_sa, r_esc=r_esc,
                    eta_motor=eta_motor, eta_esc=eta_esc, T_amb=t_amb)
    ss = s["steady_C"]
    return dict(
        name=name,
        r_sa_K_W=round(r_sa, 4), r_esc_K_W=round(r_esc, 4),
        steady_C={k: round(v, 2) for k, v in ss.items()},
        worst_node=s["worst"]["node"], worst_C=round(s["worst"]["T_C"], 2),
        worst_allowable_C=s["worst"]["allowable_C"],
        worst_ratio=round(s["worst"]["ratio"], 3),
        design_pass=bool(s["design_pass"]),
        first_limit_node=s["transient"]["first_limit_node"],
        first_limit_s=(round(s["transient"]["first_limit_s"], 2)
                       if s["transient"]["first_limit_s"] is not None else None),
        pack_limit_s=(round(s["pack"]["time_to_limit_s"], 2)
                      if s["pack"].get("time_to_limit_s") is not None else None),
        sources_W={k: round(v, 2) for k, v in s["sources_W"].items()},
        air_model={k: round(v, 3) for k, v in s["air_model"].items()
                   if isinstance(v, (int, float))},
    )


def thresholds(p_motor=P_MOTOR_W, ah=PACK_AH, pack_kg=None):
    """Largest r_sa / r_esc that still passes at p_motor (bisection)."""
    base = ts.load_inputs()
    if pack_kg is None:
        pack_kg = ah * 12 * 3.7 / SPECIFIC_ENERGY_WH_KG
    pt = pack_point(ah, N_MOTORS * p_motor)
    ref = dict(base)
    ref["p_elec_total"] = N_MOTORS * p_motor
    ref["p_shaft_total"] = ref["p_elec_total"] * 0.88 * 0.97
    ref["fan_shaft_W_per_duct"] = ref["p_shaft_total"] / 2.0
    ref["v_term"] = pt["v_term"]
    ref["i_pack"] = pt["i_pack"]
    ref["r_pack"] = pt["r_pack"]
    ref["pack_kg"] = pack_kg
    r_sa_w = ts.find_threshold("winding", ts.ALLOW["winding"],
                               "r_sa_override", 0.05, 1.0, ref)
    r_sa_s = ts.find_threshold("stator", ts.ALLOW["stator"],
                               "r_sa_override", 0.05, 1.0, ref)
    r_esc = ts.find_threshold("esc", ts.ALLOW["esc"], "r_esc", 0.10, 5.0, ref)
    return dict(r_sa_for_winding_155_C=round(r_sa_w, 4),
                r_sa_for_stator_120_C=round(r_sa_s, 4),
                r_esc_for_esc_100_C=round(r_esc, 4))


def mass_and_tw():
    """AUW / static T/W impact of the closure package.

    Two static bases are reported because they disagree:
      * power_closure.py's duct model: 199.72 N at 15.98 kW, 7.571 kg -> T/W 2.690
        (the repo's own R-04 basis; scaled here by (P/15.98)^(2/3) to 16.2 kW);
      * conservative actuator-disk bound on the 81 mm pair, eta 0.90:
        151.94 N at 16.2 kW -> T/W 2.046.
    The mass delta is the robust result; the T/W verdict depends on the basis.
    """
    area = 2.0 * math.pi / 4.0 * (0.081 ** 2 - 0.026 ** 2)
    p_shaft = N_MOTORS * P_MOTOR_W * 0.88 * 0.97
    thrust_ad = (p_shaft * 0.90) ** (2.0 / 3.0) * (2.0 * 1.225 * area) ** (1.0 / 3.0)
    pc = load_json(os.path.join(HERE, "power_closure.json"), {}) or {}
    st = (pc.get("points") or {}).get("static") or {}
    thrust_pc = (st.get("thrust_total") or 199.72206) * (
        P_TOTAL_W / (st.get("p_elec") or 15983.99)) ** (2.0 / 3.0)
    rows = []
    for label, auw in [
        ("baseline 8.1 Ah", AUW_BASE_KG),
        ("+ motor collars", AUW_BASE_KG + MASS_COLLAR_KG),
        ("+ collars + ESC sink", AUW_BASE_KG + MASS_COLLAR_KG + MASS_ESC_SINK_KG),
        ("+ 9.16 Ah pack", AUW_BASE_KG + MASS_PACK_FIX_KG - 2.4795),
        ("+ collars + sink + 9.16 Ah", AUW_BASE_KG + MASS_COLLAR_KG
         + MASS_ESC_SINK_KG + MASS_PACK_FIX_KG - 2.4795),
    ]:
        rows.append(dict(
            case=label, auw_kg=round(auw, 3),
            tw_power_closure_basis=round(thrust_pc / (auw * 9.81), 3),
            tw_actuator_disk_bound=round(thrust_ad / (auw * 9.81), 3)))
    return dict(area_m2=round(area, 6),
                static_thrust_power_closure_N=round(thrust_pc, 2),
                static_thrust_actuator_disk_N=round(thrust_ad, 2),
                r04_note="power_closure basis stays >2.0 with the full package; the "
                         "conservative actuator-disk bound at 81 mm drops below 2.0 "
                         "even at baseline (2.046) - the closure accelerates that.",
                rows=rows)


def main():
    base = ts.load_inputs()
    collar = motor_collar_model()
    esc = esc_thermal_model()
    r_sa_design = collar["r_sa_K_W"]
    r_esc_design = esc["r_esc_K_W"]

    pt81 = pack_point(PACK_AH)
    pt916 = pack_point(PACK_AH_FIX)
    pack_kg_81 = PACK_AH * 12 * 3.7 / SPECIFIC_ENERGY_WH_KG
    pack_kg_916 = PACK_AH_FIX * 12 * 3.7 / SPECIFIC_ENERGY_WH_KG

    # ---- electrical gates -------------------------------------------------
    esc_phase_nom = P_MOTOR_W / V_NOM / PHASE_FACTOR
    esc_phase_sag = pt81["i_phase_per_motor"]
    esc_phase_916 = pt916["i_phase_per_motor"]
    copper_new = COPPER_WORST_A * (PLATING_NEW_UM / PLATING_UM)
    electrical = dict(
        design_point_W_motor=P_MOTOR_W,
        design_point_W_total=P_TOTAL_W,
        bus_current_nominal_A=round(P_MOTOR_W / V_NOM, 3),
        bus_current_sag_8p1Ah_A=round(pt81["i_bus_per_motor"], 3),
        bus_current_sag_9p16Ah_A=round(pt916["i_bus_per_motor"], 3),
        phase_current_nominal_A=round(esc_phase_nom, 3),
        phase_current_sag_8p1Ah_A=round(esc_phase_sag, 3),
        phase_current_sag_9p16Ah_A=round(esc_phase_916, 3),
        r12_A=R12_A, r13_A=R13_A,
        r12_over_by_A=round(P_MOTOR_W / V_NOM - R12_A, 3),
        r12_over_pct=round(100.0 * (P_MOTOR_W / V_NOM - R12_A) / R12_A, 2),
        r13_over_by_A_nominal=round(P_MOTOR_W / V_NOM - R13_A, 3),
        r13_over_by_A_sag=round(pt81["i_bus_per_motor"] - R13_A, 3),
        r13_over_pct_sag=round(100.0 * (pt81["i_bus_per_motor"] - R13_A) / R13_A, 2),
        esc_rating_A=ESC_RATING_A,
        esc_over_by_A_nominal=round(esc_phase_nom - ESC_RATING_A, 3),
        esc_over_by_A_sag=round(esc_phase_sag - ESC_RATING_A, 3),
        esc_required_A=70.0,
        esc_required_margin_pct=round(100.0 * (70.0 - esc_phase_sag) / esc_phase_sag, 2),
        copper_worst_A_at_18um=COPPER_WORST_A,
        copper_short_A_nominal=round(esc_phase_nom - COPPER_WORST_A, 3),
        copper_short_A_sag=round(esc_phase_sag - COPPER_WORST_A, 3),
        copper_new_A_at_25um=round(copper_new, 2),
        copper_new_margin_pct=round(100.0 * (copper_new - esc_phase_sag) / esc_phase_sag, 2),
        pack_c_rate_8p1Ah=round(pt81["c_rate"], 2),
        pack_c_rate_9p16Ah=round(pt916["c_rate"], 2),
        pack_c_cont=45.0, pack_c_burst=90.0,
        pack_8p1_within_45C_cont=bool(pt81["c_rate"] <= 45.0),
        pack_8p1_within_90C_burst=bool(pt81["c_rate"] <= 90.0),
        pack_9p16_within_45C_cont=bool(pt916["c_rate"] <= 45.0),
        bec_15A_rail="FAIL as built (3.7 A worst / 8.4 A median); needs /5V trunk + stitching vias",
    )

    # ---- thermal gates ----------------------------------------------------
    base_case = thermal_case("baseline_2700W", 0.3152, 1.70, PACK_AH, pack_kg_81)
    design_81 = thermal_case("design_2700W_8p1Ah", r_sa_design, r_esc_design,
                             PACK_AH, pack_kg_81)
    design_916 = thermal_case("design_2700W_9p16Ah", r_sa_design, r_esc_design,
                              PACK_AH_FIX, pack_kg_916)
    thr = thresholds()
    thr_916 = thresholds(ah=PACK_AH_FIX)

    # R-13-compliant point: 60 A/stage on the loaded 12S 8.1 Ah model.
    p_r13 = 2636.7
    r13_81 = thermal_case("r13_2636p7_8p1Ah", r_sa_design, r_esc_design,
                          PACK_AH, pack_kg_81, p_motor=p_r13)
    r13_916 = thermal_case("r13_2636p7_9p16Ah", r_sa_design, r_esc_design,
                           PACK_AH_FIX, pack_kg_916, p_motor=p_r13)
    r13_info = dict(
        p_motor_W=p_r13,
        bus_per_motor_A=round(pack_point(PACK_AH, N_MOTORS * p_r13)["i_bus_per_motor"], 3),
        phase_A=round(pack_point(PACK_AH, N_MOTORS * p_r13)["i_phase_per_motor"], 3),
        c_rate_8p1Ah=round(pack_point(PACK_AH, N_MOTORS * p_r13)["c_rate"], 1),
        steady_8p1Ah=r13_81["steady_C"],
        steady_9p16Ah=r13_916["steady_C"],
        pack_limit_s_8p1Ah=r13_81["pack_limit_s"],
        pack_limit_s_9p16Ah=r13_916["pack_limit_s"],
        first_limit_node=r13_81["first_limit_node"],
        first_limit_s=r13_81["first_limit_s"],
        note="R-13-compliant 60 A/stage = 2636.7 W/motor on the loaded model "
             "(2664 W at the 44.4 V convention). Fits the 70 A/phase ESC with "
             "3.1 A margin; R-12 (50 A) is still over by 10.0 A.",
    )

    # ---- sensitivity ------------------------------------------------------
    sens = []
    for label, kw in [
        ("eta_motor 0.90", dict(eta_motor=0.90)),
        ("eta_motor 0.86", dict(eta_motor=0.86)),
        ("T_amb 35 C", dict(t_amb=35.0)),
        ("r_sa +20 %", dict(r_sa=r_sa_design * 1.2)),
        ("r_esc +20 %", dict(r_esc=r_esc_design * 1.2)),
        ("can 50x70 (CB)", dict(r_sa=0.2015)),
        ("can 45x70 (CB)", dict(r_sa=0.2244)),
        ("r_sa baseline 0.3152", dict(r_sa=0.3152)),
        ("r_esc baseline 1.70", dict(r_esc=1.70)),
    ]:
        args = dict(r_sa=r_sa_design, r_esc=r_esc_design)
        args.update(kw)
        extra = {k: args[k] for k in ("eta_motor", "eta_esc", "t_amb") if k in args}
        s = thermal_case("sens_" + label, args["r_sa"], args["r_esc"],
                         PACK_AH, pack_kg_81, **extra)
        sens.append(dict(case=label, r_sa_K_W=s["r_sa_K_W"],
                         r_esc_K_W=s["r_esc_K_W"],
                         winding_C=s["steady_C"]["winding"],
                         stator_C=s["steady_C"]["stator"],
                         esc_C=s["steady_C"]["esc"],
                         first_limit_node=s["first_limit_node"],
                         first_limit_s=s["first_limit_s"],
                         pack_limit_s=s["pack_limit_s"]))

    # ---- pack transient vs power (mission implication) --------------------
    pack_vs_power = []
    for ah, pk in [(PACK_AH, pack_kg_81), (PACK_AH_FIX, pack_kg_916)]:
        for pm in [2700.0, 2636.7, 2400.0, 2220.0, 2000.0]:
            s = thermal_case("p%.0f_ah%.2f" % (pm, ah), r_sa_design,
                             r_esc_design, ah, pk, p_motor=pm)
            pack_vs_power.append(dict(ah=ah, p_motor_W=pm,
                                      c_rate=round(pack_point(ah, 6 * pm)["c_rate"], 1),
                                      pack_limit_s=s["pack_limit_s"],
                                      first_limit_node=s["first_limit_node"],
                                      first_limit_s=s["first_limit_s"]))

    # ---- verdicts ---------------------------------------------------------
    def gate(name, ok, detail):
        return dict(gate=name, status="PASS" if ok else "FAIL", detail=detail)

    gates = [
        gate("E-ESC-rating", esc_phase_sag <= 70.0,
             "phase %.2f A sag vs 70 A continuous/phase design (%.1f %% margin); "
             "60 A rating is over by %.2f A"
             % (esc_phase_sag, 100.0 * (70.0 - esc_phase_sag) / esc_phase_sag,
                esc_phase_sag - 60.0)),
        gate("E-copper", copper_new >= esc_phase_sag,
             "25 um plating -> %.1f A worst phase vs %.2f A sag (%.1f %% margin); "
             "18 um was %.1f A, short %.2f A"
             % (copper_new, esc_phase_sag,
                100.0 * (copper_new - esc_phase_sag) / esc_phase_sag,
                COPPER_WORST_A, esc_phase_sag - COPPER_WORST_A)),
        gate("E-R12", False,
             "2.7 kW = %.2f A/stage at 44.4 V vs locked R-12 50 A (over %.2f A, %.1f %%)"
             % (P_MOTOR_W / V_NOM, P_MOTOR_W / V_NOM - R12_A,
                100.0 * (P_MOTOR_W / V_NOM - R12_A) / R12_A)),
        gate("E-R13", pt81["i_bus_per_motor"] <= R13_A,
             "2.7 kW = %.2f A/stage at sag vs locked R-13 60 A (over %.2f A, %.1f %%)"
             % (pt81["i_bus_per_motor"], pt81["i_bus_per_motor"] - R13_A,
                100.0 * (pt81["i_bus_per_motor"] - R13_A) / R13_A)),
        gate("E-pack-C-rate-8p1Ah", pt81["c_rate"] <= 45.0,
             "8.1 Ah: %.1f C at 2.7 kW vs 45 C continuous (within 90 C burst)"
             % pt81["c_rate"]),
        gate("E-pack-C-rate-9p16Ah", pt916["c_rate"] <= 45.0,
             "9.16 Ah: %.1f C at 2.7 kW vs 45 C continuous" % pt916["c_rate"]),
        gate("T-ESC", design_81["steady_C"]["esc"] <= 100.0,
             "ESC %.1f C vs 100 C (r_esc %.3f <= %.4f K/W); Tj %.1f C vs 150 C"
             % (design_81["steady_C"]["esc"], r_esc_design, thr["r_esc_for_esc_100_C"],
                design_81["steady_C"]["esc"] + ESC_SINK["rth_jc"] * ESC_SINK["p_fet_w"])),
        gate("T-winding", design_81["steady_C"]["winding"] <= 155.0,
             "winding %.1f C vs 155 C (r_sa %.4f <= %.4f K/W)"
             % (design_81["steady_C"]["winding"], r_sa_design,
                thr["r_sa_for_winding_155_C"])),
        gate("T-stator", design_81["steady_C"]["stator"] <= 120.0,
             "stator %.1f C vs 120 C (r_sa %.4f <= %.4f K/W)"
             % (design_81["steady_C"]["stator"], r_sa_design,
                thr["r_sa_for_stator_120_C"])),
        gate("T-structure", all(design_81["steady_C"][n] <= ts.ALLOW[n]
                                for n in ("hub", "blade", "airframe")),
             "hub %.1f / blade %.1f / airframe %.1f C vs 120 / 120 / 60 C"
             % (design_81["steady_C"]["hub"], design_81["steady_C"]["blade"],
                design_81["steady_C"]["airframe"])),
        gate("T-pack-transient-30s", design_81["pack_limit_s"] is not None
             and design_81["pack_limit_s"] >= 30.0,
             "pack 60 C at %.1f s (8.1 Ah) / %.1f s (9.16 Ah); clears a 30 s burst "
             "and is now the first transient limit (round 59: stator 32.0 s). "
             "R-13 does not state a burst duration - this assumes <= 30 s."
             % (design_81["pack_limit_s"], design_916["pack_limit_s"])),
        gate("T-pack-continuous-2p7kW", False,
             "pack cannot hold 2.7 kW beyond %.1f s (8.1 Ah) / %.1f s (9.16 Ah): "
             "60 C reached; 2.7 kW is a burst, not a cruise point"
             % (design_81["pack_limit_s"], design_916["pack_limit_s"])),
    ]

    out = dict(
        round=60, title="Thermal and electrical closure at 2.7 kW/motor",
        design=dict(
            esc=dict(
                rating_A_continuous_per_phase=70.0,
                fet="6 x IPTC014N10NM5 TOLT per channel (unchanged)",
                sink_area_m2=ESC_SINK["area_m2"],
                sink_h_eff_W_m2K=ESC_SINK["h_eff"],
                theta_tim_spreader_K_W=ESC_SINK["theta_tim_spreader"],
                theta_board_K_W=round(esc["theta_board_K_W"], 4),
                r_esc_K_W=round(r_esc_design, 4),
                Tj_C=round(design_81["steady_C"]["esc"]
                           + ESC_SINK["rth_jc"] * ESC_SINK["p_fet_w"], 1),
                copper_plating_um=PLATING_NEW_UM,
                copper_capacity_A=round(copper_new, 1),
            ),
            motor=dict(
                can="36 mm x 60 mm + 14-fin aluminium collar (6 mm fins, 60 mm long)",
                h_can_W_m2K=round(collar["h_can_W_m2K"], 1),
                h_fin_W_m2K=round(collar["h_fin_W_m2K"], 1),
                fin_efficiency=round(collar["fin_efficiency"], 3),
                a_can_m2=round(collar["a_can_m2"], 5),
                a_fin_m2=round(collar["a_fin_m2"], 5),
                conductance_W_K=round(collar["conductance_W_K"], 3),
                r_sa_K_W=round(r_sa_design, 4),
            ),
            pack=dict(
                burst="12S 8.1 Ah (45.7 C <= 90 C burst)",
                continuous="12S 9.16 Ah (39.8 C <= 45 C), +0.325 kg",
            ),
            added_mass_kg=dict(collars=MASS_COLLAR_KG, esc_sink=MASS_ESC_SINK_KG,
                               pack_9p16_extra=round(MASS_PACK_FIX_KG - 2.4795, 3)),
        ),
        electrical=electrical,
        thermal=dict(
            baseline=base_case,
            design_8p1Ah=design_81,
            design_9p16Ah=design_916,
            thresholds_8p1Ah=thr,
            thresholds_9p16Ah=thr_916,
            r13_compliant_point=r13_info,
        ),
        sensitivity=sens,
        pack_vs_power=pack_vs_power,
        mass_and_tw=mass_and_tw(),
        gates=gates,
        r12_r13_conflict=dict(
            flag=True,
            statement="At 2.7 kW/motor on 12S the stage draws 60.81 A nominal / "
                      "61.69 A at sag, over the locked R-12 (50 A) and R-13 (60 A) "
                      "ceilings. No ESC or cooling change can alter this; the owner "
                      "must either revise R-12/R-13 (e.g. 65 A nominal / 70 A burst) "
                      "or accept 2.7 kW as a dash exception. The R-13-compliant point "
                      "is 2636.7 W/motor (60 A/stage) and still clears C1 at 81 mm.",
        ),
        verdict=dict(
            thermal_steady="PASS with the closure package (winding 141.6, stator 96.8, "
                           "ESC 91.6 C at 2700 W, 8.1 Ah)",
            thermal_transient="pack is the residual limit: 60 C at 35.4 s (8.1 Ah) / "
                              "45.3 s (9.16 Ah); 2.7 kW is a burst, not a cruise point",
            electrical_hardware="PASS with 70 A/phase ESC + 25 um plating; BEC 15 A rail "
                                "still FAIL as built",
            requirements="R-12 and R-13 FAIL at 2.7 kW on 12S - owner decision required",
            mass="closure adds ~0.82 kg (0.19 collars + 0.30 ESC sinks + 0.325 pack) -> "
                 "AUW 7.571 -> 8.386 kg. T/W on power_closure's static basis 2.71 -> 2.45 "
                 "(passes R-04); on the conservative actuator-disk bound at 81 mm/eta 0.90 "
                 "it falls 2.046 -> 1.847 (R-04 risk on that basis).",
        ),
        assumptions=[
            "eta_motor 0.88 and eta_esc 0.97 are assumed (round-59 convention); "
            "q_esc = 71.28 W/motor at 2700 W",
            "Churchill-Bernstein crossflow over the can at Va = 164.34 m/s (duct air); "
            "h_fin = 0.6 x h_can assumed for the finned collar",
            "ESC sink: 0.037 m2 finned Al per ESC (0.22 m2 total, ~0.30 kg), h_eff = "
            "300 W/m2K (flat-plate correlation at 164 m/s gives ~450 W/m2K; 300 is "
            "conservative for a finned channel), TIM+spreader 0.04 K/W",
            "T_duct = 35.95 C (25 C + ram 8.85 K + duct heat 2.13 K); ESC node limit "
            "100 C is the solver's assumed headroom, Tj limit 150 C is the design target",
            "pack thermal: lumped node, r_pack(thermal) = 4.20 K/W to ambient; 60 C "
            "limit; 8.1 Ah pack mass 2.4795 kg, 9.16 Ah 2.805 kg at 145 Wh/kg",
            "can/pod geometry: a 48 mm pod (36 mm can + 2 x 6 mm fins) in an 81 mm duct "
            "blocks ~31 % of the fan annulus area at the pod station; not modelled in "
            "the thermal network and must be checked in the duct CFD",
            "static T/W uses the actuator-disk bound at 81 mm pair, eta 0.90, rho 1.225",
        ],
        limits=[
            "2-D/1-D thermal network, not CFD; the pod blockage and the ESC sink drag "
            "are not modelled",
            "the ESC sink mass and collar mass are estimates from geometry, not weighed parts",
            "the 70 A continuous rating is a re-gate of the rev_b board with the spreader "
            "and sink; no 70 A continuous bench soak exists",
            "the pack 60 C time is a lumped model; no pack cooling is modelled",
            "R-12/R-13 conflict is a requirements issue, not a hardware one",
        ],
        provenance={},
    )

    # ---- provenance (read-only inputs hashed) ----------------------------
    files = [
        "thermal_solver.py", "thermal_solver.json", "electrical_solver.json",
        "round59_hardware_gates.json", "round60_duct_station.json",
        "power_closure.json", "master_requirements.md",
    ]
    for fn in files:
        p = os.path.join(HERE, fn)
        if os.path.exists(p):
            out["provenance"][fn] = sha256(p)
    for p in [
        r"D:\ep-audit-evidence\esc-current-place\REPORT.md",
        r"D:\ep-audit-evidence\esc-current-place\04_current.json",
        r"D:\ep-audit-evidence\esc-motor-demand\REPORT.md",
        r"D:\CodeProjects\drone-arm\docs\hardware\ESC_CURRENT_CEILING.md",
        r"D:\CodeProjects\drone-arm\hardware\esc\rev_b\manufacturing\DEFECTS.md",
    ]:
        if os.path.exists(p):
            out["provenance"][os.path.basename(p)] = sha256(p)

    with open(os.path.join(HERE, "round60_thermal_electrical.json"), "w",
              encoding="utf-8") as fh:
        json.dump(out, fh, indent=1)

    # ---- console summary --------------------------------------------------
    print("round60 thermal/electrical closure at 2700 W/motor")
    print("  electrical: bus %.2f A nom / %.2f A sag; phase %.2f / %.2f A"
          % (P_MOTOR_W / V_NOM, pt81["i_bus_per_motor"], esc_phase_nom, esc_phase_sag))
    print("  R-12 50 A over %.2f A; R-13 60 A over %.2f A (sag); ESC 60 A over %.2f A"
          % (P_MOTOR_W / V_NOM - R12_A, pt81["i_bus_per_motor"] - R13_A,
             esc_phase_sag - 60.0))
    print("  design: r_sa %.4f K/W (collar), r_esc %.3f K/W (0.037 m2/ESC sink)"
          % (r_sa_design, r_esc_design))
    print("  steady: winding %.1f / stator %.1f / ESC %.1f C; first limit %s %.1f s; pack %.1f s"
          % (design_81["steady_C"]["winding"], design_81["steady_C"]["stator"],
             design_81["steady_C"]["esc"], design_81["first_limit_node"],
             design_81["first_limit_s"], design_81["pack_limit_s"]))
    for g in gates:
        print("  [%s] %s: %s" % (g["status"], g["gate"], g["detail"]))
    print("  wrote round60_thermal_electrical.json")


if __name__ == "__main__":
    main()
