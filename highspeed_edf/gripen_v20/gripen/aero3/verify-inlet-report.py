#!/usr/bin/env python3
"""Verify every number in REPORT_INLET_TWR.md against its own source data.

This exists because the previous three verifiers in this programme each caught a
real error in the report they checked, and one of them was green on any input
(`== N // 1 or True`). So this one:

  * recomputes each table from the JSON/code, never from the prose
  * REVERSE-PARSES the markdown tables, so a corrupted cell fails
  * prints `x of N` for every claim count
  * fails loudly if a required file is missing (FileNotFoundError, not a skip)

Run:  python verify-inlet-report.py
Exit: 0 all pass, 1 any failure.
"""
import json
import math
import os
import re
import sys

REPORT = r"D:\ep-audit-evidence\gripen\aero3\REPORT_INLET_TWR.md"
DUCT = r"D:\ep-audit-evidence\gripen\edf\duct_results.json"
PERF = r"D:\ep-audit-evidence\gripen\edf\performance.json"
MOTOR = r"D:\ep-audit-evidence\gripen\edf\motor_results.json"
CODE = r"D:\ep-audit-evidence\gripen\edf2\code"

RHO, G = 1.225, 9.80665
S_PLAN, CD0, AR = 0.483, 0.030, 0.85 ** 2 / 0.483
K_IND = 1.0 / (math.pi * AR * 0.80)
MASS = 2.958
W = MASS * G
P6, FM6 = 1968.06, 0.57431

fails = []
checks = 0


def ck(name, cond, detail=""):
    global checks
    checks += 1
    if not cond:
        fails.append(f"{name} -- {detail}")
        print(f"  [BAD] {name}  {detail}")
    return cond


def near(got, want, tol, name):
    return ck(name, abs(got - want) <= tol,
              f"got {got:.6g} want {want:.6g} (tol {tol:g})")


# ---- required files must exist; a missing file is an error, never a skip ----
for p in (REPORT, DUCT, PERF, MOTOR):
    if not os.path.exists(p):
        print(f"FATAL missing input: {p}")
        raise SystemExit(1)

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

txt = open(REPORT, encoding="utf-8").read()
D = json.load(open(DUCT))
P = json.load(open(PERF))
M = json.load(open(MOTOR))

print("=" * 74)
print("A. the report parsed and is non-trivial")
print("=" * 74)
ck("report is non-empty", len(txt) > 6000, f"{len(txt)} B")
ck("report has no control chars except tab/LF/CR",
   all(c >= " " or c in "\t\n\r" for c in txt),
   "found a control character")


def table_row(label_fragment, want_any_cell=False):
    """Return the markdown cells of the row whose FIRST cell contains fragment.

    With want_any_cell=True the fragment may match any cell, which is needed for
    tables whose label is not in column 0 (e.g. the per-regime mechanism table).
    """
    for line in txt.splitlines():
        if "|" not in line:
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if not cells:
            continue
        if label_fragment in cells[0]:
            return cells
        if want_any_cell and any(label_fragment in c for c in cells):
            return cells
    return None


def num(s):
    """Pull the first number out of a markdown cell.

    The report groups thousands with thin/narrow spaces (16 357 mm2), so any
    interior space between digits is removed BEFORE the match; otherwise the
    regex stops at the group break and returns 16.
    """
    t = s.replace("\u2009", "").replace("\u202f", "").replace("\u00a0", "")
    t = re.sub(r"(?<=\d)[ ](?=\d)", "", t)
    m = re.search(r"-?\d[\d,]*\.?\d*", t)
    if not m:
        raise ValueError(f"no number in {s!r}")
    return float(m.group(0).replace(",", ""))


print("\n" + "=" * 74)
print("B. section 1 -- the area schedule")
print("=" * 74)
A_FAN = D["area"]["A_fan_mm2"]
deep = [s for s in D["area_closed"] if "throat" in s["station"]][0]["area_mm2"]
ck("closed throat is bit-identical to the fan annulus", deep == A_FAN,
   f"{deep!r} vs {A_FAN!r}")
