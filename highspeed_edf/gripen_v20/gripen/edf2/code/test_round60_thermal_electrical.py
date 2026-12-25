#!/usr/bin/env python3
"""Tests for round60_thermal_electrical.py -- the 2.7 kW thermal/electrical closure.

Pins the key numbers and runs a mutation harness against the generator: each
mutant corrupts one design parameter and must be caught by the assertions.

Run from anywhere:
    python test_round60_thermal_electrical.py
"""
import copy
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
J = os.path.join(HERE, "round60_thermal_electrical.json")
sys.path.insert(0, HERE)

fails = []


def ck(cond, msg):
    if not cond:
        fails.append(msg)


_COUNT = [0]


def check(d):
    """All numeric assertions on the generated JSON. Returns list of failures."""
    f = []
    _COUNT[0] = 0

    def c(cond, msg):
        _COUNT[0] += 1
        if not cond:
            f.append(msg)

    # ---- structure -------------------------------------------------------
    for k in ("design", "electrical", "thermal", "sensitivity",
              "pack_vs_power", "mass_and_tw", "gates", "verdict",
              "r12_r13_conflict", "assumptions", "limits", "provenance"):
        c(k in d, "top-level key missing: " + k)

    e = d["electrical"]
    # ---- electrical ------------------------------------------------------
    c(abs(e["bus_current_nominal_A"] - 60.811) < 0.01,
      "bus current nominal should be 60.81 A")
    c(abs(e["phase_current_nominal_A"] - 66.097) < 0.01,
      "phase current nominal should be 66.10 A")
    c(abs(e["bus_current_sag_8p1Ah_A"] - 61.694) < 0.02,
      "bus current sag (8.1 Ah) should be 61.69 A")
    c(abs(e["phase_current_sag_8p1Ah_A"] - 67.059) < 0.02,
      "phase current sag (8.1 Ah) should be 67.06 A")
    c(abs(e["r12_over_by_A"] - 10.811) < 0.01, "R-12 over by 10.81 A")
    c(abs(e["r13_over_by_A_sag"] - 1.694) < 0.02, "R-13 over by 1.69 A at sag")
    c(e["esc_rating_A"] == 60.0, "ESC rating 60 A")
    c(e["esc_required_A"] == 70.0, "ESC required 70 A/phase")
    c(abs(e["esc_over_by_A_sag"] - 7.059) < 0.02, "ESC over by 7.06 A at sag")
    c(abs(e["copper_worst_A_at_18um"] - 65.1) < 0.01, "copper worst 65.1 A at 18 um")
    c(abs(e["copper_short_A_sag"] - 1.959) < 0.02, "copper short 1.96 A at sag")
    c(abs(e["copper_new_A_at_25um"] - 90.4) < 0.2, "25 um copper ~90.4 A")
    c(e["pack_c_rate_8p1Ah"] > 45.0 and e["pack_c_rate_8p1Ah"] < 46.0,
      "8.1 Ah C-rate 45.7 C")
    c(e["pack_c_rate_9p16Ah"] < 40.0, "9.16 Ah C-rate 39.8 C")
    c(e["pack_8p1_within_45C_cont"] is False, "8.1 Ah fails 45 C continuous")
    c(e["pack_9p16_within_45C_cont"] is True, "9.16 Ah passes 45 C continuous")

    # ---- thermal design --------------------------------------------------
    t = d["thermal"]
    des = t["design_8p1Ah"]
    c(abs(des["r_sa_K_W"] - 0.1889) < 0.002, "design r_sa 0.1889 K/W")
    c(abs(des["r_esc_K_W"] - 0.7805) < 0.005, "design r_esc 0.7805 K/W")
    c(abs(des["steady_C"]["winding"] - 141.6) < 0.5, "winding 141.6 C")
    c(abs(des["steady_C"]["stator"] - 96.8) < 0.5, "stator 96.8 C")
    c(abs(des["steady_C"]["esc"] - 91.6) < 0.5, "ESC 91.6 C")
    c(des["design_pass"] is False,
      "design_pass is False because pack transient is the residual limit")
    c(des["first_limit_node"] == "pack", "first transient limit is the pack")
    c(abs(des["pack_limit_s"] - 35.42) < 0.2, "pack 60 C at 35.4 s (8.1 Ah)")
    c(abs(t["design_9p16Ah"]["pack_limit_s"] - 45.3) < 0.2,
      "pack 60 C at 45.3 s (9.16 Ah)")
    c(abs(des["steady_C"]["hub"] - 36.1) < 0.5, "hub 36.1 C")
    c(abs(des["steady_C"]["airframe"] - 34.0) < 0.5, "airframe 34.0 C")

    # ---- baseline reproduction ------------------------------------------
    b = t["baseline"]
    c(abs(b["steady_C"]["esc"] - 157.16) < 0.2, "baseline ESC 157.2 C")
    # round 59 pinned v_term 43.866 / i_pack 364.38 -> 181.64 C; the loaded
    # 8.1 Ah sag point here is 43.764 V / 370.17 A -> 181.85 C.  Same physics.
    c(abs(b["steady_C"]["winding"] - 181.85) < 0.2, "baseline winding 181.85 C")
    c(abs(b["steady_C"]["stator"] - 137.04) < 0.2, "baseline stator 137.0 C")
    c(b["first_limit_node"] == "stator", "baseline first limit stator")
    c(abs(b["first_limit_s"] - 32.02) < 0.2, "baseline first limit 32.0 s")

    # ---- thresholds ------------------------------------------------------
    thr = t["thresholds_8p1Ah"]
    c(abs(thr["r_sa_for_winding_155_C"] - 0.2308) < 0.002,
      "r_sa threshold for winding 0.2308 K/W")
    c(abs(thr["r_sa_for_stator_120_C"] - 0.2616) < 0.002,
      "r_sa threshold for stator 0.2616 K/W")
    c(abs(thr["r_esc_for_esc_100_C"] - 0.8981) < 0.002,
      "r_esc threshold for ESC 0.8981 K/W")

    # ---- R-13 point ------------------------------------------------------
    r13 = t["r13_compliant_point"]
    c(abs(r13["p_motor_W"] - 2636.7) < 0.1, "R-13 point 2636.7 W/motor")
    c(abs(r13["bus_per_motor_A"] - 60.0) < 0.05, "R-13 point 60 A/stage")
    c(abs(r13["phase_A"] - 65.2) < 0.1, "R-13 point 65.2 A phase")
    c(abs(r13["steady_8p1Ah"]["winding"] - 137.7) < 0.5, "R-13 winding 137.7 C")
    c(abs(r13["steady_8p1Ah"]["esc"] - 90.3) < 0.5, "R-13 ESC 90.3 C")

    # ---- sensitivity -----------------------------------------------------
    sens = {s["case"]: s for s in d["sensitivity"]}
    c("eta_motor 0.90" in sens and "T_amb 35 C" in sens,
      "sensitivity has eta and ambient rows")
    c(sens["eta_motor 0.90"]["winding_C"] < sens["eta_motor 0.86"]["winding_C"],
      "higher eta lowers winding temperature")
    c(sens["T_amb 35 C"]["winding_C"] > 141.6, "35 C ambient raises winding")
    c(sens["r_sa +20 %"]["winding_C"] > 141.6, "r_sa +20 % raises winding")
    c(sens["r_sa +20 %"]["winding_C"] < 155.0,
      "r_sa +20 % still passes winding (robustness)")
    c(sens["r_esc +20 %"]["esc_C"] > 100.0,
      "r_esc +20 % fails ESC (sensitivity is real)")

    # ---- gates -----------------------------------------------------------
    g = {x["gate"]: x["status"] for x in d["gates"]}
    c(g.get("E-ESC-rating") == "PASS", "E-ESC-rating PASS")
    c(g.get("E-copper") == "PASS", "E-copper PASS")
    c(g.get("E-R12") == "FAIL", "E-R12 FAIL")
    c(g.get("E-R13") == "FAIL", "E-R13 FAIL")
    c(g.get("T-ESC") == "PASS", "T-ESC PASS")
    c(g.get("T-winding") == "PASS", "T-winding PASS")
    c(g.get("T-stator") == "PASS", "T-stator PASS")
    c(g.get("T-structure") == "PASS", "T-structure PASS")
    c(g.get("T-pack-transient-30s") == "PASS", "T-pack-transient-30s PASS")
    c(g.get("T-pack-continuous-2p7kW") == "FAIL",
      "T-pack-continuous-2p7kW FAIL")

    # ---- R-12/R-13 conflict flag ----------------------------------------
    c(d["r12_r13_conflict"]["flag"] is True, "R-12/R-13 conflict flagged")

    # ---- mass ------------------------------------------------------------
    rows = {r["case"]: r for r in d["mass_and_tw"]["rows"]}
    c(rows["baseline 8.1 Ah"]["tw_power_closure_basis"] > 2.0,
      "baseline T/W on power_closure basis > 2.0")
    c(rows["+ collars + sink + 9.16 Ah"]["tw_power_closure_basis"] > 2.0,
      "full closure T/W on power_closure basis stays > 2.0")
    c(abs(rows["+ collars + ESC sink"]["tw_actuator_disk_bound"] - 1.921) < 0.01,
      "collars + ESC sink actuator-disk T/W 1.921")
    c(rows["+ collars + sink + 9.16 Ah"]["tw_actuator_disk_bound"] < 2.0,
      "full closure drops conservative actuator-disk T/W below 2.0 (R-04 risk)")
    c(abs(rows["+ collars + sink + 9.16 Ah"]["auw_kg"] - 8.386) < 0.01,
      "full closure AUW 8.386 kg")

    # ---- provenance ------------------------------------------------------
    c(len(d["provenance"]) >= 5, "provenance hashes >= 5 inputs")
    c(all(len(v) == 64 for v in d["provenance"].values()),
      "provenance values are sha256 hex")

    return f


