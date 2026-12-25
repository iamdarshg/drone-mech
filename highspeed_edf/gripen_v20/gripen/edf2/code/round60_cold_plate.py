"""Round 60c - sizing the active pack-cooling hardware behind the sustained point.

Round 60b found that holding 2.7 kW/motor continuously needs the pack-to-ambient
resistance r_pack <= 0.0143 K/W (q_pack ~ 2.46 kW, pack <= 60 C, ambient 25 C).
That is a *number*, not hardware.  This script sizes the hardware and checks the
part that is easy to miss: the heat has to leave the aircraft.

The chain is
    cells -> cold plate -> coolant -> skin exchanger -> air
and every link is sized here:
  1. cold plate: channel wetted area for a water-glycol loop at h 2000-5000 W/m2K
  2. pump: flow for a chosen coolant rise; pump power from flow x loop dP / eff,
     and it is added back to q because the pump's work is also heat
  3. air-side rejection: UA = q / dT, then heat-transfer area at the air-side h
  4. the air-side h itself, from the Reynolds analogy on the drag basis's own Cf
     (so the heat-transfer estimate is tied to the drag number the project
     already trusts), cross-checked against a flat-plate correlation
  5. pack-capacity trade: a bigger pack lowers q_pack (I^2 R falls with 1/Ah)
     but adds mass; this is the other lever on the sustained point
  6. T/W impact of the added mass on both the power_closure and actuator-disk
     static bases

Read-only on every input; writes only round60_cold_plate.json.
Run:  python round60_cold_plate.py
"""
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import thermal_solver as ts  # noqa: E402
import round60_thermal_electrical as te  # noqa: E402

# --------------------------------------------------------------------------- constants
P_DESIGN = 2700.0
PACK_AH = 8.1
T_AMB = 25.0
PACK_ALLOW_C = ts.ALLOW["pack"]            # 60 C
T_SKIN_ALLOW_C = ts.ALLOW["airframe"]      # 60 C, printed PLA Tg
RHO_AIR = 1.225
CP_AIR = 1005.0
CP_WATER = 4180.0
RHO_WATER = 1000.0
V0 = 480.0 / 3.6
Q_DYN = 0.5 * RHO_AIR * V0 * V0           # 16484 Pa at 480 km/h
WETTED_M2 = 0.9228                         # round59_drag_basis.json
CF = 0.002728                              # round59_drag_basis.json (validated)
AUW_BASE_KG = 7.571

# Air-side h from the Reynolds analogy on the project's own Cf:
#   St = Cf/2 * Pr^(-2/3),  h = St * rho * cp * V
PR = 0.71
H_AIR_REYNOLDS = (CF / 2.0) * PR ** (-2.0 / 3.0) * RHO_AIR * CP_AIR * V0
# Cross-check: flat-plate turbulent average Nu = 0.037 Re^0.8 Pr^(1/3), L = 1.35 m
RE_BODY = RHO_AIR * V0 * 1.35 / 1.8e-5
NU_TURB = 0.037 * RE_BODY ** 0.8 * PR ** (1.0 / 3.0)
H_AIR_FLATPLATE = NU_TURB * 0.026 / 1.35

# ram-air / recovery temperature at 480 km/h (from the round-60 thermal model)
RAM_RISE = 8.849
T_SKIN_AIR = T_AMB + 0.85 * RAM_RISE     # 32.52 C

# cold plate / loop assumptions (design targets, not measured)
H_CHANNEL = 3000.0                         # W/m2K, water-glycol in a finned plate
DT_COOLANT = 10.0                          # K rise across the cold plate along the loop
PACK_TO_COOLANT = 10.0                     # K, pack limit 60 C -> coolant mean 50 C
COOLANT_MEAN_C = PACK_ALLOW_C - PACK_TO_COOLANT   # 50 C
RADIATOR_DT_BUDGET = COOLANT_MEAN_C - T_SKIN_AIR  # 17.48 K to the 32.52 C ram air
PUMP_EFF = 0.35
PUMP_DP_PA = 30000.0                       # ASSUMED loop pressure drop (plate + tubing + core)
PLATE_DELTA_T = 4.0                        # K, plate surface to coolant (the other 6 K is cell-to-plate/spreader)
MASS_COLD_PLATE_KG = 0.35                  # ASSUMED Al plate + channels for the pack
MASS_COOLANT_KG = 0.25                     # ASSUMED loop fill
MASS_RADIATOR_KG = 0.45                    # ASSUMED skin exchanger + tubes
MASS_PUMP_KG = 0.12                        # ASSUMED small brushless pump
FIN_AREA_DENSITY = 10.0                    # m2 heat-transfer area per m2 footprint (finned core)
FIN_AIR_FRAC = 0.5                         # fraction of air-side area that sees the ram stream