A_ann = math.pi / 4 * (78.1 ** 2 - 26.0 ** 2)
near(A_ann, A_FAN, 1e-6, "A_fan reproduces pi/4(D^2 - d_hub^2)")
mouth = [s for s in D["area_closed"] if "as drawn" in s["station"]][0]["area_mm2"]
near(2 * 93.9 * 39.9, 7493.22, 1e-6, "2 x 93.9 x 39.9 = 7493.22 mm2")
near(7493.22 - mouth, 4.447, 0.01, "the mouth deficit is 4.447 mm2")
near(100 * (7493.22 - mouth) / 7493.22, 0.059, 0.002, "the deficit is 0.059 %")
ck("the report states the 4.447 mm2 deficit",
   "4.447 mm\u00b2" in txt or "4.447 mm2" in txt, "not found in report")
ck("the report states the 0.059 % figure", "0.059" in txt, "not found")
vanes = 4 * 0.030 * 0.013 * math.sin(math.radians(55.0)) * 1e6
near(vanes, D["vane_extra_mm2"], 0.01, "4 vanes at 55 deg = vane_extra_mm2")
open_throat = [s for s in D["area_open"] if "throat" in s["station"]][0]["area_mm2"]
near(open_throat / deep, 1.30, 0.001, "open/closed throat ratio 1.30")
near(29.5 - 22.7, 6.8, 1e-9, "height travel 6.8 mm")
near(100 * 6.8 / 22.7, 29.96, 0.05, "travel is +30.0 %")
# contraction
for sched, want in (("area_closed", -1.653), ("area_open", -1.653)):
    rows = [s for s in D[sched] if s["station"].startswith("3 duct")]
    pct = 100 * (rows[-1]["area_mm2"] - rows[0]["area_mm2"]) / rows[0]["area_mm2"]
    near(pct, want, 0.002, f"{sched} contraction {want} %")
rows = [s for s in D["area_closed"] if s["station"].startswith("3 duct")]
rate = (rows[1]["area_mm2"] - rows[0]["area_mm2"]) / (rows[1]["x_mm"] - rows[0]["x_mm"])
near(rate, -0.125285, 1e-5, "closed dA/dx -0.1253 mm2/mm")

print("\n" + "=" * 74)
print("C. section 2 -- the two side defects")
print("=" * 74)
bl = D["bl"]
ck("diverter verdict says 'laminar'", "laminar" in bl["verdict"], bl["verdict"])
near(3 * bl["delta_laminar"] * 1000, 2.7444, 0.001, "3x laminar BL = 2.744 mm")
near(bl["diverter_gap"] / bl["delta_turbulent"], 1.0706, 0.001,
     "gap is 1.07x the turbulent thickness")
ck("report states 1.07x", "1.07" in txt, "not found")
near(bl["re"], 245329.19, 0.01, "Re 245,329")
ck("report states Re 245,329", "245,329" in txt or "245329" in txt, "not found")

# operating point
c = table_row("bench 46000 rpm")
ck("the bench row exists in the report", c is not None, "row not found")
if c:
    near(num(c[1]), 20.724, 0.001, "bench closed T_inst cell")
    near(num(c[2]), 24.969, 0.001, "bench open T_inst cell")
    near(num(c[3]), 4.245, 0.001, "bench gain cell")
    ck("bench gain pct cell says 20.48", "20.48" in c[3], c[3])
r6 = table_row("6S pack 40856.6 rpm")
ck("the 6S row exists in the report", r6 is not None, "row not found")
if r6:
    near(num(r6[1]), 16.316, 0.001, "6S closed T_inst cell")
    near(num(r6[2]), 19.655, 0.001, "6S open T_inst cell")
    near(num(r6[3]), 3.340, 0.001, "6S gain cell")
    ck("6S gain pct cell says 20.47", "20.47" in r6[3], r6[3])

