#!/usr/bin/env python
"""Self-check for round60_control.py / round60_control.json.

Each check is a property of the ARTIFACT, not a copy of the solver's own
arithmetic: margins are recomputed from the JSON's own fields, the SF rule is
re-applied, and the gate claim is compared with the case table. A green run
here means the JSON is internally consistent and meets the stated gate; it
does NOT re-derive the hinge moments (that is round60_control.py's job and
control_solver.py's tests).
"""
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
J = os.path.join(HERE, "round60_control.json")
SF = 1.5
SERVO_NM = 0.6864655
LEVER = 2.0
checks = []


def check(name, cond, detail=""):
    checks.append((name, bool(cond), detail))
    print(("PASS  " if cond else "FAIL  ") + name + ("  | " + detail if detail else ""))


def main():
    with open(J, encoding="utf-8") as f:
        d = json.load(f)

    # --- baseline reproduces the known failure -------------------------
    b = d["baseline"]
    check("baseline lever is as-built 8.0/7.5", abs(b["lever_as_built"] - 8.0 / 7.5) < 1e-9,
          "%.4f" % b["lever_as_built"])
    check("baseline surface torque = lever*servo",
          abs(b["surface_available_Nm"] - b["lever_as_built"] * b["servo_Nm"]) < 1e-9)
    check("baseline aileron 480/25 margin < 1.0 (fails)", b["failing"]["aileron_480_25_margin"] < 1.0,
          "%.2f" % b["failing"]["aileron_480_25_margin"])
    check("baseline flap 480/25 margin < 1.0 (fails)", b["failing"]["flap_480_25_margin"] < 1.0,
          "%.2f" % b["failing"]["flap_480_25_margin"])

    # --- fix A: every allowed case passes SF>=1.5 ----------------------
    a = d["fix_A_two_to_one"]
    check("fix A is the 2:1 lever", abs(a["lever"] - 2.0) < 1e-9, str(a["lever"]))
    check("fix A horn 12.0 / servo arm 6.0 (printed r6/r12 pair)",
          abs(a["horn_mm"] - 12.0) < 1e-9 and abs(a["servo_arm_mm"] - 6.0) < 1e-9)
    check("fix A 12/6 ratio == 2.0", abs(a["horn_mm"] / a["servo_arm_mm"] - 2.0) < 1e-9)
    check("fix A surface torque = 2*servo",
          abs(a["surface_torque_available_Nm"] - 2 * SERVO_NM) < 1e-9,
          "%.4f N.m" % a["surface_torque_available_Nm"])
    # recompute each margin from the row's own M and the available torque
    bad = []
    for r in a["cases"]:
        m = r["available_Nm"] / r["M_hinge_Nm"]
        if abs(m - r["margin"]) > 1e-6:
            bad.append((r["case"], m, r["margin"]))
    check("every row margin == available/M_hinge", not bad, str(bad[:3]))
    allowed = [r for r in a["cases"] if r["case"] not in a["excluded_above_limit"]]
    fails = [r["case"] for r in allowed if not r["passes_SF"] or r["margin"] < SF]
    check("every allowed case passes SF>=1.5", not fails, str(fails))
    # the three excluded cases must be the ones that actually fail
    excl = [r for r in a["cases"] if r["case"] in a["excluded_above_limit"]]
    check("every excluded case is genuinely below SF (not hidden passes)",
          all(r["margin"] < SF for r in excl), str([(r["case"], round(r["margin"], 2)) for r in excl]))
    check("no excluded case claims passes_SF=True",
          all(r["passes_SF"] is False for r in excl),
          str([(r["case"], r["passes_SF"]) for r in excl]))
    check("all_cases_pass_with_flap_limit is True", a["all_cases_pass_with_flap_limit"] is True)

    # --- flap limit ----------------------------------------------------
    fl = a["flap_limit_480"]
    check("flap 480 limit is 10 deg and passes SF",
          fl["delta_deg"] == 10 and fl["margin"] >= SF, "%.2f" % fl["margin"])
    # and 11 deg must fail (it is the largest passing integer strictly below)
    r11 = [r for r in a["cases"] if r["case"] == "flap 480/12"]
    check("flap 480/12 fails (limit cannot be raised to 12)", r11 and r11[0]["margin"] < SF)

    # --- roll unchanged -------------------------------------------------
    roll = a["roll_authority_15deg"]
    check("roll moment at 15 deg is positive", roll["roll_moment_Nm"] > 0,
          "%.2f Nm" % roll["roll_moment_Nm"])
    check("roll p_deg_s positive and finite", roll["p_deg_s"] > 0 and math.isfinite(roll["p_deg_s"]),
          "%.1f deg/s" % roll["p_deg_s"])

    # --- fix B ----------------------------------------------------------
    fb = d["fix_B_bigger_flap_servo"]
    need_surface = fb["flap_M_hinge_480_25_Nm"] * SF
    check("fix B required surface = M*SF",
          abs(fb["required_surface_torque_SF15_Nm"] - need_surface) < 1e-6)
    check("fix B required shaft = surface/2",
          abs(fb["required_shaft_torque_Nm"] - need_surface / 2.0) < 1e-6)
    check("fix B required kg.cm > as-built 7.0", fb["required_kgcm"] > 7.0,
          "%.1f kg.cm" % fb["required_kgcm"])
    check("fix B mass delta is small (<0.1 kg)", fb["mass_delta_total_kg"] < 0.1)

    # --- yaw ------------------------------------------------------------
    y = d["yaw"]
    for k, v in y["cases"].items():
        need = v["hinge_moment_Nm"] * SF / 2.0
        ok = abs(v["required_shaft_torque_Nm"] - need) < 1e-6
        check("yaw %s required shaft = M*SF/2" % k, ok)
        check("yaw %s passes_2to1 consistent with D145SW" % k,
              v["passes_2to1"] == (need <= SERVO_NM))
    check("yaw D145SW margin at 2:1 is genuinely below SF for every tested deflection",
          all(v["margin_2to1"] < SF for v in y["cases"].values()),
          str([(k, round(v["margin_2to1"], 2)) for k, v in y["cases"].items()]))
    check("yaw verdict states rudder is not built", "not built" in y["verdict"].lower())
    check("yaw case 25 needs a bigger servo than D145SW at 2:1",
          y["cases"]["25"]["passes_2to1"] is False)
    check("yaw hat 20 deg needs ~11 kg.cm",
          10.0 < y["cases"]["20"]["required_kgcm_at_2to1"] < 12.5,
          "%.1f" % y["cases"]["20"]["required_kgcm_at_2to1"])

    # --- mass/cg and power ----------------------------------------------
    m = d["mass_cg"]
    check("2:1 lever has zero servo mass delta", m["lever_option"]["servo_mass_delta_kg"] == 0.0)
    check("bigger servo option total delta = 0.060 kg", abs(m["bigger_servo_option"]["total_delta_kg"] - 0.060) < 1e-9)
    check("power notes BEC failure is unchanged", "FAIL" in d["power"]["baseline_bec_status"])

    # --- gate wording agrees with the table -----------------------------
    g = d["gate"]
    check("gate control_state says aileron PASS", "aileron PASS" in g["control_state"])
    check("gate control_state says flap PASS at 10", "10 deg" in g["control_state"])
    check("gate yaw_state is UNVERIFIED", "UNVERIFIED" in g["yaw_state"])

    # --- provenance ------------------------------------------------------
    s = d["sources"]
    for k in ("control_solver", "surfaces", "linkage", "stl"):
        check("provenance key %s present" % k, k in s and bool(s[k]))

    npass = sum(1 for _, c, _ in checks if c)
    print("\n%d/%d checks passed" % (npass, len(checks)))
    return 0 if npass == len(checks) else 1


if __name__ == "__main__":
    sys.exit(main())
