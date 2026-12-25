"""Round 60b - the SUSTAINED point and active pack cooling.

WHAT "SIZE THE SUSTAINED POINT" MEANS
-------------------------------------
Round 60 showed the 2.7 kW/motor closure package passes every *steady-state*
motor/ESC limit (winding 141.6 C, stator 96.8 C, ESC 91.6 C) but the PACK is
transient-limited: 60 C at 35.4 s on 8.1 Ah / 45.3 s on 9.16 Ah.  So 2.7 kW is a
BURST, not a cruise rating.

The SUSTAINED point is the highest per-motor electrical power at which EVERY
node - including the pack - reaches a steady state below its allowable, so the
aircraft can hold that power indefinitely.  It is sized by two things:

  1. PACK HEAT REJECTION.  The pack's own I^2 R heat is q_pack = i_pack^2 *
     r_pack_elec, and its steady temperature is T_pack = T_amb + q_pack *
     r_pack_thermal.  With the solver's passive r_pack = 4.20 K/W the pack
     cannot shed even ~10 W, so the passive sustained point is tiny.  Active
     cooling lowers r_pack_thermal; the required value for 2.7 kW sustained is
     r_pack = (60 - 25) / q_pack(2700 W) ~ 0.014 K/W - a liquid cold plate, not
     a fan.  This script quantifies the whole ladder (passive -> forced air ->
     liquid) and the implied heat-transfer coefficient.
  2. THE LOCKED CURRENT CAPS.  R-12 (50 A nominal/stage) and R-13 (60 A
     burst/stage) cap the stage current independently of temperature.  At 12S
     they put the requirement-limited sustained point at ~2251 W/motor (R-12)
     and the burst point at ~2637 W/motor (R-13).

It reuses the round-60 thermal model unchanged (thermal_solver.run_full with
the round-60 closure resistances r_sa = 0.1889, r_esc = 0.7805) and only varies
the pack thermal resistance and the power.  Read-only on every input; writes
only round60_sustained_point.json.

Run:  python round60_sustained_point.py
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
PACK_AH = 8.1
PACK_AH_FIX = 9.16
PACK_ALLOW_C = ts.ALLOW["pack"]          # 60 C, LiPo datasheet-protected
T_AMB = 25.0
R_PACK_PASSIVE = 4.20                    # thermal_solver default (no pack cooling)
R_SA_DESIGN = 0.1889                     # round-60 finned motor collar
R_ESC_DESIGN = 0.7805                    # round-60 ESC sink
ETA_MOTOR = 0.88
ETA_ESC = 0.97
P_DESIGN = 2700.0                        # owner's design point, W/motor
P_R13 = 2636.7                           # R-13-compliant point, W/motor
PACK_SURFACE_M2 = 0.10                   # ASSUMED finned pack surface, m^2

# Cooling ladder: passive -> forced air -> liquid cold plate.  r_pack is the
# pack-to-ambient thermal resistance the solver sees.
COOLING_LADDER = [
    ("passive (no pack cooling)", R_PACK_PASSIVE),
    ("strong forced air", 0.50),
    ("forced air + fins", 0.20),
    ("high-flow forced air", 0.10),
    ("liquid cold plate (marginal)", 0.05),
    ("liquid cold plate", 0.02),
    ("liquid cold plate (design)", 0.0140),
]

NODES = ("winding", "stator", "esc", "pack", "hub", "blade", "airframe")


def _ref_inputs(ah, p_motor):
    """Build the round-60 solver inputs at p_motor for a pack of `ah`."""
    base = ts.load_inputs()
    pt = te.pack_point(ah, te.N_MOTORS * p_motor)
    ref = dict(base)
    ref["p_elec_total"] = te.N_MOTORS * p_motor
    ref["p_shaft_total"] = ref["p_elec_total"] * ETA_MOTOR * ETA_ESC
    ref["fan_shaft_W_per_duct"] = ref["p_shaft_total"] / 2.0
    ref["v_term"] = pt["v_term"]
    ref["i_pack"] = pt["i_pack"]
    ref["r_pack"] = pt["r_pack"]
    ref["pack_kg"] = ah * 12 * 3.7 / te.SPECIFIC_ENERGY_WH_KG
    return ref, pt


def solve_point(p_motor, r_pack, ah=PACK_AH, t_end=2.0):
    """Steady-state node temperatures at p_motor with pack resistance r_pack.

    t_end is short on purpose: the steady state is an analytic 7x7 solve, and
    the sustained point is a steady-state question.  (The pack transient is
    reported separately by round60_thermal_electrical.json.)
    """
    ref, pt = _ref_inputs(ah, p_motor)
    s = ts.run_full("sustained", inputs=ref, r_sa_override=R_SA_DESIGN,
                    r_esc=R_ESC_DESIGN, eta_motor=ETA_MOTOR, eta_esc=ETA_ESC,
                    r_pack=r_pack, t_end=t_end)
    ss = s["steady_C"]
    allow = dict(ts.ALLOW)
    ok = all(ss[n] <= allow[n] for n in NODES)
    return dict(
        p_motor_W=round(p_motor, 2), r_pack_K_W=r_pack, ah=ah,
        i_pack_A=round(pt["i_pack"], 2), c_rate=round(pt["c_rate"], 2),
        q_pack_W=round(s["sources_W"]["q_pack"], 2),
        steady_C={k: round(v, 2) for k, v in ss.items()},
        all_nodes_pass=bool(ok),
    )


def sustained_power(r_pack, ah=PACK_AH, lo=50.0, hi=P_DESIGN):
    """Highest p_motor at which every node (incl. pack) is steady below limit."""
    if solve_point(hi, r_pack, ah)["all_nodes_pass"]:
        return hi
    if not solve_point(lo, r_pack, ah)["all_nodes_pass"]:
        return 0.0
    for _ in range(40):
        mid = 0.5 * (lo + hi)
        if solve_point(mid, r_pack, ah)["all_nodes_pass"]:
            lo = mid
        else:
            hi = mid
    return round(lo, 1)


def current_limited_power(i_stage_A, ah=PACK_AH):
    """Per-motor power at which the per-stage bus current equals i_stage_A."""
    lo, hi = 50.0, P_DESIGN
    for _ in range(40):
        mid = 0.5 * (lo + hi)
        _, pt = _ref_inputs(ah, mid)
        if pt["i_bus_per_motor"] < i_stage_A:
            lo = mid
        else:
            hi = mid
    return round(lo, 1)


def required_r_pack(p_motor, ah=PACK_AH):
    """r_pack that puts the pack at its 60 C limit at p_motor (steady)."""
    _, pt = _ref_inputs(ah, p_motor)
    q = pt["i_pack"] ** 2 * pt["r_pack"]
    return dict(p_motor_W=p_motor, ah=ah, q_pack_W=round(q, 2),
                r_pack_K_W=round((PACK_ALLOW_C - T_AMB) / q, 5),
                implied_h_W_m2K=round(1.0 / (((PACK_ALLOW_C - T_AMB) / q)
                                             * PACK_SURFACE_M2), 1))


def main():
    print("=" * 88)
    print("ROUND 60b -- SUSTAINED POINT AND ACTIVE PACK COOLING")
    print("=" * 88)

    # 1. cooling ladder: sustained power vs pack thermal resistance
    ladder = []
    for label, r in COOLING_LADDER:
        sp = sustained_power(r)
        at_design = solve_point(P_DESIGN, r)
        ladder.append(dict(
            cooling=label, r_pack_K_W=r,
            implied_h_W_m2K=round(1.0 / (r * PACK_SURFACE_M2), 1),
            sustained_power_W_per_motor=sp,
            pack_steady_at_2700_C=at_design["steady_C"]["pack"],
            passes_2700_sustained=bool(sp >= P_DESIGN - 1e-6),
        ))
        print("  %-30s r_pack %.4f K/W  h~%6.1f W/m2K  sustained %6.0f W/motor  "
              "pack@2700 %8.1f C  %s"
              % (label, r, 1.0 / (r * PACK_SURFACE_M2), sp,
                 at_design["steady_C"]["pack"],
                 "PASS" if sp >= P_DESIGN - 1e-6 else "fail"))

    # 2. what r_pack is needed to hold 2.7 kW and the R-13 point
    req_design = required_r_pack(P_DESIGN)
    req_r13 = required_r_pack(P_R13)
    req_design_916 = required_r_pack(P_DESIGN, ah=PACK_AH_FIX)
    print("\n  to hold 2700 W/motor sustained: r_pack <= %.5f K/W (h ~ %.0f W/m2K on %.2f m2)"
          % (req_design["r_pack_K_W"], req_design["implied_h_W_m2K"], PACK_SURFACE_M2))
    print("  to hold 2637 W/motor sustained: r_pack <= %.5f K/W (h ~ %.0f W/m2K)"
          % (req_r13["r_pack_K_W"], req_r13["implied_h_W_m2K"]))
    print("  with 9.16 Ah at 2700 W:        r_pack <= %.5f K/W (h ~ %.0f W/m2K)"
          % (req_design_916["r_pack_K_W"], req_design_916["implied_h_W_m2K"]))

    # 3. requirement-limited points (locked current caps, independent of cooling)
    p_r12 = current_limited_power(50.0)
    p_r13 = current_limited_power(60.0)
    print("\n  locked current caps: R-12 50 A/stage -> %.0f W/motor; "
          "R-13 60 A/stage -> %.0f W/motor" % (p_r12, p_r13))

    # 4. what actually binds the sustained point at 2.7 kW
    at_design = solve_point(P_DESIGN, R_PACK_PASSIVE)
    node_ratio = {n: round(at_design["steady_C"][n] / ts.ALLOW[n], 3) for n in NODES}
    binding = max(node_ratio, key=node_ratio.get)
    print("  at 2700 W with PASSIVE pack: binding node = %s (ratio %.2f); "
          "motor/ESC nodes all pass steady" % (binding, node_ratio[binding]))

    # 5. pack energy at 2.7 kW: the burst is also energy-limited, not just thermal
    pack_wh_81 = PACK_AH * 12 * 3.7
    pack_wh_916 = PACK_AH_FIX * 12 * 3.7
    energy_s_81 = round(pack_wh_81 * 3600.0 / (te.N_MOTORS * P_DESIGN), 1)
    energy_s_916 = round(pack_wh_916 * 3600.0 / (te.N_MOTORS * P_DESIGN), 1)
    print("  pack energy limit at 2700 W/motor: %.0f s (8.1 Ah) / %.0f s (9.16 Ah)"
          % (energy_s_81, energy_s_916))

    out = dict(
        round="60b",
        pack_energy=dict(
            wh_8p1Ah=round(pack_wh_81, 1), wh_9p16Ah=round(pack_wh_916, 1),
            run_time_s_8p1Ah=energy_s_81, run_time_s_9p16Ah=energy_s_916,
            note="at 2700 W/motor (16.2 kW total) the pack energy lasts ~%.0f s on "
                 "8.1 Ah / ~%.0f s on 9.16 Ah; the thermal transient (60 C at "
                 "35.4 s / 45.3 s) is the shorter limit, so thermal binds first"
                 % (energy_s_81, energy_s_916)),
        title="sustained point and active pack cooling",
        definition=("highest per-motor electrical power at which every node "
                    "(incl. pack) reaches a steady state below its allowable"),
        constants=dict(pack_allow_C=PACK_ALLOW_C, t_amb_C=T_AMB,
                       r_pack_passive_K_W=R_PACK_PASSIVE,
                       r_sa_design_K_W=R_SA_DESIGN, r_esc_design_K_W=R_ESC_DESIGN,
                       pack_surface_m2=PACK_SURFACE_M2,
                       p_design_W=P_DESIGN, p_r13_W=P_R13),
        cooling_ladder=ladder,
        required_r_pack=dict(design_2700W=req_design, r13_2637W=req_r13,
                             design_2700W_9p16Ah=req_design_916),
        current_limited=dict(r12_50A_W_per_motor=p_r12, r13_60A_W_per_motor=p_r13,
                             note="R-12/R-13 are locked requirement caps; they bind "
                                  "the sustained/burst rating independently of cooling"),
        binding_at_2700=dict(node=binding, ratio=node_ratio[binding],
                             node_ratios=node_ratio,
                             note="with passive pack the pack is the binding node; "
                                  "winding/stator/ESC pass steady at 2700 W"),
        verdict=dict(
            sustained_2700_with_passive_pack=bool(sustained_power(R_PACK_PASSIVE) >= P_DESIGN),
            sustained_2700_with_liquid_0p0140=bool(sustained_power(0.0140) >= P_DESIGN),
            sustained_2700_with_forced_air_0p10=bool(sustained_power(0.10) >= P_DESIGN),
            statement=("2.7 kW/motor is a BURST on the passive pack (35.4 s on 8.1 Ah). "
                       "Holding it continuously needs r_pack <= %.4f K/W (~%.0f W/m2K on "
                       "%.2f m2) - a liquid cold plate - or a much larger pack. Forced air "
                       "alone (r_pack ~0.10 K/W) sustains only ~%.0f W/motor. The locked "
                       "R-12/R-13 caps independently limit the sustained/burst point to "
                       "%.0f / %.0f W/motor."
                       % (req_design["r_pack_K_W"], req_design["implied_h_W_m2K"],
                          PACK_SURFACE_M2, sustained_power(0.10), p_r12, p_r13)),
        ),
        limits=[
            "r_pack is a lumped pack-to-ambient resistance; the pack is one node, not a cell array",
            "pack surface area 0.10 m2 is an ASSUMPTION; h scales inversely with it",
            "cooling-ladder r_pack values are design targets, not measured hardware",
            "motor/ESC resistances are the round-60 closure design values (r_sa 0.1889, r_esc 0.7805)",
            "R-12/R-13 are the locked requirement caps; changing them is an owner decision",
            "steady-state only; the burst transient is in round60_thermal_electrical.json",
        ],
        provenance=dict(
            thermal_solver="thermal_solver.py",
            round60_thermal="round60_thermal_electrical.json",
            requirements="master_requirements.md (R-12, R-13)",
        ),
    )
    with open(os.path.join(HERE, "round60_sustained_point.json"), "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1)
    print("\nwrote round60_sustained_point.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
