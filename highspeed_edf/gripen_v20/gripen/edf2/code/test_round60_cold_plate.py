#!/usr/bin/env python3
"""Round 60c checks: active pack-cooling hardware sizing.

Pins the owner-facing answer to "what hardware does the sustained point need":
  * the cold plate itself is small (0.205 m2 channel area, 3.5 L/min, ~5 W pump);
  * the hard part is air-side rejection: ~0.50 m2 of heat-transfer surface =
    54 % of the 0.92 m2 wetted airframe, at the drag-basis air-side h (281 W/m2K)
    and the 17.5 K coolant-to-ram-air budget;
  * a separate external radiator is impossible (a 0.02 m2 face at 164 m/s is
    ~218 N drag, 4x the 56.3 N drag budget);
  * the loop adds ~1.17 kg and takes the actuator-disk static T/W from 2.046 to
    ~1.77, below R-04's 2.0;
  * a bigger pack cuts q_pack and the rejection area (16.2 Ah -> 0.27 m2, 29 %).

Run:  python test_round60_cold_plate.py
"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "round60_cold_plate.py")
OUT = os.path.join(HERE, "round60_cold_plate.json")

fails = []


def ck(ok, msg):
    print(("  ok   " if ok else "  FAIL ") + msg)
    if not ok:
        fails.append(msg)


def main():
    print("== round 60c active-cooling hardware checks ==")
    p = subprocess.run([sys.executable, SCRIPT], cwd=HERE, capture_output=True, text=True)
    ck(p.returncode == 0, "solver exits 0 (got %d)" % p.returncode)
    if p.returncode != 0:
        print(p.stdout[-2000:])
        print(p.stderr[-2000:])
    d = json.load(open(OUT, encoding="utf-8"))
    c = d["constants"]

    # thermal chain is explicit and sums to the 60 C pack limit
    ch = d["thermal_chain"]
    ck(abs(ch["pack_limit_C"] - 60.0) < 1e-9, "pack limit is 60 C")
    ck(abs(ch["coolant_mean_C"] - 50.0) < 1e-9, "coolant mean is 50 C")
    ck(abs(ch["of_which_plate_K"] + ch["of_which_cell_to_plate_K"] - ch["pack_to_coolant_K"]) < 1e-9,
       "pack->coolant 10 K splits into 4 K plate + 6 K cell-to-plate")
    ck(abs(ch["coolant_to_air_K"] - (50.0 - ch["air_temperature_C"])) < 0.01,
       "coolant->air dT is 50 C - ram air (got %.2f K)" % ch["coolant_to_air_K"])
    ck(abs(c["t_skin_air_C"] - 32.52) < 0.05, "ram air at 480 km/h is 32.52 C")

    # cold plate is small
    pl = d["cold_plate"]
    ck(abs(pl["channel_area_m2"] - 0.205) < 0.01,
       "cold-plate channel area ~0.205 m2 (got %.3f)" % pl["channel_area_m2"])
    ck(abs(pl["flow_L_min"] - 3.53) < 0.05, "flow ~3.53 L/min (got %.2f)" % pl["flow_L_min"])
    ck(pl["pump_W"] < 10.0, "pump power < 10 W (got %.1f W)" % pl["pump_W"])
    ck(abs(d["pack_heat_W"] - 2456.4) < 1.0,
       "pack heat at 2700 W is ~2456 W (got %.1f)" % d["pack_heat_W"])

    # air side is the hard part
    ar = d["air_side"]["reynolds"]
    af = d["air_side"]["flatplate"]
    ck(abs(c["h_air_reynolds_W_m2K"] - 281.0) < 2.0,
       "Reynolds-analogy h ~281 W/m2K (got %.1f)" % c["h_air_reynolds_W_m2K"])
    ck(abs(c["h_air_flatplate_W_m2K"] - 298.0) < 3.0,
       "flat-plate h cross-check ~298 W/m2K (got %.1f)" % c["h_air_flatplate_W_m2K"])
    ck(abs(ar["area_m2"] - 0.50) < 0.02, "air-side area ~0.50 m2 (got %.2f)" % ar["area_m2"])
    ck(abs(af["area_m2"] - 0.47) < 0.02, "flat-plate air-side area ~0.47 m2 (got %.2f)" % af["area_m2"])
    ck(ar["area_frac_of_wetted"] > 0.5,
       "area exceeds 50 %% of the wetted airframe (got %.0f %%)" % (100 * ar["area_frac_of_wetted"]))
    ck(abs(ar["footprint_m2"] - 0.050) < 0.003,
       "core footprint ~0.050 m2 at 10 m2/m2 (got %.3f)" % ar["footprint_m2"])
    ck(ar["UA_W_K"] > 130, "UA > 130 W/K (got %.0f)" % ar["UA_W_K"])

    # external radiator impossible
    ext = d["external_radiator_drag_N"]
    ck(ext["face_0p02"] > 100, "0.02 m2 external face drag > 100 N (got %.0f)" % ext["face_0p02"])
    ck(ext["face_0p02"] > 3 * 56.31,
       "external 0.02 m2 face drag is > 3x the 56.3 N drag budget (4x)")

    # sensitivity behaviour
    hs = {r["case"]: r for r in d["h_sensitivity"]}
    ck(hs["h 200 W/m2K (conservative)"]["area_m2"] > hs["h 400 W/m2K (optimistic)"]["area_m2"],
       "lower h needs more area")
    hot = hs["h 281, 40 C day (ram air +10 K)"]
    ck(hot["area_frac_of_wetted"] > 1.0,
       "on a 40 C day the rejection area exceeds the whole wetted airframe (%.0f %%)"
       % (100 * hot["area_frac_of_wetted"]))

    # capacity trade: bigger pack -> lower q and smaller area
    sw = {r["ah"]: r for r in d["capacity_sweep"]}
    ck(sw[16.2]["q_pack_W"] < sw[8.1]["q_pack_W"], "16.2 Ah pack has lower q_pack")
    ck(sw[16.2]["air_area_m2"] < sw[8.1]["air_area_m2"], "16.2 Ah pack needs less rejection area")
    ck(abs(sw[16.2]["air_area_m2"] - 0.27) < 0.02,
       "16.2 Ah air area ~0.27 m2 (got %.2f)" % sw[16.2]["air_area_m2"])
    ck(sw[24.0]["q_pack_W"] < 1000, "24 Ah pack q_pack < 1 kW")

    # added mass and T/W
    m = d["mass_and_tw"]
    ck(abs(m["added_mass_kg"] - 1.17) < 0.01, "loop adds 1.17 kg (got %.2f)" % m["added_mass_kg"])
    ck(m["tw_actuator_disk"] < 2.0,
       "actuator-disk static T/W falls below R-04's 2.0 (got %.3f)" % m["tw_actuator_disk"])
    ck(m["tw_power_closure"] > 2.0,
       "power_closure static T/W stays above 2.0 (got %.3f)" % m["tw_power_closure"])

    # verdict
    v = d["verdict"]
    ck(v["closeable_2700_sustained"] is False,
       "2.7 kW sustained is NOT closeable within half the wetted airframe")
    ck("flush skin exchanger" in v["statement"], "verdict names the flush skin exchanger route")
    ck("LIQUID-LOOP" in v["statement"], "verdict says it is a liquid-loop problem")
    ck("218" in v["statement"] or "external radiator" in v["statement"],
       "verdict states the external radiator is impossible")
    ck(len(d["limits"]) >= 5, "limits list present")

    print()
    if fails:
        print("RED: %d failed" % len(fails))
        for f in fails:
            print("   - " + f)
        return 1
    print("GREEN: all round60c active-cooling hardware checks pass")
    return 0


if __name__ == "__main__":
    sys.exit(main())
