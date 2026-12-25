#!/usr/bin/env python3
"""Round 60b checks: the sustained point and active pack cooling.

Pins the owner-facing answer:
  * 2.7 kW/motor is a BURST on the passive pack (pack is the binding node, ~172x
    its allowable at steady state);
  * holding 2.7 kW sustained needs r_pack <= ~0.0143 K/W (liquid cold plate),
    and the locked R-12/R-13 caps independently limit sustained/burst to
    ~2251 / ~2637 W/motor;
  * the cooling ladder is monotone and a liquid cold plate at 0.014 K/W clears
    2700 W sustained.

Run:  python test_round60_sustained_point.py
"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "round60_sustained_point.py")
OUT = os.path.join(HERE, "round60_sustained_point.json")

fails = []


def ck(ok, msg):
    print(("  ok   " if ok else "  FAIL ") + msg)
    if not ok:
        fails.append(msg)


def main():
    print("== round 60b sustained-point checks ==")
    p = subprocess.run([sys.executable, SCRIPT], cwd=HERE, capture_output=True, text=True)
    ck(p.returncode == 0, "solver exits 0 (got %d)" % p.returncode)
    if p.returncode != 0:
        print(p.stdout[-2000:])
        print(p.stderr[-2000:])
    d = json.load(open(OUT, encoding="utf-8"))

    c = d["constants"]
    ck(abs(c["pack_allow_C"] - 60.0) < 1e-9, "pack allowable is 60 C")
    ck(abs(c["r_pack_passive_K_W"] - 4.20) < 1e-9, "passive r_pack is the solver default 4.20 K/W")

    # passive pack: sustained power is tiny and the pack is the binding node
    lad = {r["cooling"]: r for r in d["cooling_ladder"]}
    passive = lad["passive (no pack cooling)"]
    ck(passive["sustained_power_W_per_motor"] < 500,
       "passive sustained power < 500 W/motor (got %.0f)" % passive["sustained_power_W_per_motor"])
    ck(passive["passes_2700_sustained"] is False, "passive pack does not hold 2700 W sustained")
    ck(abs(passive["pack_steady_at_2700_C"] - 10341.7) < 1.0,
       "passive pack steady at 2700 W is ~10342 C (got %.1f)" % passive["pack_steady_at_2700_C"])
    ck(d["binding_at_2700"]["node"] == "pack", "binding node at 2700 W passive is the pack")
    ck(d["binding_at_2700"]["ratio"] > 100, "pack ratio > 100x allowable at 2700 W passive")
    # motor/ESC nodes pass steady at 2700 W
    nr = d["binding_at_2700"]["node_ratios"]
    ck(nr["winding"] < 1.0 and nr["stator"] < 1.0 and nr["esc"] < 1.0,
       "winding/stator/ESC pass steady at 2700 W (ratios %.2f/%.2f/%.2f)"
       % (nr["winding"], nr["stator"], nr["esc"]))

    # ladder is monotone: lower r_pack -> higher sustained power
    # (the ladder is ordered passive -> liquid, i.e. r_pack decreases, so the
    #  sustained power must be non-decreasing)
    powers = [r["sustained_power_W_per_motor"] for r in d["cooling_ladder"]]
    ck(all(powers[i] <= powers[i + 1] for i in range(len(powers) - 1)),
       "sustained power rises as r_pack falls: %s" % powers)

    # required r_pack for 2.7 kW sustained and the liquid design row
    req = d["required_r_pack"]["design_2700W"]
    ck(abs(req["r_pack_K_W"] - 0.01425) < 0.0005,
       "required r_pack for 2700 W sustained ~0.01425 K/W (got %.5f)" % req["r_pack_K_W"])
    ck(req["implied_h_W_m2K"] > 600,
       "implied h > 600 W/m2K (liquid cold plate, got %.0f)" % req["implied_h_W_m2K"])
    liquid = lad["liquid cold plate (design)"]
    ck(liquid["passes_2700_sustained"] is True,
       "liquid cold plate (0.014 K/W) clears 2700 W sustained (got %.0f W/motor)"
       % liquid["sustained_power_W_per_motor"])
    ck(d["verdict"]["sustained_2700_with_passive_pack"] is False,
       "verdict: passive pack cannot hold 2700 W sustained")
    ck(d["verdict"]["sustained_2700_with_liquid_0p0140"] is True,
       "verdict: liquid cold plate can hold 2700 W sustained")

    # locked current caps
    cl = d["current_limited"]
    ck(abs(cl["r12_50A_W_per_motor"] - 2251.0) < 5.0,
       "R-12 50 A/stage -> ~2251 W/motor (got %.1f)" % cl["r12_50A_W_per_motor"])
    ck(abs(cl["r13_60A_W_per_motor"] - 2637.0) < 5.0,
       "R-13 60 A/stage -> ~2637 W/motor (got %.1f)" % cl["r13_60A_W_per_motor"])

    # pack energy at 2.7 kW
    en = d["pack_energy"]
    ck(abs(en["run_time_s_8p1Ah"] - 79.9) < 1.0,
       "8.1 Ah pack energy limit at 2700 W/motor ~80 s (got %.1f)" % en["run_time_s_8p1Ah"])
    ck(abs(en["run_time_s_9p16Ah"] - 90.4) < 1.0,
       "9.16 Ah pack energy limit at 2700 W/motor ~90 s (got %.1f)" % en["run_time_s_9p16Ah"])
    ck(en["run_time_s_8p1Ah"] > 35.4,
       "pack energy (80 s) is longer than the pack thermal limit (35.4 s), so "
       "thermal binds first")

    # honesty: no passive-pack sustained claim at 2700 W
    ck("BURST" in d["verdict"]["statement"], "verdict says 2.7 kW is a burst on the passive pack")
    ck("liquid cold plate" in d["verdict"]["statement"],
       "verdict names the liquid cold plate requirement")
    ck(len(d["limits"]) >= 4, "limits list present")

    print()
    if fails:
        print("RED: %d failed" % len(fails))
        for f in fails:
            print("   - " + f)
        return 1
    print("GREEN: all round60b sustained-point checks pass")
    return 0


if __name__ == "__main__":
    sys.exit(main())
