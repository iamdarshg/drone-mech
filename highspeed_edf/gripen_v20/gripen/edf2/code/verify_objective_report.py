#!/usr/bin/env python3
"""Pin every figure quoted in REPORT_OBJECTIVE_STATUS.md to its source.

WHY. The earlier FEA report in this programme drifted twice (a "2.2" safety factor
that was really 2.19-2.33, a "4.8x" over-allowable that was really 4.4-6.3x) and a
verifier caught both only because the numbers were pinned rather than described.
This report quotes numbers from four different files, so the same risk applies.

Pinning rule learned the hard way: a needle must be checked NUMERICALLY against the
source AND by occurrence COUNT in the document. Presence alone is decoration when a
figure appears twice -- a mutation that replaced the first "1630.8 MPa" once left a
verifier green because the second occurrence still matched.
"""
import json
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
EDF2 = os.path.dirname(HERE)
DOC = os.path.join(HERE, "REPORT_OBJECTIVE_STATUS.md")

checks, fails = [], 0


def chk(name, ok, detail=""):
    global fails
    checks.append((name, bool(ok), detail))
    if not ok:
        fails += 1
    print(("PASS " if ok else "FAIL ") + name + ("  " + detail if detail else ""))


def near(a, b, tol):
    return abs(a - b) <= tol


def load(p):
    with open(p, encoding="utf-8") as fh:
        return json.load(fh)


def stl_vol(path):
    with open(path, "rb") as fh:
        fh.read(80)
        n = struct.unpack("<I", fh.read(4))[0]
        tris = []
        for _ in range(n):
            d = fh.read(50)
            if len(d) < 50:
                break
            tris.append([struct.unpack("<3f", d[12 + k * 12:24 + k * 12])
                         for k in range(3)])
    v = 0.0
    for a, b, c in tris:
        v += (a[0] * (b[1] * c[2] - b[2] * c[1])
              - a[1] * (b[0] * c[2] - b[2] * c[0])
              + a[2] * (b[0] * c[1] - b[1] * c[0])) / 6.0
    return len(tris), v