def mutants(d):
    """Each mutant corrupts one number; check() must report at least one failure."""
    out = []

    def m(name, fn):
        x = copy.deepcopy(d)
        fn(x)
        out.append((name, len(check(x)) > 0))

    m("bus current 60.81 -> 50.0",
      lambda x: x["electrical"].__setitem__("bus_current_nominal_A", 50.0))
    m("phase current 66.10 -> 60.0",
      lambda x: x["electrical"].__setitem__("phase_current_nominal_A", 60.0))
    m("R-12 over 10.81 -> 0",
      lambda x: x["electrical"].__setitem__("r12_over_by_A", 0.0))
    m("ESC rating 60 -> 70",
      lambda x: x["electrical"].__setitem__("esc_rating_A", 70.0))
    m("copper 18um 65.1 -> 90.4",
      lambda x: x["electrical"].__setitem__("copper_worst_A_at_18um", 90.4))
    m("design r_sa 0.1889 -> 0.3152",
      lambda x: x["thermal"]["design_8p1Ah"].__setitem__("r_sa_K_W", 0.3152))
    m("design r_esc 0.7805 -> 1.70",
      lambda x: x["thermal"]["design_8p1Ah"].__setitem__("r_esc_K_W", 1.70))
    m("winding 141.6 -> 181.6",
      lambda x: x["thermal"]["design_8p1Ah"]["steady_C"].__setitem__("winding", 181.6))
    m("ESC 91.6 -> 157.2",
      lambda x: x["thermal"]["design_8p1Ah"]["steady_C"].__setitem__("esc", 157.2))
    m("pack limit 35.4 -> 60.0",
      lambda x: x["thermal"]["design_8p1Ah"].__setitem__("pack_limit_s", 60.0))
    m("r_sa threshold 0.2308 -> 0.3152",
      lambda x: x["thermal"]["thresholds_8p1Ah"].__setitem__(
          "r_sa_for_winding_155_C", 0.3152))
    m("r_esc threshold 0.8981 -> 1.70",
      lambda x: x["thermal"]["thresholds_8p1Ah"].__setitem__(
          "r_esc_for_esc_100_C", 1.70))
    m("R-13 point 2636.7 -> 2700",
      lambda x: x["thermal"]["r13_compliant_point"].__setitem__(
          "p_motor_W", 2700.0))
    m("conflict flag True -> False",
      lambda x: x["r12_r13_conflict"].__setitem__("flag", False))
    m("T-ESC gate PASS -> FAIL",
      lambda x: [g.__setitem__("status", "FAIL") for g in x["gates"]
                 if g["gate"] == "T-ESC"])
    m("T-winding gate PASS -> FAIL",
      lambda x: [g.__setitem__("status", "FAIL") for g in x["gates"]
                 if g["gate"] == "T-winding"])
    m("pack transient gate PASS -> FAIL",
      lambda x: [g.__setitem__("status", "FAIL") for g in x["gates"]
                 if g["gate"] == "T-pack-transient-30s"])
    m("actuator-disk T/W +collars+sink 1.921 -> 2.05",
      lambda x: [r.__setitem__("tw_actuator_disk_bound", 2.05)
                 for r in x["mass_and_tw"]["rows"]
                 if r["case"] == "+ collars + ESC sink"])
    m("power_closure T/W baseline 2.713 -> 1.99",
      lambda x: [r.__setitem__("tw_power_closure_basis", 1.99)
                 for r in x["mass_and_tw"]["rows"]
                 if r["case"] == "baseline 8.1 Ah"])
    m("provenance hash truncated",
      lambda x: x["provenance"].__setitem__(
          next(iter(x["provenance"])), "abc"))
    return out


def main():
    ck(os.path.isfile(J), "round60_thermal_electrical.json missing")
    if not os.path.isfile(J):
        print("RED: %d failure(s)" % len(fails))
        for f in fails:
            print("  -", f)
        return 1
    d = json.load(open(J, encoding="utf-8"))
    fails.extend(check(d))
    n_checks = _COUNT[0]
    muts = mutants(d)
    caught = sum(1 for _, ok in muts if ok)
    for name, ok in muts:
        if not ok:
            fails.append("mutant NOT caught: " + name)
    print("round60 thermal/electrical: %d checks, %d failed; mutants %d/%d caught"
          % (n_checks, len(fails), caught, len(muts)))
    if fails:
        for f in fails:
            print("  -", f)
        return 1
    print("GREEN")
    return 0


if __name__ == "__main__":
    sys.exit(main())
