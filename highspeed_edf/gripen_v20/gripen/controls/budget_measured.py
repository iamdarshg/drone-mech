"""Corrected power/endurance budget using measured constants.

Supersedes controls/power_budget.json, which used Cd0 = 0.03 (measured 0.02060 by wetted-area
build-up), eta = 0.55 (calibrated 0.582 against a measured 43.15 N bench point), a 27.2 N static
thrust figure and a 3.013 kg AUW. Provenance per number is noted inline: [measured],
[calibrated], [assumed].

Outputs power_budget_corrected.json next to this script.
"""
import json
import math
import os

RHO = 1.225
G = 9.80665
S_REF = 0.352478          # [measured] wings+canards planform, 0.34846 to -1.14 %
CD0 = 0.02060             # [measured] wetted-area build-up + 10 % allowance (0.01873 raw)
K_IND = 0.155308          # [assumed] from REPORT_AERO2_V10, unchanged
ETA_FAN = 0.582           # [calibrated] static bench 45,180 rpm / 43.15 N at 2,700 W shaft
ETA_MOTOR = 0.90          # [assumed] outrunner at design point
A_DISC = math.pi * (0.0922 ** 2) / 4   # [measured] 92.2 mm fan, from the rotor geometry

AUW_KG = 2.855            # [measured+assumed] airframe 2.000 + components with 4 x 24 g servos
PACK_KG = 0.405           # [assumed] allocation in the old budget, kept for comparison
PACK_WHKG = 200.0         # [assumed] Li-ion 21700 class

def drag(V, m=AUW_KG):
    q = 0.5 * RHO * V * V
    W = m * G
    cl = W / (q * S_REF)
    return q * S_REF * (CD0 + K_IND * cl * cl), cl

def thrust_at_speed(P_shaft):
    """Momentum theory with a fan loss: solve T = rho*A*Ve*(Ve - V0) and T = 2*eta*P/(V0+Ve)."""
    def solve(V0):
        lo, hi = V0 + 1.0, 400.0
        for _ in range(200):
            Ve = 0.5 * (lo + hi)
            T_mom = RHO * A_DISC * Ve * (Ve - V0)
            T_pow = 2.0 * ETA_FAN * P_shaft / (V0 + Ve)
            if T_mom < T_pow:
                lo = Ve
            else:
                hi = Ve
        Ve = 0.5 * (lo + hi)
        return RHO * A_DISC * Ve * (Ve - V0), Ve
    return solve

def v_max(P_shaft, m=AUW_KG):
    f = thrust_at_speed(P_shaft)
    lo, hi = 1.0, 260.0
    for _ in range(120):
        V = 0.5 * (lo + hi)
        d, _ = drag(V, m)
        t, _ = f(V)
        if t > d:
            lo = V
        else:
            hi = V
    return 0.5 * (lo + hi)

out = {"provenance": {
    "Cd0": "measured: wetted-area build-up 0.01873, +10 % allowance = 0.02060",
    "eta_fan": "calibrated: 43.15 N measured static at 2,700 W shaft gives eta 0.582",
    "S_ref": "measured: wings+canards planform 0.34846 m2, report S 0.352478 agrees to 1.1 %",
    "disc_area": f"{A_DISC:.5f} m2 from the built 92.2 mm rotor",
    "AUW": f"{AUW_KG} kg: airframe 2.000 + components incl. 4 x 24 g servos",
    "thrust_model": "momentum theory T = rho*A*Ve*(Ve-V0), with T = 2*eta*P/(V0+Ve)"}}

# Thrust available at speed for the two real power classes.
out["thrust_at_speed"] = []
for p_kw in (2.70, 5.40):
    f = thrust_at_speed(p_kw * 1000)
    row = {"P_shaft_kW": p_kw, "points": []}
    for V in (40, 60, 80, 100, 120, 133.333):
        t, ve = f(V)
        d, cl = drag(V)
        row["points"].append({"V_ms": V, "V_kmh": round(V * 3.6, 1),
                              "T_N": round(t, 2), "D_N": round(d, 2),
                              "Ve_ms": round(ve, 1), "CL": round(cl, 4),
                              "net_N": round(t - d, 2)})
    row["V_max_ms"] = round(v_max(p_kw * 1000), 1)
    row["V_max_kmh"] = round(v_max(p_kw * 1000) * 3.6, 1)
    out["thrust_at_speed"].append(row)

# Endurance: energy available vs energy per unit time at various cruise speeds.
out["endurance"] = []
wh = PACK_KG * PACK_WHKG
for V in (80, 100, 120, 133.333):
    d, _ = drag(V)
    p_shaft = d * V / ETA_FAN                 # shaft power to hold V level
    p_elec = p_shaft / ETA_MOTOR
    out["endurance"].append({"V_ms": V, "V_kmh": round(V * 3.6, 1), "D_N": round(d, 2),
                             "P_shaft_kW": round(p_shaft / 1000, 3),
                             "P_elec_kW": round(p_elec / 1000, 3),
                             "minutes": round(wh / p_elec * 60, 2)})