def pack_heat(ah, p_motor=P_DESIGN):
    pt = te.pack_point(ah, te.N_MOTORS * p_motor)
    return pt, pt["i_pack"] ** 2 * pt["r_pack"]


def cold_plate(q, h=H_CHANNEL):
    """Plate-to-coolant area from the dT budget, plus flow and pump power."""
    r_plate = PLATE_DELTA_T / q
    a_channel = 1.0 / (h * r_plate)
    m_dot = q / (CP_WATER * DT_COOLANT)
    flow_m3_s = m_dot / RHO_WATER
    pump_w = flow_m3_s * PUMP_DP_PA / PUMP_EFF
    return dict(
        q_W=round(q, 1), plate_delta_T_K=PLATE_DELTA_T,
        r_plate_K_W=round(r_plate, 5), h_channel_W_m2K=h,
        channel_area_m2=round(a_channel, 4),
        flow_L_min=round(flow_m3_s * 60000.0, 2),
        pump_W=round(pump_w, 2),
        pump_dp_Pa=PUMP_DP_PA, pump_eff=PUMP_EFF,
    )


def air_side(q, h_air, dt):
    """Heat-transfer area to reject q to air at dt, plus the footprint at a fin density."""
    ua = q / dt
    area = ua / h_air
    footprint = area / FIN_AREA_DENSITY
    return dict(q_W=round(q, 1), delta_T_K=round(dt, 2), UA_W_K=round(ua, 2),
                h_air_W_m2K=round(h_air, 1),
                area_m2=round(area, 3),
                footprint_m2=round(footprint, 4),
                area_frac_of_wetted=round(area / WETTED_M2, 3))


def drag_if_external(face_area, cd=1.0):
    """Drag of a separate finned block in the 480 km/h stream (worst case)."""
    return round(Q_DYN * cd * face_area, 1)


def capacity_sweep():
    rows = []
    for ah in (8.1, 9.16, 12.0, 16.2, 20.0, 24.0):
        pt, q = pack_heat(ah)
        plate = cold_plate(q)
        air = air_side(q + plate["pump_W"], H_AIR_REYNOLDS, RADIATOR_DT_BUDGET)
        rows.append(dict(
            ah=ah,
            mass_kg=round(ah * 12 * 3.7 / te.SPECIFIC_ENERGY_WH_KG, 3),
            c_rate=round(pt["c_rate"], 1),
            q_pack_W=round(q, 1),
            plate_channel_m2=plate["channel_area_m2"],
            flow_L_min=plate["flow_L_min"],
            pump_W=plate["pump_W"],
            air_area_m2=air["area_m2"],
            air_footprint_m2=air["footprint_m2"],
            air_area_frac_of_wetted=air["area_frac_of_wetted"],
        ))
    return rows


def h_sensitivity(q):
    """Air-side area at the h band and a hotter day (ram air +10 K)."""
    rows = []
    for label, h, t_air in (
        ("h 200 W/m2K (conservative)", 200.0, T_SKIN_AIR),
        ("h 281 W/m2K (Reynolds, design)", H_AIR_REYNOLDS, T_SKIN_AIR),
        ("h 400 W/m2K (optimistic)", 400.0, T_SKIN_AIR),
        ("h 281, 40 C day (ram air +10 K)", H_AIR_REYNOLDS, T_SKIN_AIR + 10.0),
    ):
        # coolant mean is capped at 50 C by the 60 C pack limit (10 K pack-to-coolant);
        # on a hotter day the air rises but the coolant cannot, so dT shrinks.
        dt = COOLANT_MEAN_C - t_air
        r = air_side(q, h, dt)
        rows.append(dict(case=label, h_air_W_m2K=h, t_air_C=round(t_air, 2),
                         delta_T_K=round(dt, 2), area_m2=r["area_m2"],
                         footprint_m2=r["footprint_m2"],
                         area_frac_of_wetted=r["area_frac_of_wetted"]))
    return rows


