#!/usr/bin/env python3
"""Tests for round59_hardware_gates.py -- the three hardware gates at 2.7 kW.

Written red before the generator existed, then green; extended red/green for the
copper-shortfall, aggregate-convention and flattened-duct sections. Run from anywhere:

    python test_round59_hardware_gates.py
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
J = os.path.join(HERE, "round59_hardware_gates.json")

fails = []


def ck(cond, msg):
    if not cond:
        fails.append(msg)


def main():
    ck(os.path.isfile(J), "round59_hardware_gates.json missing")
    if not os.path.isfile(J):
        print("RED: %d failure(s)" % len(fails))
        for f in fails:
            print("  -", f)
        return 1
    d = json.load(open(J, encoding="utf-8"))

    # ---- top level -------------------------------------------------------
    for k in ("esc", "fans", "thermal", "verdict", "provenance"):
        ck(k in d, "top-level key missing: " + k)

    # ---- ESC -------------------------------------------------------------
    esc = d["esc"]
    for k in ("rating_A", "rating_kind", "source_file", "current_at_2700W_A",
              "over_by_A", "required_rating_A", "copper_worst_phase_A",
              "copper_shortfall_nominal_A", "copper_shortfall_sag_A"):
        ck(k in esc, "esc key missing: " + k)
    ck(esc.get("rating_A") == 60.0, "rating_A should be 60")
    ck(abs(esc.get("current_at_2700W_A", 0) - 66.097) < 0.01,
       "phase current at 2700 W should be 66.10 A (60.81/0.92)")
    ck(abs(esc.get("over_by_A", 0) - 6.097) < 0.01, "over_by_A should be 6.10 A")
    ck(esc.get("required_rating_A") == 70.0, "required_rating_A should be 70")
    ck(abs(esc.get("sag_phase_current_A", 0) - 67.06) < 0.02, "sag phase current ~67.06 A")
    ck(esc.get("copper_worst_phase_A") == 65.1, "copper worst phase 65.1 A")
    ck(abs(esc.get("copper_shortfall_nominal_A", -99)
           - (esc["current_at_2700W_A"] - 65.1)) < 0.01,
       "copper shortfall nominal = 66.10 - 65.1 = 1.00 A")
    ck(abs(esc.get("copper_shortfall_sag_A", -99)
           - (esc["sag_phase_current_A"] - 65.1)) < 0.01,
       "copper shortfall sag = 67.06 - 65.1 = 1.96 A")
    ck(esc.get("aggregate_required_A") == 420.0, "70 A x 6 = 420 A")
    note = esc.get("aggregate_convention_note", "")
    ck("sqrt(3)" in note and "channel-sum" in note,
       "aggregate convention note distinguishes 6*I_phase from sqrt3*6*I_phase")
    ck("copper" in esc.get("verdict", "").lower()
       and "short" in esc.get("verdict", "").lower(),
       "verdict states the copper shortfall")

    # ---- fans ------------------------------------------------------------
    fans = d["fans"]
    for k in ("shipped_mm", "design_fan_mm", "max_installable_mm", "sources",
              "shipped_duct_section_mm", "flat_duct_requirement_mm", "fit"):
        ck(k in fans, "fans key missing: " + k)
    ck(abs(fans.get("shipped_mm", 0) - 87.6) < 0.01, "shipped 87.6")
    ck(abs(fans.get("design_fan_mm", 0) - 131.91) < 0.01, "design fan 131.91")
    ck(abs(fans.get("max_installable_mm", 0) - 91.414539) < 0.01,
       "max installable 91.41")
    fit = fans["fit"]
    ck(fans.get("shipped_duct_section_mm", {}).get("width") == 84.9,
       "shipped duct width 84.9 mm")
    ck(fans.get("shipped_duct_section_mm", {}).get("height") == 95.9,
       "shipped duct height 95.9 mm")
    ck(abs(fit.get("shipped_pair_width_mm", 0) - 169.8) < 0.05,
       "two shipped ducts = 169.8 mm, fits 172")
    ck(fit.get("shipped_pair_fits_172") is True, "shipped pair fits 172")
    ck(fit.get("circular_87p6_pair_width_mm") == 175.2,
       "two circular 87.6 = 175.2")
    ck(fit.get("design_fan_single_fits_172x139") is True,
       "single 131.91 fits 139 mm height")
    ck(fit.get("design_fan_fits_cavity") is False, "131.91 does not fit 91.41 cavity")
    ck(fit.get("throat_fits_cavity") is False, "130.59 does not fit 91.41 cavity")
    v = fans.get("verdict", "").lower()
    ck("flattened" in v or "oval" in v, "verdict explains the flattened duct section")

    # ---- thermal ---------------------------------------------------------
    th = d["thermal"]
    for k in ("loss_per_motor_W", "esc_C", "esc_limit_C", "winding_C",
              "winding_limit_C", "r_sa_needed", "r_esc_needed", "thresholds"):
        ck(k in th, "thermal key missing: " + k)
    ck(abs(th.get("loss_per_motor_W", 0) - 395.28) < 0.05, "loss/motor 395.28")
    ck(abs(th.get("esc_C", 0) - 157.2) < 0.2, "ESC 157.2 C")
    ck(th.get("esc_limit_C") == 100.0, "ESC limit 100 C")
    ck(abs(th.get("winding_C", 0) - 181.6) < 0.2, "winding 181.6 C")
    ck(th.get("winding_limit_C") == 155.0, "winding limit 155 C")
    ck(abs(th.get("r_sa_needed", 0) - 0.2315) < 0.002,
       "r_sa threshold at 2700 W ~0.2315")
    ck(abs(th.get("r_esc_needed", 0) - 0.8981) < 0.002,
       "r_esc threshold at 2700 W ~0.8981")
    t2700 = th.get("thresholds", {}).get("at_2700W", {})
    t2664 = th.get("thresholds", {}).get("at_2664W", {})
    ck(abs(t2700.get("r_sa_for_winding_155_C", 0) - 0.2315) < 0.002,
       "2700 W r_sa threshold")
    ck(abs(t2664.get("r_sa_for_winding_155_C", 0) - 0.2385) < 0.002,
       "2664 W r_sa threshold 0.2385 (the brief's 0.238)")
    ck(abs(t2664.get("r_esc_for_esc_100_C", 0) - 0.9106) < 0.002,
       "2664 W r_esc threshold 0.9106 (the brief's 0.911)")

    # ---- verdict ---------------------------------------------------------
    ck(isinstance(d.get("verdict"), str) and len(d["verdict"]) > 40, "verdict string")
    ck("2700" in d.get("verdict", "") or "2.7" in d.get("verdict", ""),
       "verdict mentions 2.7 kW")

    if fails:
        print("RED: %d failure(s)" % len(fails))
        for f in fails:
            print("  -", f)
        return 1
    print("GREEN: all hardware-gate assertions pass (%d checks)" % 41)
    return 0


if __name__ == "__main__":
    sys.exit(main())
