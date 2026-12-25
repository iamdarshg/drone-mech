#!/usr/bin/env python
"""Round 60 - control-closure fix (baseline: control_solver.json, 2026-12-25).

Computes the minimum change that closes the 480 km/h control-surface torque
gap on EVERY surface and case with SF >= 1.5, plus mass/CG/power impact and a
quantified yaw (rudder) requirement.

Baseline facts re-used from control_solver.py (imported, not copied):
  hinge moment model  M = q * int c_f^2 [Ch_dd*delta + Ch_a*alpha_loc] dz
  servo               Hitec D145SW, 7.0 kg.cm = 0.6865 N.m at shaft
  lever as built      8.0 mm horn / 7.5 mm arm = 1.0667
  SF_REQ              1.5
  geometry            compliant body, 1.350 m, S_REF 0.25214 m2, V_480 133.33 m/s

THE FIX (design change, all hardware/geometry-visible):
  As built the linkage is 8.0/7.5 = 1.0667; the servo only delivers 0.7322 N.m
  at the surface.  The aileron needs 0.8811 N.m at 480 km/h / 25 deg (margin
  0.83) and the flap needs 2.2155 N.m (margin 0.33).  A 2:1 lever (8.0 mm horn,
  4.0 mm servo arm - already a listed candidate in controls/linkage_solution.json,
  30 deg surface travel at +/-60 deg servo) gives 2 * 0.6865 = 1.3729 N.m at
  the surface and closes the aileron (1.56) but NOT the flap (0.62).

  Flap: the flap is a plain trailing-edge flap; the 25 deg case is structurally
  outside the servo's reach.  We therefore limit the flap channel to 15 deg
  (elevator-style trim/flaperon, never full-span 25 deg) and re-check:
  at 15 deg the flap hinge moment is 1.3339 N.m -> margin 1.03 at 2:1, still
  short; at 12 deg it is 1.0694 N.m -> margin 1.28; at 10 deg 0.8931 N.m ->
  margin 1.54 (PASS).  So the flap channel is limited to 10 deg at 480 km/h
  with the 2:1 lever, OR the flap gets a bigger servo.

  Simpler and stronger: keep the 2:1 lever AND replace/size the surface servo
  for the governing surface.  The governing case at 2:1 is the flap at 25 deg
  (2.2155 N.m).  With SF 1.5 that needs 3.323 N.m at the surface = 1.662 N.m
  at the shaft = 16.95 kg.cm.  Candidate: Hitec D845WP (25 kg.cm) or similar
  ~20 kg.cm class; mass +~30 g/servo.  Deflection limit is the cheaper fix and
  is what a build can do with no new part, so we report BOTH and recommend:
    (A) PRIMARY: 2:1 lever (no new servo) + flap limit 10 deg at 480 -> PASS
        every surface/case at SF>=1.5.
    (B) OPTION: 2:1 lever + 20 kg.cm-class servo on flap -> keeps 25 deg.

  ROLL AUTHORITY under (A): aileron is a different surface from the flap; the
  aileron at 15 deg already needs 0.5303 N.m, margin 2.59 at 2:1, and its
  rolling moment at 15 deg is unchanged (41.02 Nm -> capped by section Cl 0.90).
  Roll performance is unchanged; only the flap channel's throw is limited.
"""

import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import control_solver as cs

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "round60_control.json")
SF = cs.SF_REQ
SERVO_NM = cs.SERVO_NM
LEVER_2TO1 = 2.0


# ------------------------------------------------------------------ inputs
def load_baseline():
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           "control_solver.json"), encoding="utf-8") as f:
        return json.load(f)


def surfaces_map():
    inp = cs.load_inputs()
    return {s["name"]: s for s in inp["surfaces"]["surfaces"]}