def main():
    print("=" * 88)
    print("ROUND 60c -- ACTIVE PACK COOLING HARDWARE (cold plate, loop, air side)")
    print("=" * 88)

    pt81, q81 = pack_heat(PACK_AH)
    plate = cold_plate(q81)
    q_total = q81 + plate["pump_W"]
    air_rey = air_side(q_total, H_AIR_REYNOLDS, RADIATOR_DT_BUDGET)
    air_fp = air_side(q_total, H_AIR_FLATPLATE, RADIATOR_DT_BUDGET)
    air_static = air_side(q_total, 25.0, COOLANT_MEAN_C - T_AMB)

    print("  pack heat at 2700 W/motor (8.1 Ah): %.0f W  (i_pack %.1f A, r_pack_elec %.5f ohm)"
          % (q81, pt81["i_pack"], pt81["r_pack"]))
    print("  cold plate: dT %.0f K -> R %.5f K/W; channel area %.3f m2 at h %.0f W/m2K"
          % (PLATE_DELTA_T, plate["r_plate_K_W"], plate["channel_area_m2"], H_CHANNEL))
    print("  loop: flow %.2f L/min for a %.0f K rise; pump %.1f W (flow %.1f L/min x dP %.0f kPa / %.0f %%)"
          % (plate["flow_L_min"], DT_COOLANT, plate["pump_W"],
             plate["flow_L_min"], PUMP_DP_PA / 1000.0, 100 * PUMP_EFF))
    print("  air-side h: Reynolds analogy %.0f W/m2K (from Cf %.4f); flat-plate %.0f W/m2K"
          % (H_AIR_REYNOLDS, CF, H_AIR_FLATPLATE))
    print("  ram air at 480 km/h: %.2f C -> dT budget %.1f K -> UA %.0f W/K"
          % (T_SKIN_AIR, RADIATOR_DT_BUDGET, air_rey["UA_W_K"]))
    print("  required heat-transfer area: %.2f m2 (Reynolds h) / %.2f m2 (flat-plate h)"
          % (air_rey["area_m2"], air_fp["area_m2"]))
    print("  at a fin density of %.0f m2/m2 that is a %.3f m2 core footprint"
          % (FIN_AREA_DENSITY, air_rey["footprint_m2"]))
    print("  as a fraction of the %.2f m2 wetted airframe: %.0f %% (Reynolds) / %.0f %% (flat-plate)"
          % (WETTED_M2, 100 * air_rey["area_frac_of_wetted"], 100 * air_fp["area_frac_of_wetted"]))
    print("  at rest (air 25 C): %.2f m2 area at h 25 W/m2K" % air_static["area_m2"])

    # separate external radiator drag (why it cannot be a bolt-on block)
    for face in (0.01, 0.02, 0.05):
        print("  external radiator %.2f m2 face in the 164 m/s stream: drag ~ %.0f N (Cd 1.0)"
              % (face, drag_if_external(face)))

    print("\n  air-side sensitivity:")
    for r in h_sensitivity(q_total):
        print("    %-34s dT %4.1f K  area %.2f m2  footprint %.3f m2  %.0f %% of wetted"
              % (r["case"], r["delta_T_K"], r["area_m2"], r["footprint_m2"],
                 100 * r["area_frac_of_wetted"]))

    sweep = capacity_sweep()
    print("\n  pack-capacity trade (bigger pack -> lower q_pack -> smaller rejection area):")
    for r in sweep:
        print("    %5.2f Ah  %5.2f kg  %.1f C  q_pack %6.0f W  plate %.3f m2  flow %5.2f L/min  "
              "air %.2f m2 (%.0f %% of wetted)"
              % (r["ah"], r["mass_kg"], r["c_rate"], r["q_pack_W"], r["plate_channel_m2"],
                 r["flow_L_min"], r["air_area_m2"], 100 * r["air_area_frac_of_wetted"]))

    # added mass and T/W
    added = MASS_COLD_PLATE_KG + MASS_COOLANT_KG + MASS_RADIATOR_KG + MASS_PUMP_KG
    auw = AUW_BASE_KG + added
    pc = te.load_json(os.path.join(HERE, "power_closure.json"), {}) or {}
    st = (pc.get("points") or {}).get("static") or {}
    thrust_pc = (st.get("thrust_total") or 199.72206) * (
        te.P_TOTAL_W / (st.get("p_elec") or 15983.99)) ** (2.0 / 3.0)
    area_duct = 2.0 * math.pi / 4.0 * (0.081 ** 2 - 0.026 ** 2)
    p_shaft = te.N_MOTORS * P_DESIGN * 0.88 * 0.97
    thrust_ad = (p_shaft * 0.90) ** (2.0 / 3.0) * (2.0 * 1.225 * area_duct) ** (1.0 / 3.0)
    tw_pc = thrust_pc / (auw * 9.81)
    tw_ad = thrust_ad / (auw * 9.81)
    print("\n  added hardware mass: %.2f kg (plate %.2f + coolant %.2f + skin exchanger %.2f + pump %.2f)"
          % (added, MASS_COLD_PLATE_KG, MASS_COOLANT_KG, MASS_RADIATOR_KG, MASS_PUMP_KG))
    print("  AUW %.2f -> %.2f kg; static T/W: power_closure %.2f, actuator-disk %.2f (R-04 needs >= 2.0)"
          % (AUW_BASE_KG, auw, tw_pc, tw_ad))

    # the cheaper lever: 16.2 Ah pack at 2700 W
    pt162, q162 = pack_heat(16.2)
    plate162 = cold_plate(q162)
    air162 = air_side(q162 + plate162["pump_W"], H_AIR_REYNOLDS, RADIATOR_DT_BUDGET)
    auw162 = AUW_BASE_KG + 16.2 * 12 * 3.7 / te.SPECIFIC_ENERGY_WH_KG - 2.4795 + added * 0.6
    print("  alternative: 16.2 Ah pack -> q_pack %.0f W, air area %.2f m2 (%.0f %% of wetted), "
          "pack +%.2f kg" % (q162, air162["area_m2"], 100 * air162["area_frac_of_wetted"],
                             16.2 * 12 * 3.7 / te.SPECIFIC_ENERGY_WH_KG - 9.16 * 12 * 3.7 / te.SPECIFIC_ENERGY_WH_KG))

    verdict = dict(
        closeable_2700_sustained=bool(air_rey["area_frac_of_wetted"] <= 0.5),
        air_area_m2_reynolds=air_rey["area_m2"],
        air_area_m2_flatplate=air_fp["area_m2"],
        air_area_frac_wetted=air_rey["area_frac_of_wetted"],
        air_footprint_m2=air_rey["footprint_m2"],
        external_radiator_drag_N=dict(face_0p01=drag_if_external(0.01),
                                      face_0p02=drag_if_external(0.02),
                                      face_0p05=drag_if_external(0.05)),
        added_mass_kg=round(added, 2),
        auw_with_loop_kg=round(auw, 2),
        tw_power_closure=round(tw_pc, 3),
        tw_actuator_disk=round(tw_ad, 3),
        statement=(
            "2.7 kW/motor continuous is a LIQUID-LOOP problem, not just a cold plate: "
            "the cold plate is small (%.3f m2 channel area, %.2f L/min, %.1f W pump), but "
            "the loop must reject %.0f W to air at %.1f C ram temperature. At the "
            "drag-basis air-side h (%.0f W/m2K) that needs ~%.2f m2 of heat-exchange "
            "surface = %.0f %% of the %.2f m2 wetted airframe (a ~%.2f m2 core footprint "
            "at a fin density of %.0f m2/m2), and a separate external radiator is "
            "impossible (a 0.02 m2 face at 164 m/s is ~%.0f N drag, more than the whole "
            "56.3 N drag budget). So the only viable route is a flush skin exchanger (or "
            "a bigger pack to cut q_pack), which turns a large part of the airframe skin "
            "into a heat exchanger and adds ~%.1f kg (T/W %.2f on the actuator-disk "
            "bound, below R-04's 2.0)."
            % (plate["channel_area_m2"], plate["flow_L_min"], plate["pump_W"], q_total,
               T_SKIN_AIR, H_AIR_REYNOLDS, air_rey["area_m2"],
               100 * air_rey["area_frac_of_wetted"], WETTED_M2, air_rey["footprint_m2"],
               FIN_AREA_DENSITY, drag_if_external(0.02), added, tw_ad)),
    )

    out = dict(
        round="60c",
        title="active pack-cooling hardware: cold plate, loop, air-side rejection",
        constants=dict(p_design_W=P_DESIGN, pack_ah=PACK_AH, pack_allow_C=PACK_ALLOW_C,
                       t_amb_C=T_AMB, t_skin_air_C=round(T_SKIN_AIR, 2),
                       q_dyn_Pa=round(Q_DYN, 1), cf=CF, wetted_m2=WETTED_M2,
                       h_air_reynolds_W_m2K=round(H_AIR_REYNOLDS, 1),
                       h_air_flatplate_W_m2K=round(H_AIR_FLATPLATE, 1),
                       h_channel_W_m2K=H_CHANNEL, dt_coolant_K=DT_COOLANT,
                       radiator_dt_budget_K=RADIATOR_DT_BUDGET,
                       fin_area_density_m2_per_m2=FIN_AREA_DENSITY),
        pack_heat_W=round(q81, 1),
        thermal_chain=dict(
            pack_limit_C=PACK_ALLOW_C,
            pack_to_coolant_K=PACK_TO_COOLANT,
            of_which_plate_K=PLATE_DELTA_T,
            of_which_cell_to_plate_K=round(PACK_TO_COOLANT - PLATE_DELTA_T, 2),
            coolant_mean_C=COOLANT_MEAN_C,
            air_temperature_C=round(T_SKIN_AIR, 2),
            coolant_to_air_K=round(RADIATOR_DT_BUDGET, 2),
        ),
        cold_plate=plate,
        air_side=dict(reynolds=air_rey, flatplate=air_fp, static=air_static),
        h_sensitivity=h_sensitivity(q_total),
        external_radiator_drag_N=dict(face_0p01=drag_if_external(0.01),
                                      face_0p02=drag_if_external(0.02),
                                      face_0p05=drag_if_external(0.05)),
        capacity_sweep=sweep,
        mass_and_tw=dict(added_mass_kg=round(added, 2),
                         auw_base_kg=AUW_BASE_KG, auw_with_loop_kg=round(auw, 2),
                         tw_power_closure=round(tw_pc, 3),
                         tw_actuator_disk=round(tw_ad, 3),
                         note="R-04 needs static T/W >= 2.0; the actuator-disk bound is the conservative one"),
        verdict=verdict,
        limits=[
            "air-side h is a Reynolds analogy on the drag basis Cf (0.002728) - order-of-magnitude",
            "radiator dT budget 17.5 K assumes coolant mean 50 C vs 32.52 C ram air at 480 km/h",
            "cold plate h 3000 W/m2K, plate dT 4 K, loop dP 30 kPa, pump efficiency 0.35 and the mass items are design targets, not measured",
            "fin area density 10 m2/m2 and the 0.5 ram-air fraction are assumptions for the finned core",
            "a flush skin exchanger's pressure drag and its interference with the 56.3 N drag budget are NOT modelled - they would make C1 worse",
            "pack footprint/geometry is not modelled; the channel area is derived from the dT budget",
            "R-04 T/W uses the round-60 static bases; the actuator-disk bound is the conservative one",
        ],
        provenance=dict(thermal_solver="thermal_solver.py",
                        round60_thermal="round60_thermal_electrical.json",
                        drag_basis="round59_drag_basis.json",
                        requirements="master_requirements.md (R-04, R-12, R-13)"),
    )
    with open(os.path.join(HERE, "round60_cold_plate.json"), "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1)
    print("\n  VERDICT:", verdict["statement"])
    print("\nwrote round60_cold_plate.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
