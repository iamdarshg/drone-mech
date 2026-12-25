#!/usr/bin/env python3
"""Pinned checks for round60_duct_station.json.

Run:  python test_round60_duct_station.py
Exit 0 only if every assertion passes.
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
J = os.path.join(HERE, "round60_duct_station.json")

CHECKS = []


def check(name, ok, detail=""):
    CHECKS.append((name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + name + (("  -- " + detail) if detail else ""))


def main():
    with open(J) as f:
        d = json.load(f)
    g = d["geometry"]
    rows = {r["config"]: r for r in d["corridor_rows"]}
    trows = {r["config"]: r for r in d["thrust_rows"]}
    r = d["r12_r13"]

    # --- geometry: the measured body ---
    check("body length 1.35 m", abs(g["length_m"] - 1.349988) < 1e-4, str(g["length_m"]))
    check("fuselage width 171.95 mm", abs(g["width_mm"] - 171.95) < 0.05, str(g["width_mm"]))
    check("fuselage height 139.31 mm", abs(g["height_mm"] - 139.31) < 0.05, str(g["height_mm"]))
    check("width-only pair 85.98 mm", abs(g["width_only_max_pair_mm"] - 85.98) < 0.05,
          str(g["width_only_max_pair_mm"]))

    # --- the walled fit is smaller than the width-only bound ---
    d_z = rows["width-only bound (round 59, zero wall)"]["D_mm"]
    d_2 = rows["2.0 mm wall + 2.0 mm web"]["D_mm"]
    check("zero-wall corridor D=84.0", abs(d_z - 84.0) < 0.51, str(d_z))
    check("2 mm wall+web corridor D=81.0", abs(d_2 - 81.0) < 0.51, str(d_2))
    check("walled fit smaller than zero-wall", d_2 < d_z, "%s < %s" % (d_2, d_z))
    check("walled 2 mm fit is below the width-only 85.97 claim", d_2 < 85.97)

    # --- corridor location ---
    r2 = rows["2.0 mm wall + 2.0 mm web"]
    check("2 mm corridor sits in the wide forebody", -0.20 <= r2["corridor_x0"] <= -0.05,
          str(r2["corridor_x0"]))
    check("2 mm corridor length covers the 3-stage stack",
          (r2["corridor_x1"] - r2["corridor_x0"]) * 1000 >= r2["stack_mm"] - 1e-6,
          "%s mm vs %s mm" % ((r2["corridor_x1"] - r2["corridor_x0"]) * 1000, r2["stack_mm"]))

    # --- thrust: the walled fit still clears the +20 % requirement ---
    t2 = trows["2.0 mm wall + 2.0 mm web"]
    check("D=81 eta90 thrust 79.81 N", abs(t2["thrust_eta090_N"] - 79.81) < 0.05,
          str(t2["thrust_eta090_N"]))
    check("D=81 eta85 thrust 75.86 N", abs(t2["thrust_eta085_N"] - 75.86) < 0.05,
          str(t2["thrust_eta085_N"]))
    check("D=81 clears 1.2x56.31 at eta 0.90", t2["clears_20pct_eta090"] is True)
    check("D=81 clears 1.2x56.31 at eta 0.85", t2["clears_20pct_eta085"] is True)
    check("D=81 does NOT clear the 67.67 stress case at eta 0.90",
          t2["clears_stress_eta090"] is False)

    # --- R-12 / R-13 compliance at 2.7 kW ---
    check("2.7 kW stage current 60.81 A at 44.4 V", abs(r["stage_current_nominal_A"] - 60.81) < 0.02,
          str(r["stage_current_nominal_A"]))
    check("2.7 kW sag stage current > 60 A", r["stage_current_sag_A"] > 60.0,
          str(r["stage_current_sag_A"]))
    check("2.7 kW is R-12 non-compliant", r["r12_compliant"] is False)
    check("2.7 kW is R-13 non-compliant", r["r13_compliant"] is False)
    check("R-13 overshoot 1.70 A", abs(r["over_r13_A"] - 1.70) < 0.05, str(r["over_r13_A"]))
    check("R-12 overshoot 10.81 A", abs(r["over_r12_A"] - 10.81) < 0.05, str(r["over_r12_A"]))
    check("ESC phase at 2.7 kW 66.10 A nominal", abs(r["phase_current_nominal_A"] - 66.10) < 0.05,
          str(r["phase_current_nominal_A"]))
    check("R-13 compliant per-stage power 2636.7 W loaded",
          abs(r["p_r13_compliant_per_stage_W"] - 2636.7) < 0.5,
          str(r["p_r13_compliant_per_stage_W"]))
    check("R-13 compliant point still clears C1 at eta 0.90",
          r["thrust_at_r13_compliant"]["eta090_N"] >= 67.57,
          str(r["thrust_at_r13_compliant"]["eta090_N"]))
    check("R-12 compliant point barely clears C1 at eta 0.90",
          r["thrust_at_r12_compliant"]["eta090_N"] >= 67.57,
          str(r["thrust_at_r12_compliant"]["eta090_N"]))

    # --- honesty flags ---
    check("limits list present", len(d["limits"]) >= 4)
    check("provenance has STL sha256", bool(d["provenance"]["stl_sha256"]))
    check("verdict names the compliance question", "requirements question" in d["verdict"]["compliance"])

    nfail = sum(1 for _, ok, _ in CHECKS if not ok)
    print()
    print("%d checks, %d failed" % (len(CHECKS), nfail))
    return 1 if nfail else 0


if __name__ == "__main__":
    raise SystemExit(main())