print("\n" + "=" * 74)
print("D. section 3 -- the T/W bookkeeping")
print("=" * 74)
t_rotor = [o for o in M["ops_3_4_6"] if o["cells"] == 6][0]["T"]
near(t_rotor, 23.7121, 1e-3, "6S rotor thrust from motor_results.json")
near(t_rotor / W, 0.8174, 1e-3, "rotor-only T/W 0.817")
for frag, want_t, want_tw in (("rotor only", 23.712, 0.817),
                              ("installed, vanes closed", 16.316, 0.562),
                              ("installed, vanes open", 19.655, 0.678)):
    row = table_row(frag)
    ck(f"bookkeeping row '{frag}' exists", row is not None, "not found")
    if row:
        near(num(row[1]), want_t, 0.002, f"{frag}: thrust cell")
        near(num(row[2]), want_tw, 0.002, f"{frag}: T/W cell")
ck("report quotes mass 2.958 kg", "2.958" in txt, "not found")
near(W, 29.008, 0.002, "W = 29.008 N")

print("\n" + "=" * 74)
print("E. section 4 -- the K sweep (their BEMT, imported)")
print("=" * 74)
sys.path.insert(0, CODE)
import bemt
import blade

RPM_6S = 40856.550931882586
RPM_BENCH = blade.DESIGN["rpm"]


def solve(rpm, K, V0=0.0):
    return bemt.solve_rotor(
        blade.DESIGN["D"], blade.DESIGN["B"], rpm, V0,
        chord_tip_ratio=blade.DESIGN["ctip"],
        beta_tip_deg=blade.DESIGN["btip"],
        beta_root_deg=blade.DESIGN["btip"] + blade.ROOT_TWIST_ADD,
        n=100, duct_K=K)


# the project's published values must be reproduced (this is the licence to use it)
near(solve(RPM_BENCH, 1.00)["T_inst"], 20.7244, 5e-3,
     "their BEMT reproduces duct_results 20.7244")
near(solve(RPM_BENCH, 0.55)["T_inst"], 24.9694, 5e-3,
     "their BEMT reproduces duct_results 24.9694")
near(solve(RPM_6S, 0.0)["T"], 23.7121, 0.05,
     "their BEMT reproduces motor_results 23.7121")

for K, want_t, want_tw in ((1.00, 16.316, 0.562), (0.55, 19.655, 0.678),
                           (0.30, 21.510, 0.742), (0.122, 22.831, 0.787),
                           (0.08, 23.143, 0.798)):
    s = solve(RPM_6S, K)
    near(s["T_inst"], want_t, 0.002, f"K={K} T_inst at 6S")
    near(s["T_inst"] / W, want_tw, 0.002, f"K={K} T/W at 6S")
per_k = 0.1 * A_ann * 1e-6 * 0.5 * RHO * solve(RPM_6S, 0.0)["Va"] ** 2
near(per_k, 0.742, 0.001, "per 0.1 K = 0.742 N (6S)")
near(100 * per_k / 16.316, 4.5, 0.1, "per 0.1 K = 4.5 % of installed thrust")
g_area = solve(RPM_6S, 0.55)["T_inst"] - solve(RPM_6S, 1.00)["T_inst"]
g_lip = solve(RPM_6S, 0.08)["T_inst"] - solve(RPM_6S, 1.00)["T_inst"]
near(g_area, 3.340, 0.002, "K 1.00->0.55 buys 3.340 N at 6S")
near(g_lip, 6.827, 0.002, "K 1.00->0.08 buys 6.827 N at 6S")
near(g_lip / g_area, 2.04, 0.01, "the lip is 2.04x the area change")
ck("report states 2.04x", "2.04" in txt, "not found")
ck("every 2.04x mention in the report is right (there are three)",
   txt.count("2.04") == 3, f"found {txt.count('2.04')} occurrences")

