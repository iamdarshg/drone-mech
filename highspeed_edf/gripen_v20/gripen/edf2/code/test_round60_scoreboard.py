#!/usr/bin/env python3
"""Round 60 scoreboard pins: the scoreboard now reads the round-60 owners.

Round 60 moved the envelope from the round-59 basis to:
  * C1 = 2 x 81.0 mm WALLED duct (2 mm wall + 2 mm web), 79.81 N at eta 0.90 vs
    67.57 N need (+41.7 %), 75.86 N at eta 0.85 (+12.3 %); 85.97 mm was a
    zero-wall width bound;
  * C4.temperature: closed steady-state motor/ESC (91.6 C / 141.6 C) but the
    PACK is the limit (60 C at 35.4 s / 45.3 s) -> FAIL; sustained needs a
    liquid cold plate (r_pack <= 0.0143 K/W);
  * C4.electrical: as-built 60 A ESC fails; 70 A closure passes hardware but
    R-12/R-13 are over;
  * C4.strength: p99 PASS but local root OPEN (UNVERIFIED fillet) -> RUN;
  * C4.control_authority: 2:1 lever + 10 deg flap limit -> PASS, yaw UNVERIFIED;
  * C2/C3 remain UNKNOWN; envelope still NOT MET -> exit 1.

Run:  python test_round60_scoreboard.py
"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SB = os.path.join(HERE, "envelope_scoreboard.py")
OUT = os.path.join(HERE, "envelope_scoreboard.json")

fails = []


def ck(ok, msg):
    print(("  ok   " if ok else "  FAIL ") + msg)
    if not ok:
        fails.append(msg)


def main():
    print("== round 60 scoreboard pins ==")
    p = subprocess.run([sys.executable, SB], cwd=HERE, capture_output=True, text=True)
    d = json.load(open(OUT, encoding="utf-8"))
    by = {c["name"]: c for c in d["criteria"]}
    t = d["thrust"]

    # C1: walled 81 mm duct
    c1 = by["C1 thrust margin >= +20 %"]
    ck(c1["status"] == "PASS", "C1 PASS")
    ck(abs(t["drag"] - 56.31) < 0.05, "drag still the adjudicated 56.31 N")
    ck(abs(t["need"] - 67.57) < 0.05, "need still 67.57 N")
    ck(abs(t["thrust"] - 79.81) < 0.05, "C1 thrust is the walled 81.0 mm row 79.81 N (got %.2f)" % t["thrust"])
    ck(abs(t["thrust_eta085"] - 75.86) < 0.05, "C1 eta-0.85 thrust is 75.86 N (got %.2f)" % t["thrust_eta085"])
    ck("81.0" in c1["detail"], "C1 detail names the 81.0 mm walled duct")
    ck("zero-wall" in c1["detail"] or "85.97" in c1["detail"], "C1 detail notes 85.97 was a zero-wall bound")
    ck(t["margin"] > 0.20, "C1 margin > 20 %% (got %.1f %%)" % (100 * t["margin"]))
    ck(t["thrust_eta085"] > t["need"], "eta 0.85 thrust still clears the need (75.86 > 67.57)")
    ck("82.5" in c1["detail"] or "82.5" in (t.get("caveat") or ""),
       "C1 caveat notes the 82.5 N CFD drag (+46.5 %)")

    # C2/C3 UNKNOWN from the round-60 FSI verdict
    c2 = by["C2 real OpenFOAM aeroelastic run"]
    c3 = by["C3 fully flexible FEA coupled to CFD"]
    ck(c2["status"] == "UNKNOWN", "C2 UNKNOWN")
    ck(c3["status"] == "UNKNOWN", "C3 UNKNOWN")
    ck("82.50" in c2["detail"] or "82.5" in c2["detail"], "C2 detail cites the 82.5 N CFD drag")
    ck("one-way" in c2["detail"], "C2 detail says one-way CFD->beam")
    ck("beam" in c3["detail"], "C3 detail says beam FE, not 3-D FEA")

    # C4.temperature: pack is the limit
    temp = by["C4.temperature"]
    ck(temp["status"] == "FAIL", "C4.temperature FAIL")
    ck("91.6" in temp["detail"], "temperature cites ESC 91.6 C")
    ck("141.6" in temp["detail"], "temperature cites winding 141.6 C")
    ck("pack" in temp["detail"], "temperature names the pack as the limit")
    ck("0.0143" in temp["detail"] or "0.014" in temp["detail"],
       "temperature names the sustained r_pack requirement")
    ck("2251" in temp["detail"] and "2637" in temp["detail"],
       "temperature names the R-12/R-13 current-limited powers")

    # C4.electrical
    elec = by["C4.electrical"]
    ck(elec["status"] == "FAIL", "C4.electrical FAIL")
    ck("66.1" in elec["detail"], "electrical cites 66.1 A nominal")
    ck("67.06" in elec["detail"] or "70 A" in elec["detail"],
       "electrical names the 70 A closure / 67.06 A sag")
    ck("R-12" in elec["detail"] and "R-13" in elec["detail"],
       "electrical names the R-12/R-13 requirement conflict")

    # C4.control_authority: PASS with yaw caveat
    ctrl = by["C4.control_authority"]
    ck(ctrl["status"] == "PASS", "C4.control_authority PASS")
    ck("2:1" in ctrl["detail"] or "2:1" in ctrl["detail"], "control names the 2:1 lever")
    ck("10 deg" in ctrl["detail"], "control names the 10 deg flap limit")
    ck("yaw" in ctrl["detail"] and "UNVERIFIED" in ctrl["detail"],
       "control says yaw is UNVERIFIED")

    # C4.strength: RUN with local root OPEN
    st = by["C4.strength"]
    ck(st["status"] == "RUN", "C4.strength RUN (not signed off)")
    ck("p99 PASS" in st["detail"], "strength says p99 PASS")
    ck("local root OPEN" in st["detail"] or "OPEN" in st["detail"],
       "strength says local root OPEN")
    ck("UNVERIFIED" in st["detail"], "strength says the fillet is UNVERIFIED")

    # C4.pressure / C4.rigidity
    ck(by["C4.pressure"]["status"] == "RUN", "C4.pressure RUN")
    ck("109.4" in by["C4.pressure"]["detail"], "pressure cites 109.4 %")
    ck(by["C4.rigidity"]["status"] == "RUN", "C4.rigidity RUN")
    ck("flutter OPEN" in by["C4.rigidity"]["detail"], "rigidity says flutter OPEN")

    # overall honesty
    counts = d["counts"]
    ck(counts["pass_"] == 2, "2 PASS (got %d)" % counts["pass_"])
    ck(counts["fail"] == 2, "2 FAIL (got %d)" % counts["fail"])
    ck(counts["unknown"] == 2, "2 UNKNOWN (got %d)" % counts["unknown"])
    ck(counts["run"] == 4, "4 RUN (got %d)" % counts["run"])
    ck(d["envelope_met"] is False, "envelope NOT met")
    ck(p.returncode == 1, "scoreboard exits 1 while not met")

    # honesty mutants: C1 must fail if the walled duct is removed; C2 must not pass
    print("\n== mutant: walled 81 mm row removed (falls back to 85.97) ==")
    ds = os.path.join(HERE, "round60_duct_station.json")
    orig = open(ds, "rb").read()
    try:
        m = json.loads(orig.decode("utf-8"))
        m["thrust_rows"] = [r for r in m["thrust_rows"] if abs(r["D_mm"] - 81.0) > 1e-9]
        open(ds, "w", encoding="utf-8").write(json.dumps(m, indent=1))
        p2 = subprocess.run([sys.executable, SB], cwd=HERE, capture_output=True, text=True)
        d2 = json.load(open(OUT, encoding="utf-8"))
        t2 = d2["thrust"]
        ck(abs(t2["thrust"] - 80.96) < 0.05,
           "without the 81 mm row, C1 falls back to the 85.97 mm value 80.96 N (got %.2f)" % t2["thrust"])
    finally:
        open(ds, "wb").write(orig)

    # restore clean artifact
    subprocess.run([sys.executable, SB], cwd=HERE, capture_output=True, text=True)

    print()
    if fails:
        print("RED: %d failed" % len(fails))
        for f in fails:
            print("   - " + f)
        return 1
    print("GREEN: all round60 scoreboard assertions pass")
    return 0


if __name__ == "__main__":
    sys.exit(main())
