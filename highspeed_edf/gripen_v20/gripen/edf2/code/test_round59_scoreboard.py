#!/usr/bin/env python3
"""Round 59 scoreboard pins: C1 on the ADJUDICATED compliant drag, not the 1.596 m body.

The C1 row used to say "FAIL: drag 79.35 N, need 95.22 N, have 77.20 N".  79.35 N is
the 1.596 m body's drag (CD0 built on S_wet 1.5868 m2, 1.31x the 1.35 m closed solid)
and the 1.596 m body is what R-01 forbids.  Round 59 adjudicates 56.31 N for the
buildable R-01-compliant airframe, and the max fitting pair (2 x 85.97 mm) clears the
1.20x requirement at eta 0.90.  These tests pin that and keep the other gates honest.

Run:  python test_round59_scoreboard.py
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


def run_sb():
    p = subprocess.run([sys.executable, SB], cwd=HERE, capture_output=True, text=True)
    return p, json.load(open(OUT, encoding="utf-8"))


def c1(d):
    for c in d["criteria"]:
        if c["name"].startswith("C1"):
            return c
    return None


def main():
    print("== round 59 scoreboard pins ==")
    p, d = run_sb()
    row = c1(d)
    ck(row is not None, "C1 row exists")
    t = d["thrust"]
    ck(abs(t["drag"] - 56.308) < 0.05, "C1 drag is the adjudicated 56.31 N (got %.3f)" % t["drag"])
    ck(abs(t["need"] - 67.57) < 0.05, "C1 need is 1.20 x 56.31 = 67.57 N (got %.3f)" % t["need"])
    ck(t["need"] < 90.0, "C1 need is NOT the old 95.22 N")
    ck(row["status"] == "PASS", "C1 is PASS on the adjudicated basis")
    ck("79.35" not in row["detail"], "C1 detail does not quote the inadmissible 79.35 N")
    ck("56.31" in row["detail"], "C1 detail names 56.31 N")
    ck("85.97" in row["detail"], "C1 detail names the max fitting 2 x 85.97 mm pair")
    ck(t.get("thrust_eta085") is not None, "C1 reports the measured-eta 0.85 thrust")
    ck(t["thrust_eta085"] < t["thrust"], "eta 0.85 thrust is below the eta 0.90 thrust")
    # the other gates must still fail honestly at the 2.7 kW point.
    # (Round 60 replaced the round-59 thermal/electrical figures with the closure
    #  package's: ESC 91.6 C, winding 141.6 C, pack-limited burst; see
    #  test_round60_scoreboard.py for the round-60 pins.)
    by = {c["name"]: c for c in d["criteria"]}
    temp = by["C4.temperature"]
    elec = by["C4.electrical"]
    ck(temp["status"] == "FAIL", "temperature still FAIL")
    ck("91.6" in temp["detail"] and "100" in temp["detail"], "temperature cites ESC 91.6 vs 100 C")
    ck("141.6" in temp["detail"] and "155" in temp["detail"], "temperature cites winding 141.6 vs 155 C")
    ck("pack" in temp["detail"], "temperature names the pack as the remaining limit")
    ck(elec["status"] == "FAIL", "electrical still FAIL")
    ck("66.1" in elec["detail"] and "60" in elec["detail"], "electrical cites 66.1 A vs 60 A")
    ck("70" in elec["detail"], "electrical names the 70 A ESC requirement")
    ck(d["envelope_met"] is False, "envelope still NOT met (honesty: C2/C3 UNKNOWN, 2 FAIL)")
    ck(p.returncode == 1, "scoreboard exit 1 while envelope not met")

    # mutant: put the 1.596 m drag back -> C1 must FAIL again
    print("\n== mutant: drag reverted to 79.35 N ==")
    rb = os.path.join(HERE, "round59_drag_basis.json")
    orig = open(rb, "rb").read()
    try:
        m = json.loads(orig.decode("utf-8"))
        m["compliant_drag_N"] = 79.352
        m["band_N"] = [79.35, 79.35]
        open(rb, "w", encoding="utf-8").write(json.dumps(m, indent=1))
        p2, d2 = run_sb()
        r2 = c1(d2)
        ck(r2["status"] == "FAIL", "with 79.35 N drag restored C1 FAILs")
        ck(abs(d2["thrust"]["need"] - 95.22) < 0.05, "with 79.35 N restored need is 95.22 N")
    finally:
        open(rb, "wb").write(orig)

    # restore a clean scoreboard artifact after the mutant run
    run_sb()

    print()
    if fails:
        print("RED: %d failed" % len(fails))
        for f in fails:
            print("   - " + f)
        return 1
    print("GREEN: all round59 scoreboard assertions pass")
    return 0


if __name__ == "__main__":
    sys.exit(main())