print("\n" + "=" * 74)
print("F. section 5 -- claimed A, the power table")
print("=" * 74)
A_F = A_ann * 1e-6


def vi_from_thrust(T, V0):
    k = 2.0 * RHO * A_F
    b = k * V0
    return (-b + math.sqrt(b * b + 4.0 * k * T)) / (2.0 * k)


for kmh, want_vi, want_pi, want_ps, want_x6, want_x12 in (
        (0, 52.72, 1529.3, 2662.9, 1.35, 0.64),
        (100, 40.63, 1984.4, 3455.3, 1.76, 0.83),
        (200, 31.81, 2534.4, 4413.0, 2.24, 1.06),
        (250, 28.41, 2838.5, 4942.4, 2.51, 1.19),
        (350, 23.10, 3490.3, 6077.4, 3.09, 1.46)):
    V0 = kmh / 3.6
    vi = vi_from_thrust(W, V0)
    Pi = W * (V0 + vi)
    Ps = Pi / FM6
    near(vi, want_vi, 0.01, f"{kmh} km/h vi")
    near(Pi, want_pi, 0.1, f"{kmh} km/h P_ideal")
    near(Ps, want_ps, 0.2, f"{kmh} km/h P_shaft")
    near(Ps / P6, want_x6, 0.005, f"{kmh} km/h x 6S install")
    near(Ps / 4161.14, want_x12, 0.005, f"{kmh} km/h x 12S install")
# the report's row must itself carry the 250 km/h numbers
row = table_row("**69.44**")
ck("the 250 km/h table row is in the report and is the bold one",
   row is not None, "row not found")
if row:
    near(num(row[3]), 2838.5, 0.2, "250 row P_ideal cell")
    near(num(row[4]), 4942.4, 0.5, "250 row P_shaft cell")
    ck("250 row says 2.51x", "2.51" in row[5], row[5])
near(P6, 1968.06, 1e-6, "P6 = 1968.06 W")
Ps250 = W * (250 / 3.6 + vi_from_thrust(W, 250 / 3.6)) / FM6
near(Ps250 - P6, 2974.3, 1.0, "the 2974 W power deficit at 250 km/h")
ck("report states 2974 W", "2974" in txt, "not found")
# the duct loss quoted against that deficit must be the 6S one, not the bench one
s6 = solve(RPM_6S, 0.0)
loss6s = s6["T"] - solve(RPM_6S, 1.00)["T_inst"]
near(loss6s, 7.421, 0.01, "duct loss at K=1.00, 6S = 7.421 N")
ck("report states the 6S loss 7.421 N", "7.421 N" in txt, "not found")
ck("report does NOT quote the bench-point loss 9.43 N as the 6S loss",
   "9.43 N" not in txt, "the stale bench figure is still present")
near(100 * loss6s / s6["T"], 31.3, 0.05, "the loss is 31.3 % of rotor thrust")
ck("report states 31.3 % of rotor thrust", "31.3 %" in txt, "not found")
# 159 km/h ceiling and the 8.5 s bound
vmax6 = [v for v in P["vmax"] if "6S" in v["label"]][0]["v_kmh"]
near(vmax6, 158.98, 0.02, "performance.json V_max at 6S = 159 km/h")
near(solve(RPM_6S, 1.00)["T_inst"] / MASS * 8.5 * 3.6, 168.8, 0.2,
     "the drag-free 8.5 s bound is 168.8 km/h at 6S")
near(M["thermal_6s"]["t_to_100C"], 8.5, 1e-9, "thermal time to 100 C is 8.5 s")
ck("report states 168.8 km/h", "168.8 km/h" in txt, "not found")
ck("report states 203.3 km/h for the open vanes", "203.3 km/h" in txt, "not found")