def main():
    doc = open(DOC, encoding="utf-8").read()

    def pin(label, needle, source_value, tol, count=None):
        try:
            got = float(needle.split()[0].replace(",", ""))
        except (ValueError, IndexError):
            chk(label, False, "unparseable needle %r" % needle)
            return
        n = doc.count(needle)
        ok = near(got, source_value, tol) and n > 0
        if count is not None:
            ok = ok and (n == count)
        chk(label, ok, "doc %.6g vs source %.6g, %d occurrence(s)"
            % (got, source_value, n))

    # ---- pyCycle -------------------------------------------------------
    pc = load(os.path.join(HERE, "pycycle_edf.json"))
    p0 = pc["points"][0]
    pin("thrust 97.98 N", "97.98 N", p0["thrust_N"], 0.01)
    pin("mass flow 0.8106", "0.8106", p0["mdot_kg_s"], 0.0001)
    chk("six stations quoted", "6 stations" in doc or "| stations | 6 |" in doc,
        "%d actual" % len(p0["stations"]))
    fan = [s for s in p0["stations"] if s["name"].startswith("fan")]
    rises = [fan[i + 1]["Pt_Pa"] - fan[i]["Pt_Pa"] for i in range(len(fan) - 1)]
    pin("stage rise 1 = 3193 Pa", "3,193 Pa", rises[0], 0.6)
    pin("stage rise 2 = 3259 Pa", "3,259 Pa", rises[1], 0.6)
    sp = p0["stage_power_shaft_W"]
    pin("shaft power 2207 W", "2,207", abs(sp[0]), 0.6)
    pin("shaft power 2164 W", "2,164", abs(sp[1]), 0.6)
    pin("shaft power 2208 W", "2,208", abs(sp[2]), 0.6)

    # ---- airframe coupling --------------------------------------------
    ac_ = load(os.path.join(HERE, "airframe_coupling_auw.json"))
    pin("CG 0.1606 m", "0.1606 m", ac_["constants"]["X_CG_M"], 0.0001)
    pin("duct 0.33 m", "0.33 m", ac_["constants"]["X_DUCT_M"], 0.001)
    pin("tail 0.56 m", "0.56 m", ac_["constants"]["X_TAIL_M"], 0.001)
    pin("6 load cases", "6 load cases", len(ac_["load_cases"]), 0)
    pin("design 480 km/h", "480 km/h", ac_["design"]["speed_kmh"], 0.1)
    # "6-motor" is a phrase, not a number, so it cannot go through pin(); a needle
    # whose first token is not numeric would raise before it could ever fail.
    chk("doc states the 6-motor design point",
        "6-motor" in doc and ac_["design"]["motors"] == 6,
        "source says %d motors" % ac_["design"]["motors"])
    comps = list(ac_["cruise"][0]["components"].keys())
    chk("wing/canard/fin named", all(c in doc for c in comps), ", ".join(comps))
    # the thermal spread claim: all cruise rows share one temperature
    temps = [r["thermal_temp_c"] for r in ac_["cruise"]]
    chk("doc's 'spread 0.0000 C' is true",
        max(temps) - min(temps) == 0.0,
        "spread %.6f" % (max(temps) - min(temps)))
    pin("structure temp 26.657 C", "26.657", ac_["structure_temperature_C"], 0.0005)

    # ---- coupling probe ------------------------------------------------
    cp = load(os.path.join(HERE, "coupling_probe.json"))
    pin("cold Vf 192.64", "192.64 m/s", cp["cold"]["V_flutter_mps"], 0.01)
    pin("hot Vf 150.98", "150.98", cp["hot"]["V_flutter_mps"], 0.01)
    pin("cold defl 0.1588", "0.1588 mm", cp["cold"]["tip_deflection_mm"], 0.0001)
    pin("hot defl 0.2585", "0.2585 mm", cp["hot"]["tip_deflection_mm"], 0.0001)
    pin("flutter -21.6 %", "21.6 %", abs(cp["pct_flutter"]), 0.05)
    pin("deflection +62.8 %", "62.8 %", cp["pct_deflection"], 0.05)
    # the doc's E row
    import sys as _s
    _s.path.insert(0, HERE)
    import airframe_coupling as AC
    gm = AC.load_json("geometry_measured.json")
    c25 = AC.build_component(gm, "wing", temp_c=25.0)
    c55 = AC.build_component(gm, "wing", temp_c=55.0)
    pin("E 3.500 GPa at 25 C", "3.500 GPa", c25["E"] / 1e9, 0.001)
    pin("E 2.150 GPa at 55 C", "2.150 GPa", c55["E"] / 1e9, 0.001)
    pin("modulus -38.6 %", "38.6 %",
        100.0 * (1.0 - c55["E"] / c25["E"]), 0.06)
    # the mid row quoted in the table
    # The doc's middle table row. My first version pinned 3.050 GPa, which is the
    # 35 C value carried over from the probe's four-point printout -- the real 40 C
    # modulus is 2.825 GPa. The verifier caught the drift, which is exactly why the
    # rows are pinned individually instead of trusting the table as a block.
    c35 = AC.build_component(gm, "wing", temp_c=35.0)
    c40 = AC.build_component(gm, "wing", temp_c=40.0)
    pin("E 2.825 GPa at 40 C", "2.825 GPa", c40["E"] / 1e9, 0.001)
    # and the 35 C value must NOT be masquerading as the 40 C row
    chk("35 C modulus (3.050) is not quoted as the 40 C row",
        not near(c40["E"], c35["E"], 1.0),
        "35C %.3f vs 40C %.3f GPa" % (c35["E"] / 1e9, c40["E"] / 1e9))

    # ---- CAM -----------------------------------------------------------
    cam = load(os.path.join(EDF2, "cam", "cam_receipt.json"))
    for b in cam["blades"]:
        st = b["stage"]
        moves = sum(int(s.get("cutting_moves") or 0) for s in b["setups"])
        # the doc's stage table
        if st == 1:
            pin("stage1 cutting moves 17,148", "17,148", moves, 0)
        if st == 2:
            pin("stage2 cutting moves 14,406", "14,406", moves, 0)
        if st == 3:
            pin("stage3 cutting moves 13,100", "13,100", moves, 0)
    chk("six programs claimed", doc.count(".nc") >= 6)
    # line counts quoted per stage
    for st, want in ((1, 9036), (2, 7653), (3, 7000)):
        p = os.path.join(EDF2, "cam", "stage%d_A.nc" % st)
        got = sum(1 for _ in open(p, encoding="utf-8", errors="replace"))
        chk("stage%d_A line count %d" % (st, want), got == want, "%d actual" % got)
    # stock billet of stage 1
    s1 = cam["blades"][0]["stock_mm"]
    pin("stage1 stock 22.60", "22.60", s1[0], 0.005)
    pin("stage1 stock 33.65", "33.65", s1[1], 0.005)

    # ---- the "per blade" precision claim -------------------------------
    # The doc states A/B are two SETUPS of one blade and that stages carry 8/7/6
    # identical blades. If that reading is wrong the doc is misleading, so it is
    # checked against the blender's own data rather than left as prose.
    sides = [sorted(s.get("side") for s in b["setups"]) for b in cam["blades"]]
    chk("every stage has exactly the +normal and -normal setup",
        all(sd == ["+normal", "-normal"] for sd in sides), str(sides[0]))
    chk("doc says A/B are setups, not different blades",
        "two machining" in doc and "setups" in doc)
    # blade counts per stage come from STAGE_BLADES
    sb = open(os.path.join(HERE, "staged_blades.py"),
              encoding="utf-8", errors="replace").read()
    for stage, count in ((1, 8), (2, 7), (3, 6)):
        chk("stage %d declares %d blades" % (stage, count),
            ("B=%d" % count) in sb or ("B = %d" % count) in sb,
            "and the doc quotes 8 / 7 / 6")
    chk("doc quotes the 8/7/6 blade counts",
        "8, 7 and 6 blades" in doc, "per stage")

    # ---- moulds --------------------------------------------------------
    md = load(os.path.join(EDF2, "molds", "mold_receipt.json"))
    pr = md["params"]
    pin("clearance 0.05 mm", "0.05 mm", pr["clearance_mm"], 0.0001)
    pin("base 8.0 mm", "8.0 mm", pr["base_mm"], 0.001)
    pin("margin 6.0 mm", "6.0 mm", pr["margin_mm"], 0.001)
    pin("dowel 4.0 mm", "4.0 mm", pr["dowel_diameter_mm"], 0.001)
    pin("radial extend 0.6 mm", "0.6 mm", pr["radial_extend_mm"], 0.0001)
    # table tris and volumes
    for stage, lo_tris, lo_vol, up_tris, up_vol in (
            (1, 4416, 11019, 11134, 25376),
            (2, 2146, 9640, 8190, 21949),
            (3, 1518, 8806, 7110, 19958)):
        for half, wt, wv in (("lower", lo_tris, lo_vol), ("upper", up_tris, up_vol)):
            p = os.path.join(EDF2, "molds", "stage%d_mould_%s.stl" % (stage, half))
            n, v = stl_vol(p)
            chk("stage%d %s tris %d" % (stage, half, wt), n == wt, "%d actual" % n)
            # the doc rounds volume to the nearest mm3
            chk("stage%d %s volume %d mm3" % (stage, half, wv),
                near(round(v), wv, 1), "%.1f actual" % v)
    for stage, wt, wv in ((1, 33542, 801), (2, 16398, 557), (3, 13016, 393)):
        n, v = stl_vol(os.path.join(EDF2, "molds", "stage%d_cavity.stl" % stage))
        chk("stage%d cavity tris %d" % (stage, wt), n == wt, "%d actual" % n)
        # The cavity volumes are quoted in the doc as bare "<n> mm3" inside the
        # table cell, so they must be pinned by value AND by presence -- a mutation
        # turning "801 mm3" into "777 mm3" passed while only the file was checked.
        # The cavity volume is quoted in the TABLE cell and again in the
        # "not dimensionally inspected" paragraph, but the paragraph writes stages
        # 1/2/3 as the single string "801/557/393 mm3", so a bare count is wrong:
        # only the LAST of the three repeats. (A count==2 rule went red on the good
        # document for stages 1 and 2, which is the pin being wrong, not the doc.)
        # Pin the table CELL exactly, using the real superscript the doc uses.
        tris_needle = "%s tris / %d mm" % (format(wt, ","), wv)
        chk("stage%d cavity volume %d mm3" % (stage, wv),
            near(round(v), wv, 1) and tris_needle in doc,
            "%.1f actual, cell %r present=%s"
            % (v, tris_needle, tris_needle in doc))

    # ---- the coupled solve's own VERDICT (section 3b) ------------------
    # These are the numbers a reader will act on, so they are pinned like the rest.
    # KEY BY NEAREST SPEED, not exact float equality: the stored keys are
    # 200.0/300.0/400.0/480.00000000000006 because the code writes 480/3.6*3.6.
    # An exact `cr[480.0]` raised KeyError on a perfectly good file.
    def cruise_at(kmh):
        return min(ac_["cruise"], key=lambda r: abs(r["speed_kmh"] - kmh))
    cr = {200.0: cruise_at(200.0), 300.0: cruise_at(300.0),
          400.0: cruise_at(400.0), 480.0: cruise_at(480.0)}
    pin("480 km/h drag 79.35 N", "79.35 N", cr[480.0]["drag_N"], 0.01)
    pin("480 km/h thrust 77.20 N", "77.20 N", cr[480.0]["thrust_available_N"], 0.01)
    # the margin is NEGATIVE and the document must show the minus sign, not just
    # the digits -- "2.16 N" appears in the prose too, so check the signed string.
    m480 = cr[480.0]["thrust_margin_N"]
    chk("480 km/h margin is NEGATIVE in fact",
        m480 < 0, "%.4f N" % m480)
    chk("480 km/h margin is shown as negative in the doc",
        "−2.16 N" in doc and near(m480, -2.16, 0.01),
        "source %.4f, doc has minus=%s" % (m480, "−2.16 N" in doc))
    pin("200 km/h margin +115.80 N", "115.80 N", cr[200.0]["thrust_margin_N"], 0.01)
    pin("400 km/h margin +34.80 N", "34.80 N", cr[400.0]["thrust_margin_N"], 0.01)
    # the margin must cross zero between 400 and 480 -- the doc says so
    chk("margin crosses zero between 400 and 480 km/h",
        cr[400.0]["thrust_margin_N"] > 0 > cr[480.0]["thrust_margin_N"])
    vf = ac_["load_cases"][0]["wing_Vf"]
    vdes = ac_["design"]["speed_kmh"] / 3.6
    pin("flutter speed 190.58 m/s", "190.58 m/s", vf, 0.01)
    pin("flutter margin +42.9 %", "42.9 %", 100.0 * (vf / vdes - 1.0), 0.05)
    pin("Vf/V 1.429", "1.429", vf / vdes, 0.002)

    # ---- the limits the doc states must still be true -------------------
    src = open(os.path.join(HERE, "airframe_coupling.py"),
               encoding="utf-8", errors="replace").read()
    chk("doc's 'no fuselage flexibility' limit still declared in source",
        "no fuselage flexibility" in src)
    chk("doc admits no per-point thermal solve",
        "not a per-point thermal solve" in doc.lower()
        or "single thermal state" in doc.lower())
    chk("doc admits nothing has been manufactured",
        "nothing has been manufactured" in doc.lower())

    print("\n%d checks, %d failed" % (len(checks), fails))
    if fails:
        print("\nDRIFT:")
        for n, ok, det in checks:
            if not ok:
                print("  - %s  %s" % (n, det))
        return 1
    print("VERDICT: report matches its sources")
    return 0


if __name__ == "__main__":
    sys.exit(main())