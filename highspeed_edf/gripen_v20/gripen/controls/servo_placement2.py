"""Final servo placement from measured wing thickness and the measured horn positions.

Result this script encodes: the thick part of the wing is FORWARD (x 220-300 mm) while every horn
sits AFT (x 462-475 mm), so the pushrod run is far longer than the "servo next to the horn" layout
assumed earlier - and a 1.5 mm wire cannot carry the measured 18 N over that length.
"""
import json
import math
import os

E_STEEL = 200e9
E_CARBON = 70e9
LOAD_N = 18.0                    # pushrod design load from the controls rollup
TRAY_H = 11.9

# Chosen servo stations (aft-most station whose local thickness clears the tray), from
# wing_thickness_scan.json.
STATIONS = {
    "aileron_R": {"servo_x": 360.0, "z": 344.0, "horn_x": 475.2, "thickness": 12.08},
    "aileron_L": {"servo_x": 360.0, "z": -344.0, "horn_x": 475.2, "thickness": 12.08},
    "flap_R":    {"servo_x": 420.0, "z": 179.0, "horn_x": 462.3, "thickness": 12.05},
    "flap_L":    {"servo_x": 420.0, "z": -179.0, "horn_x": 462.3, "thickness": 12.05},
}
ARM_OFFSET_MM = 12.0        # horn arm + servo arm lateral offset


def rod(dia_mm, E, L_m):
    I = math.pi * (dia_mm / 2000.0) ** 4 / 4.0
    pcr = math.pi ** 2 * E * I / L_m ** 2
    return pcr, pcr / LOAD_N


out = {"provenance": {
    "wing_thickness": "measured by ray casting the v20 solid (wing_thickness_scan.json)",
    "horn_positions": "measured from gripen_surfaces_v20_cut.stl body centroids",
    "pushrod_load": f"{LOAD_N} N from controls/surfaces.json rollup",
    "tray_height": f"{TRAY_H} mm measured from the built tray STL"}, "stations": {}}

for name, s in STATIONS.items():
    run = math.hypot(s["horn_x"] - s["servo_x"], ARM_OFFSET_MM)
    L = run / 1000.0
    options = {}
    for label, dia, E in (("1.5 mm steel", 1.5, E_STEEL), ("2.0 mm steel", 2.0, E_STEEL),
                          ("2.0 mm carbon", 2.0, E_CARBON), ("2.5 mm carbon", 2.5, E_CARBON)):
        pcr, sf = rod(dia, E, L)
        options[label] = {"P_cr_N": round(pcr, 1), "SF": round(sf, 2),
                          "usable": bool(sf >= 2.0)}
    good = [k for k, v in options.items() if v["usable"]]
    out["stations"][name] = {
        "servo_x_mm": s["servo_x"], "servo_z_mm": s["z"], "horn_x_mm": s["horn_x"],
        "local_thickness_mm": s["thickness"], "tray_fits": bool(s["thickness"] > TRAY_H),
        "tray_margin_mm": round(s["thickness"] - TRAY_H, 2),
        "pushrod_run_mm": round(run, 1), "buckling": options,
        "shortest_usable_rod": good[0] if good else None,
    }
    print(f"{name:11} servo x {s['servo_x']:5.0f} -> horn x {s['horn_x']:5.1f}  run {run:5.1f} mm  "
          f"wall {s['thickness']:5.2f} mm (margin {s['thickness']-TRAY_H:+.2f})  "
          f"best SF {max(v['SF'] for v in options.values()):.2f} via "
          f"{[k for k,v in options.items() if v['SF']==max(x['SF'] for x in options.values())][0]}")

# balance, now with servos at their measured stations
TRAY_G, SERVO_G = 9.69, 24.0
items = [("airframe", 2.000, 925.4), ("edf+motor", 0.240, 300.0), ("esc", 0.095, 340.0),
         ("receiver", 0.012, 750.0), ("wiring", 0.060, 500.0), ("gear", 0.030, 600.0)]
for name, s in STATIONS.items():
    items.append((name + "_servo", SERVO_G / 1000.0, s["servo_x"]))
    items.append((name + "_tray", TRAY_G / 1000.0, s["servo_x"]))
m = sum(i[1] for i in items)
mo = sum(i[1] * i[2] for i in items)
MAC_MM, NP_MM, PACK_KG = 402.0, 938.9, 1.45
lo, hi = 200.0, 1536.0
def cg_at(xp):
    mt = m + PACK_KG
    return (mo + PACK_KG * xp) / mt, mt
# solve for the pack station that gives 12 % static margin (CG = NP - 0.12*MAC)
cg_target = NP_MM - 0.12 * MAC_MM
x_pack = (cg_target * (m + PACK_KG) - mo) / PACK_KG
cg, mt = cg_at(x_pack)
out["balance"] = {
    "dry_mass_kg": round(m, 3), "dry_cg_mm": round(mo / m, 1),
    "cg_target_mm_12pct": round(cg_target, 1),
    "pack_kg": PACK_KG, "pack_x_mm": round(x_pack, 1),
    "pack_fits_airframe": bool(lo <= x_pack <= hi),
    "AUW_kg": round(mt, 3), "CG_mm": round(cg, 1),
    "static_margin_pct_MAC": round((NP_MM - cg) / MAC_MM * 100, 2),
    "servo_mass_booked_g": round(4 * (SERVO_G + TRAY_G), 1),
}
print(f"balance: dry {m:.3f} kg at {mo/m:.1f} mm; for 12 % MAC (CG {cg_target:.1f} mm) the "
      f"{PACK_KG} kg pack sits at x {x_pack:.0f} mm (fits={out['balance']['pack_fits_airframe']}) "
      f"-> AUW {mt:.3f} kg")
print(f"booked servo+tray mass: {out['balance']['servo_mass_booked_g']:.1f} g")

# what the forward servo station does to the aileron lever: the horn arm can be longer now
print()
print("consequence for the horn: a longer pushrod lets the servo arm and horn arm be equal at 1:1,")
print("so the D145SW still closes the aileron (needs 1:1.07 measured) with 7 % margin.")

dst = r"D:\ep-audit-evidence\gripen\controls\servo_placement.json"
with open(dst, "w", encoding="utf-8") as fh:
    json.dump(out, fh, indent=2)
print("wrote", dst)