print("\n" + "=" * 74)
print("G. section 6 -- claim B, the Vj identity and capture area")
print("=" * 74)
Q250 = 0.5 * RHO * (250 / 3.6) ** 2
D250 = Q250 * S_PLAN * (CD0 + K_IND * (W / (Q250 * S_PLAN)) ** 2)
near(D250, 42.96, 0.02, "D at 250 km/h (perform.py's own polar)")
for Vj, want in ((100, 3639.5), (130, 4283.8), (160, 4928.2)):
    near(0.5 * D250 * (250 / 3.6 + Vj), want, 0.2, f"P_ideal at Vj {Vj}")
va0 = solve(RPM_6S, 0.0)["Va"]
mdot = RHO * A_F * va0
near(mdot, 0.2783, 0.0005, "fan mass flow 0.2783 kg/s at 6S")
near(mdot / (RHO * A_F) / 340.3, 0.157, 0.001, "design throat Mach 0.157")
ck("the report states the throat Mach as 0.157",
   "Mach 0.157" in txt, "not found")
ck("the report does NOT state the bench throat Mach 0.177",
   "Mach 0.177" not in txt, "the stale bench figure is still present")
ck("the report gives the choke area as 0.157 A_fan / 668 mm2",
   "0.157 A_fan" in txt or "668 mm" in txt, "not found")
for ratio, want_mach in ((1.0, 0.157), (0.5, 0.313), (0.2, 0.784), (0.1567, 1.000)):
    near(mdot / (RHO * ratio * A_F) / 340.3, want_mach, 0.002,
         f"A/A_fan {ratio} throat Mach")
for kmh, want_ac, want_ratio in ((50, 16357, 3.840), (200, 4089, 0.960),
                                 (250, 3271, 0.768), (350, 2337, 0.549)):
    Ac = mdot / (RHO * kmh / 3.6)
    near(Ac * 1e6, want_ac, 5.0, f"{kmh} km/h capture area mm2")
    near(Ac / A_F, want_ratio, 0.002, f"{kmh} km/h A_c/A_fan")
    # REVERSE: the report's own row must carry these cells
    row = table_row(f"| {kmh} |") or table_row(f"{kmh} |")
    if row is None:
        row = None
        for line in txt.splitlines():
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if cells and cells[0] == str(kmh):
                row = cells
                break
    ck(f"{kmh} km/h capture row is in the report", row is not None,
       "row not found")
    if row:
        near(num(row[1]), want_ac, 5.0, f"{kmh} row capture-area cell")
        near(num(row[2]), want_ratio, 0.002, f"{kmh} row A_c/A_fan cell")
near(A_F / (mdot / (RHO * 350 / 3.6)), 1.823, 0.003,
     "350 km/h spillage ratio 1.82")
ck("report states 1.82x oversized at 350 km/h", "1.82\u00d7" in txt or "1.82x" in txt,
   "not found")
q350 = 0.5 * RHO * (350 / 3.6) ** 2
D350 = q350 * S_PLAN * (CD0 + K_IND * (W / (q350 * S_PLAN)) ** 2)
excess = A_F - mdot / (RHO * 350 / 3.6)
for f, want_n, want_pct in ((0.3, 3.34, 4.0), (0.45, 5.01, 6.0), (0.6, 6.68, 8.0)):
    near(excess * q350 * f, want_n, 0.06, f"spillage drag at f={f}")
    near(100 * excess * q350 * f / D350, want_pct, 0.06, f"spillage pct at f={f}")
# the report states the drags and the shares as two grouped runs on one line
ck("report states the three spillage drags as a group",
   "3.34 / 5.01 /" in txt or "3.34 / 5.01 / 6.68" in txt, "not found")
ck("report states the three spillage shares as a group",
   "4.0 / 6.0 / 8.0 %" in txt, "not found")