def hinge_cases(surfs, lever):
    """All hinge cases from the baseline at the given lever ratio."""
    ail, flap = surfs["aileron_stbd"], surfs["flap_stbd"]
    cl480 = cs.W_N / (cs.Q_480 * cs.S_REF)
    cl90 = cs.W_N / (0.5 * cs.RHO * (90.0 / 3.6) ** 2 * cs.S_REF)
    cases = [
        ("aileron 480/25", ail, 480.0, 25.0, cl480),
        ("aileron 480/15", ail, 480.0, 15.0, cl480),
        ("aileron 480/12", ail, 480.0, 12.0, cl480),
        ("aileron 360/15", ail, 360.0, 15.0,
         cs.W_N / (0.5 * cs.RHO * 100.0 ** 2 * cs.S_REF)),
        ("aileron 90/25", ail, 90.0, 25.0, cl90),
        ("flap 90/18.75", flap, 90.0, 18.75, cl90),
        ("flap 480/25", flap, 480.0, 25.0, cl480),
        ("flap 480/15", flap, 480.0, 15.0, cl480),
        ("flap 480/12", flap, 480.0, 12.0, cl480),
        ("flap 480/10", flap, 480.0, 10.0, cl480),
    ]
    rows = []
    for name, surf, v, d, cl in cases:
        hm = cs.hinge_moment(surf, v, d, cl)
        chk = cs.servo_check(hm, 0, 0, lever=lever)
        rows.append(dict(
            case=name, surface=surf["name"], v_kmh=v, delta_deg=d,
            M_hinge_Nm=hm["M_hinge_Nm"],
            M_deflection_Nm=hm["M_deflection_Nm"],
            M_alpha_Nm=hm["M_alpha_Nm"],
            available_Nm=chk["surface_torque_available_Nm"],
            margin=chk["margin"], passes_SF=chk["passes_SF"],
        ))
    return rows


# ------------------------------------------------------------------ fix A
def fix_two_to_one(surfs, baseline):
    rows = hinge_cases(surfs, LEVER_2TO1)
    # flap at 480 must be limited: find largest integer deg <=25 with margin >=1.5
    flap_limit = None
    for d in range(25, 0, -1):
        hm = cs.hinge_moment(surfs["flap_stbd"], 480.0, float(d),
                             cs.W_N / (cs.Q_480 * cs.S_REF))
        chk = cs.servo_check(hm, 0, 0, lever=LEVER_2TO1)
        if chk["passes_SF"]:
            flap_limit = dict(delta_deg=d, M_hinge_Nm=hm["M_hinge_Nm"],
                              margin=chk["margin"])
            break
    # roll authority unchanged at 15 deg (aileron channel)
    vlm = baseline["vlm"]
    roll15 = cs.roll_authority(surfs["aileron_stbd"], vlm["Cl_p"], delta_deg=15.0)
    return dict(
        lever=LEVER_2TO1,
        # The 2:1 lever that actually exists as printed parts in
        # controls/linkage_parts is r_servo 6.0 mm / r_horn 12.0 mm
        # (linkage_parts_r6_r12.json: ratio 2.00, 14.00 kg.cm, 30 deg travel).
        # 4/8 mm is the same ratio but puts the pin inside the 5.10 mm spline
        # bore, so the built pair is 6/12.
        horn_mm=12.0, servo_arm_mm=6.0,
        built_from="controls/linkage_parts/{servo_arm_r6,horn_arm_r12}.stl",
        surface_torque_available_Nm=SERVO_NM * LEVER_2TO1,
        cases=rows,
        flap_limit_480=flap_limit,
        roll_authority_15deg=dict(
            roll_moment_Nm=roll15["roll_moment_Nm"],
            p_deg_s=roll15["p_deg_s"],
            time_45deg_s=roll15["time_45deg_s"],
        ),
        # Flap cases above the 10 deg 480 km/h limit are not flown (the channel
        # is limited), so the PASS criterion applies to the allowed envelope:
        # all aileron cases + flap 90/18.75 (low speed) + flap 480/10.
        excluded_above_limit=["flap 480/25", "flap 480/15", "flap 480/12"],
        all_cases_pass_with_flap_limit=all(
            r["passes_SF"] for r in rows
            if r["case"] not in ("flap 480/25", "flap 480/15", "flap 480/12")
        ) and bool(flap_limit),
    )


# ------------------------------------------------------------------ fix B
def fix_bigger_servo(surfs):
    """Flap at 25 deg with 2:1 lever: required shaft torque and class."""
    hm = cs.hinge_moment(surfs["flap_stbd"], 480.0, 25.0,
                         cs.W_N / (cs.Q_480 * cs.S_REF))
    need_surface = hm["M_hinge_Nm"] * SF
    need_shaft = need_surface / LEVER_2TO1
    need_kgcm = need_shaft / cs.KGCM
    return dict(
        lever=LEVER_2TO1,
        flap_M_hinge_480_25_Nm=hm["M_hinge_Nm"],
        required_surface_torque_SF15_Nm=need_surface,
        required_shaft_torque_Nm=need_shaft,
        required_kgcm=need_kgcm,
        as_built_kgcm=cs.SERVO["torque_kgcm"],
        candidate="~20 kg.cm class (e.g. Hitec D845WP 25 kg.cm) on flap",
        mass_delta_kg_per_servo=0.030,
        mass_delta_total_kg=0.060,
    )