# Sensitivity on the two constants that actually matter.
out["sensitivity"] = []
for cd0 in (0.01873, 0.02060, 0.025):
    for eta in (0.582, 0.70):
        d480, _ = drag(133.333)
        d360, _ = drag(100.0)
        out["sensitivity"].append({"Cd0": cd0, "eta": eta,
                                   "D_480_N": round(d480, 2), "D_360_N": round(d360, 2),
                                   "P_shaft_480_kW": round(d480 * 133.333 / eta / 1000, 2),
                                   "P_elec_480_kW": round(d480 * 133.333 / eta / ETA_MOTOR / 1000, 2),
                                   "P_elec_360_kW": round(d360 * 100 / eta / ETA_MOTOR / 1000, 2)})

d480, cl480 = drag(133.333)
out["verdict"] = {
    "drag_480_N": round(d480, 2),
    "CL_480": round(cl480, 4),
    "T_W_at_480": round(d480 / (AUW_KG * G), 3),
    "note": ("480 km/h needs {:.1f} N, i.e. T/W {:.2f}. The installed 92 mm fan at the measured "
             "3 kW bench point sustains about {:.0f} km/h, so the 480 km/h requirement is a "
             "propulsion-class problem, not a drag one. Pack mass only matters once a speed is "
             "chosen: at the achievable speed the 0.405 kg allocation is adequate for minutes, "
             "not the 4 minutes assumed earlier.").format(
                 d480, d480 / (AUW_KG * G), out["thrust_at_speed"][0]["V_max_kmh"])}


dst = os.path.join(os.path.dirname(os.path.abspath(__file__)), "power_budget_corrected.json")
# --- endurance and the pack that would actually deliver it -------------------
ENDUR_MIN = 4.0
out["pack_for_endurance"] = []
for V in (80, 100, 120):
    d, _ = drag(V)
    p_elec = d * V / ETA_FAN / ETA_MOTOR
    wh = p_elec * ENDUR_MIN / 60.0
    out["pack_for_endurance"].append({"V_ms": V, "V_kmh": round(V * 3.6, 1),
                                      "P_elec_kW": round(p_elec / 1000, 3),
                                      "Wh_for_4min": round(wh, 1),
                                      "pack_kg_at_200Whkg": round(wh / PACK_WHKG, 3)})

# --- balance with the real servo mass and the real pack ---------------------
M_AIRFRAME, X_AIRFRAME = 2.000, 925.4        # [measured] skin 2.000 kg, CG from the mesh
COMPONENTS = [(0.240, 300.0), (0.095, 340.0), (0.096, 700.0), (0.012, 750.0),
              (0.060, 500.0), (0.030, 600.0)]   # EDF, ESC, 4x24 g servos, rx, wiring, gear
MAC_MM, NP_MM, NOSE_TO_MM = 402.0, 938.9, 0.0
X_PACK_TARGET = 1012.7                        # [assumed] bay aft of the wing box

def cg_with(pack_kg, x_pack):
    m = M_AIRFRAME + pack_kg + sum(c[0] for c in COMPONENTS)
    mo = M_AIRFRAME * X_AIRFRAME + pack_kg * x_pack + sum(c[0] * c[1] for c in COMPONENTS)
    return mo / m, m

def x_pack_for(cg_target, pack_kg):
    m0 = M_AIRFRAME + sum(c[0] for c in COMPONENTS)
    mo0 = M_AIRFRAME * X_AIRFRAME + sum(c[0] * c[1] for c in COMPONENTS)
    return (cg_target * (m0 + pack_kg) - mo0) / pack_kg

out["balance"] = []
for pack_kg in (0.319, 1.45, 1.45 * 1.2):
    xp = x_pack_for(890.7, pack_kg)
    cg, m = cg_with(pack_kg, xp)
    stall = math.sqrt(2 * m * G / (RHO * S_REF * 1.2))
    out["balance"].append({"pack_kg": round(pack_kg, 3), "x_pack_mm_for_CG890": round(xp, 1),
                           "fits_in_1536mm_airframe": bool(xp < 1536),
                           "CG_mm": round(cg, 1), "AUW_kg": round(m, 3),
                           "stall_kmh_CLmax1.2": round(stall * 3.6, 1),
                           "W_S_N_m2": round(m * G / S_REF, 1),
                           "static_margin_pct_MAC": round((NP_MM - cg) / MAC_MM * 100, 2)})

with open(dst, "w", encoding="utf-8") as fh:
    json.dump(out, fh, indent=2)
dst = os.path.join(os.path.dirname(os.path.abspath(__file__)), "power_budget_corrected.json")
with open(dst, "w", encoding="utf-8") as fh:
    json.dump(out, fh, indent=2)
print(json.dumps({k: out[k] for k in ("verdict",)}, indent=2))
for row in out["thrust_at_speed"]:
    print(f"P {row['P_shaft_kW']:.2f} kW -> Vmax {row['V_max_kmh']:.0f} km/h")
    for p in row["points"]:
        print(f"   {p['V_kmh']:6.1f} km/h  T {p['T_N']:7.2f}  D {p['D_N']:7.2f}  net {p['net_N']:+7.2f}  CL {p['CL']:.4f}")
for e in out["endurance"]:
    print(f"endurance {e['V_kmh']:6.1f} km/h: {e['P_elec_kW']:.2f} kW elec -> {e['minutes']:.2f} min")
print("wrote", dst)