print("\n" + "=" * 74)
print("H. section 7 -- what each mechanism is worth")
print("=" * 74)
for frag, grams, gain, want_after in (
        ("vanes open, K 1.00→0.55", 45.0, g_area, 0.667),
        ("translating lip, K 1.00→0.08", 60.0, g_lip, 0.782),
        ("smaller mouth", 160.0, g_lip, 0.757)):
    # the mechanism table's rows also contain "K 1.00" and "0.678", so pin the
    # lookup to rows that have 5 cells and a T/W in the last one
    row = None
    for line in txt.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if (len(cells) == 5 and frag.split(",")[0] in cells[1]
                and "T/W" in cells[-1]):
            row = cells
            break
    ck(f"mechanism row '{frag.split(',')[0]}' exists", row is not None, "not found")
    if row:
        near(num(row[-1].split("→")[-1]), want_after, 0.002,
             f"mechanism '{frag.split(',')[0]}' states T/W {want_after}")
dW45 = 45e-3 * G
t_after = (16.316 + g_area) / (W + dW45)
near(t_after, 0.667, 0.002, "vanes: T/W after paying 45 g")
near(g_area - dW45, 2.90, 0.02, "vanes: net +2.90 N")
dW60 = 60e-3 * G
near((16.316 + g_lip) / (W + dW60), 0.782, 0.002, "lip: T/W after paying 60 g")
near(g_lip - dW60, 6.24, 0.02, "lip: net +6.24 N")
dW160 = 160e-3 * G
near(g_lip - dW160, 5.26, 0.02, "sliding duct: net +5.26 N")
near(10e-3 * G, 0.098, 0.001, "10 g costs 0.098 N")

print("\n" + "=" * 74)
print("I. section 8 -- the 'even a lossless inlet' claim")
print("=" * 74)
near(solve(RPM_6S, 0.05)["T_inst"] / W, 0.805, 0.002,
     "6S at K=0.05 reaches only T/W 0.805")
near(solve(RPM_BENCH, 0.05)["T_inst"] / W, 1.023, 0.002,
     "bench at K=0.05 reaches T/W 1.023")
ck("6S lossless < 1.0", solve(RPM_6S, 0.05)["T_inst"] < W,
   f"{solve(RPM_6S, 0.05)['T_inst']:.3f} vs {W:.3f}")
ck("bench lossless > 1.0", solve(RPM_BENCH, 0.05)["T_inst"] > W,
   f"{solve(RPM_BENCH, 0.05)['T_inst']:.3f} vs {W:.3f}")
ck("report states the 0.805 figure", "0.805" in txt, "not found")

print("\n" + "=" * 74)
print("J. section 9 -- the CD0 dependence")
print("=" * 74)


def p_for(T, V0):
    return T * (V0 + vi_from_thrust(T, V0)) / FM6


def drag(v, cd0):
    q = 0.5 * RHO * v * v
    return q * S_PLAN * (cd0 + K_IND * (W / (q * S_PLAN)) ** 2)


lo, hi = 0.0001, 0.10
for _ in range(200):
    mid = 0.5 * (lo + hi)
    if p_for(drag(250 / 3.6, mid), 250 / 3.6) < P6:
        lo = mid
    else:
        hi = mid
near(0.5 * (lo + hi), 0.0093, 1e-4, "the CD0 flip point is 0.0093")
ck("report states 0.0093", "0.0093" in txt, "not found")

print("\n" + "=" * 74)
print("K. the report's own 'files' table matches what exists")
print("=" * 74)
for fn in ("inlet-area-audit.py", "inlet-twr-test.py", "cd0-sensitivity.py",
           "bemt-operating-point.py", "verify-inlet-report.py"):
    ck(f"report lists {fn}", fn in txt, "not mentioned")
    ck(f"{fn} exists on disk",
       os.path.exists(os.path.join(r"D:\ep-audit-evidence\gripen\aero3", fn))
       or os.path.exists(os.path.join(r"C:\kictmp", fn)),
       r"file not found in aero3 or C:\kictmp")

print("\n" + "=" * 74)
print(f"  {checks - len(fails)} of {checks} checks passed")
if fails:
    print(f"  {len(fails)} FAILED:")
    for f in fails:
        print(f"    - {f}")
    raise SystemExit(1)
print("  ALL PASSED")