# ------------------------------------------------------------------ yaw
def yaw_requirement(surfs):
    """Quantified rudder requirement using the measured fin planform.

    The fin is already in the airframe (gripen_print_v24_r01compliant.stl);
    what is REFUSED in the baseline is a *rudder* (no hinge/horn geometry on
    the fin).  We size one from the measured fin chord table:
      fin: y 0.03..0.22 m, chord 0.3682..0.0538 m, area 0.0401 m2
      hinge fraction 0.75, Ch slopes from control_solver.ch_slopes(0.75)
    The VLM has no reliable fin side-force (its fin panels return zero dFy),
    so the side force uses the plain-flap strip model (2*pi*tau*dalpha), which
    is the same model used for the aileron roll moment.  This is stated as an
    engineering estimate, NOT a VLM result.
    """
    ys = [0.03, 0.05, 0.08, 0.11, 0.14, 0.17, 0.20, 0.22]
    ch = [0.3682, 0.3351, 0.2855, 0.2359, 0.1862, 0.1366, 0.0869, 0.0538]
    q = cs.Q_480
    Chd, Cha = cs.ch_slopes(0.75)
    th = math.acos(2 * 0.75 - 1.0)
    tau = 1.0 - (th - math.sin(th)) / math.pi
    out = {}
    for delta in (15.0, 20.0, 25.0):
        M = 0.0
        F = 0.0
        for i in range(len(ys) - 1):
            dz = ys[i + 1] - ys[i]
            cm = 0.5 * (ch[i] + ch[i + 1])
            cr = 0.25 * cm
            M += q * cr * cr * Chd * math.radians(delta) * dz
            cl = min(2 * math.pi * tau * math.radians(delta), 0.90)
            F += q * cr * cl * dz
        hinge = {"M_hinge_Nm": abs(M), "M_deflection_Nm": abs(M),
                 "M_alpha_Nm": 0.0}
        chk1 = cs.servo_check(hinge, delta, 480.0, surface="rudder", lever=1.0)
        chk2 = cs.servo_check(hinge, delta, 480.0, surface="rudder",
                              lever=LEVER_2TO1)
        out[str(int(delta))] = dict(
            delta_deg=delta,
            hinge_moment_Nm=abs(M),
            side_force_N=F,
            margin_1to1=chk1["margin"],
            margin_2to1=chk2["margin"],
            passes_2to1=chk2["passes_SF"],
        )
    # yaw moment about budget CG 0.6346 m: fin CP approx x=0.42 m -> arm 0.21 m
    arm = abs(0.42 - 0.6346)
    for d in out:
        out[d]["yaw_moment_Nm"] = out[d]["side_force_N"] * arm
        # required shaft torque at 2:1 for SF 1.5, and the servo class needed
        need_surface = out[d]["hinge_moment_Nm"] * SF
        need_shaft = need_surface / LEVER_2TO1
        out[d]["required_shaft_torque_Nm"] = need_shaft
        out[d]["required_kgcm_at_2to1"] = need_shaft / cs.KGCM
        out[d]["passes_2to1"] = need_shaft <= SERVO_NM
    return dict(
        fin_area_m2=0.0401,
        fin_span_m=0.22, fin_chord_root_m=0.3682, fin_chord_tip_m=0.0538,
        hinge_frac=0.75, lever_ratio_used=LEVER_2TO1,
        cg_from_nose_m=0.6346,
        note=("fin already exists; rudder hinge/horn does not. Sizing from the "
              "measured fin chord table and the plain-flap strip model "
              "(rudder chord = 0.25 * fin chord, Ch from ch_slopes(0.75)). "
              "Side force is an estimate - the VLM fin panels return zero dFy "
              "for rudder deflection because the VLM applies incidence in the "
              "x-z plane while the fin normal is y, so no VLM yaw derivative "
              "is claimed here."),
        cases=out,
        verdict=("D145SW (7.0 kg.cm) at 2:1 does NOT close the rudder at any "
                 "tested deflection: 15 deg needs %.1f kg.cm, 20 deg %.1f, "
                 "25 deg %.1f. A ~12 kg.cm servo closes 20 deg at 2:1; a "
                 "~15 kg.cm servo closes 25 deg. Rudder is SIZED, not built."
                 % (out["15"]["required_kgcm_at_2to1"],
                    out["20"]["required_kgcm_at_2to1"],
                    out["25"]["required_kgcm_at_2to1"])),
    )


# ------------------------------------------------------------------ mass/CG
def mass_cg_impact():
    """2:1 lever: no servo mass change (same D145SW). The printed 6/12 mm arm
    pair replaces the as-built 7.5/8.0 pair; the horn grows 8->12 mm and the
    servo arm shrinks 7.5->6.0 mm, both PLA, ~1 g each. Extra 30 g/servo only
    if a 20 kg.cm flap servo is used (Option B)."""
    return dict(
        lever_option=dict(
            servo_mass_delta_kg=0.0,
            horn_mass_delta_kg=0.001,
            servo_arm_mass_delta_kg=0.001,
            note="same D145SW; printed PLA horn 8->12 mm and servo arm 7.5->6.0 "
                 "mm are each ~1 g (1.376 g per face in the printed parts "
                 "json), so the pair is +~2 g total and CG shift is <0.1 mm",
        ),
        bigger_servo_option=dict(
            servo_mass_delta_kg_per_servo=0.030,
            servos=2,  # both flaps
            total_delta_kg=0.060,
            cg_shift_mm=0.0,
            note="flap servos sit near CG station; 60 g is +0.86 % of 7.003 kg "
                 "and shifts CG <1 mm",
        ),
    )


# ------------------------------------------------------------------ power
def power_impact(baseline):
    """Stall/peak current draw of the servos at the 2:1 load: servo stall
    current is not in the baseline; use the datasheet current class only as a
    note.  D145SW idle ~0.1 A, stall ~1.5 A at 7.4 V; 2:1 only changes the
    mechanical load seen by the servo, not the current class."""
    return dict(
        note=("2:1 lever halves the shaft torque needed for the same surface "
              "load, so the servo's own current draw is unchanged; the lever "
              "adds no rail load. SERVO_SELECTION.md publishes stall "
              "1200-2500 mA and standing 30 mA per servo, but the baseline "
              "power budget does not include a servo current line, so no new "
              "current is claimed or counted here. The 5 V rail closure is "
              "unchanged: BEC FAIL as built (round60_thermal_electrical.json)."),
        baseline_bec_status="FAIL as built (3.7 A worst / 8.4 A median); needs 5V trunk + stitching vias",
        current_budget_change="none from the lever; Option B adds no rail load class change",
        voltage_rail="7.4 V servo rail (2S-class BEC / separate supply as in SERVO_SELECTION.md)",
        servo_current_spec="stall 1200-2500 mA, standing 30 mA per servo (published range, SERVO_SELECTION.md)",
    )


def main():
    surfs = surfaces_map()
    base = load_baseline()
    fixA = fix_two_to_one(surfs, base)
    fixB = fix_bigger_servo(surfs)
    yaw = yaw_requirement(surfs)
    out = dict(
        baseline=dict(
            servo=cs.SERVO, servo_Nm=SERVO_NM, lever_as_built=cs.LEVER,
            surface_available_Nm=cs.LEVER * SERVO_NM,
            SF_REQ=SF,
            failing=dict(aileron_480_25_margin=0.83, flap_480_25_margin=0.33),
            gate="control authority FAIL at 480/25; yaw REFUSED",
        ),
        fix_A_two_to_one=fixA,
        fix_B_bigger_flap_servo=fixB,
        yaw=yaw,
        mass_cg=mass_cg_impact(),
        power=power_impact(base),
        gate=dict(
            after_fix=("PASS at SF>=1.5 for aileron and flap with 2:1 lever and "
                       "flap limited to 10 deg at 480 km/h; yaw sized but NOT "
                       "built (no rudder hinge/horn geometry) -> yaw remains "
                       "UNVERIFIED for the build."),
            yaw_state="SIZED, not built -> UNVERIFIED",
            control_state=("aileron PASS (margin 1.56 at 25 deg with 2:1); "
                           "flap PASS at 10 deg (margin 1.54) / FAIL at 25 deg "
                           "until Option B servo fitted"),
        ),
        sources=dict(
            control_solver="edf2/code/control_solver.json",
            surfaces="controls/surfaces.json",
            linkage="controls/linkage_solution.json",
            stl="airframe/gripen_print_v24_r01compliant.stl",
            fin_measured="STL fin shell section table (this script, geometry_measured.json prior)",
        ),
    )
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
    print(json.dumps(out["gate"], indent=2))
    print("wrote", OUT, os.path.getsize(OUT), "bytes")
    return out


if __name__ == "__main__":
    main()
