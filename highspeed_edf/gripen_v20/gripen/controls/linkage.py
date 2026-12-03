"""Linkage solution: servo arm, horn arm, pushrod, and the geometry that decides if it can work.

Everything here comes from numbers already measured in this programme:
  * hinge moments        aileron 5.0102 kg.cm at 15 deg / 360 km/h, flap 0.9788 (controls/surfaces.json)
  * servo                Hitec D145SW, 7.0 kg.cm at 7.4 V, +/-60 deg travel, 30.0 x 10.0 x 37.0 mm
  * bay wall             11.11-12.80 mm at the aileron station, mid-wall y -54.05 mm
  * horn position        y -62.0 mm (v25 measured horn centroids), i.e. 7.95 mm outboard of the bay
  * wing thickness       1.761-22.79 mm along the chord (wing_thickness_scan.json)

The linkage is a four-bar in the wing's thickness direction, so the constraint that actually bites is
not torque but whether a straight pushrod can run between the two arm planes without leaving the skin.
"""
import json
import math

import numpy as np

# --- measured inputs -------------------------------------------------------------------------
T_HINGE_AIL = 5.0102            # kg.cm at 15 deg
T_HINGE_FLAP = 0.9788           # kg.cm at 18.75 deg
SF = 1.5
T_SERVO = 7.0                   # kg.cm at 7.4 V
SERVO_TRAVEL = 60.0             # deg each way, default +/-60
WALL_MIN, WALL_MAX = 11.11, 12.80
Y_BAY = -54.05                  # mid-wall at the bay
Y_HORN = -62.00                 # measured horn centroid
OUT = r"D:\ep-audit-evidence\gripen\controls\linkage_solution.json"

req_ail = T_HINGE_AIL * SF
print(f"requirement with SF {SF}: {req_ail:.4f} kg.cm (aileron), {T_HINGE_FLAP*SF:.4f} (flap)")
print(f"servo {T_SERVO} kg.cm at 7.4 V -> minimum arm ratio r_horn/r_servo = {req_ail/T_SERVO:.4f}")

def solve(r_servo, r_horn, chord_arm=0.0):
    """Torque, deflection and pushrod geometry for one arm pair (mm)."""
    ratio = r_horn / r_servo
    t_hinge = T_SERVO * ratio
    margin = t_hinge / req_ail
    travel = SERVO_TRAVEL / ratio              # small-angle: surface travel = servo travel * r_s/r_h
    # pushrod: straight run between the two arm pivots, in the bay plane and across it
    dy = abs(Y_HORN - Y_BAY)
    dx = abs(chord_arm)
    length = math.hypot(dx, dy)
    angle_off_plane = math.degrees(math.atan2(dy, dx if dx else 1e-9))
    return {"r_servo_mm": round(r_servo, 3), "r_horn_mm": round(r_horn, 3),
            "arm_ratio": round(ratio, 4), "torque_at_hinge_kgcm": round(t_hinge, 4),
            "margin_over_requirement": round(margin, 3),
            "surface_travel_deg": round(travel, 2),
            "covering_15deg": bool(travel >= 15.0), "covering_25deg": bool(travel >= 25.0),
            "pushrod_length_mm": round(length, 3), "out_of_plane_deg": round(angle_off_plane, 2),
            "within_wall": bool(dy < (WALL_MAX - 2 * 1.2))}

# candidate arm pairs on real servo splines / horn hardware
cands = []
for r_s in (4.0, 5.0, 6.0, 7.0, 8.0):
    for ratio_target in (1.0, 1.1, 1.2, 1.5, 2.0):
        r_h = round(r_s * ratio_target, 2)
        cands.append(solve(r_s, r_h, chord_arm=115.8))     # measured pushrod run at the aileron

ok = [c for c in cands if c["margin_over_requirement"] >= 1.0 and c["covering_15deg"]
      and c["within_wall"]]
print(f"\n{len(cands)} arm pairs tried, {len(ok)} meet torque 1.0x, 15 deg travel and the wall")
for c in sorted(ok, key=lambda c: -c["margin_over_requirement"])[:4]:
    print(f"   servo arm {c['r_servo_mm']:.1f} mm, horn {c['r_horn_mm']:.2f} mm -> "
          f"ratio {c['arm_ratio']:.2f}, {c['torque_at_hinge_kgcm']:.2f} kg.cm "
          f"({c['margin_over_requirement']:.2f}x), travel {c['surface_travel_deg']:.1f} deg")

best = max(ok, key=lambda c: c["margin_over_requirement"]) if ok else None

# --- the geometry question that decides feasibility -------------------------------------------
# the two arms sit 7.95 mm apart across the wing thickness; a pushrod joining them runs at that angle.
dy = abs(Y_HORN - Y_BAY)
wall_local = WALL_MIN
print(f"\ncross-plane offset between arm planes: {dy:.2f} mm; local wall {wall_local:.2f} mm")
print(f"rod must fit within the wall with clearance: {dy:.2f} + 2x1.0 = {dy + 2.0:.2f} mm "
      f"vs {wall_local:.2f} mm -> {'FITS' if dy + 2.0 < wall_local else 'DOES NOT FIT'}")

# if it does not fit, the fix is to move the arm planes together: how much?
need = wall_local - 2.0 - 1.0        # minus rod diameter, minus margin
print(f"to run inside the skin the arm planes must be within {need:.2f} mm; currently {dy:.2f} mm, "
      f"so the horn or the servo must move {(dy - need):.2f} mm toward the mid-wall")

# --- slop --------------------------------------------------------------------------------------
# a printed linkage has clearance at the pin and at the servo spline; convert to surface degrees
def slop_deg(clearance_mm, r_horn_mm):
    return math.degrees(2.0 * clearance_mm / r_horn_mm)

slop = {}
for clr in (0.05, 0.10, 0.15):
    slop[f"{clr:.2f} mm at both pins"] = round(slop_deg(clr, 8.0) * 2, 3)
print("\nslop at the surface for an 8 mm horn, two pins each with the stated clearance:")
for k, v in slop.items():
    print(f"   {k}: {v:.2f} deg")

res = {"requirements": {"aileron_kgcm": T_HINGE_AIL, "flap_kgcm": T_HINGE_FLAP, "safety_factor": SF,
                        "required_kgcm": round(req_ail, 4),
                        "servo": "Hitec D145SW @7.4 V, 7.0 kg.cm, +/-60 deg"},
       "measured_geometry": {"bay_mid_wall_y_mm": Y_BAY, "horn_y_mm": Y_HORN,
                             "arm_plane_offset_mm": round(dy, 2),
                             "local_wall_mm": wall_local,
                             "pushrod_run_alleron_mm": 115.8},
       "candidates_meeting_all": ok, "best": best,
       "feasibility": {"rod_plus_clearance_mm": round(dy + 2.0, 2),
                       "fits_in_wall": bool(dy + 2.0 < wall_local),
                       "arm_planes_must_be_within_mm": round(need, 2),
                       "horn_or_servo_move_mm": round(dy - need, 2)},
       "slop_deg_at_surface": slop,
       "conclusion": None}

if best is None:
    res["conclusion"] = "no arm pair satisfies torque, travel and the wall simultaneously"
elif not res["feasibility"]["fits_in_wall"]:
    res["conclusion"] = (
        f"torque and travel are solvable (servo arm {best['r_servo_mm']} mm, horn {best['r_horn_mm']} mm, "
        f"{best['margin_over_requirement']:.2f}x margin, {best['surface_travel_deg']:.1f} deg of surface "
        f"travel), but the linkage is not: the horn sits {dy:.2f} mm outboard of the bay's mid-wall while "
        f"the wing there is {wall_local:.2f} mm thick, so a straight pushrod plus clearance needs "
        f"{dy + 2.0:.2f} mm. Closing that needs the horn moved {res['feasibility']['horn_or_servo_move_mm']:.2f} mm "
        f"toward the mid-wall, i.e. the horn's chordwise station and the servo bay station must agree in the "
        f"thickness direction - a CAD change to the moving surface, not a linkage choice. This is why the "
        f"pushrod cannot be closed out on paper alone.")
else:
    res["conclusion"] = "linkage closes: torque, travel and wall clearance all satisfied"

print("\n" + res["conclusion"])

with open(OUT, "w", encoding="utf-8") as fh:
    json.dump(res, fh, indent=2)
print("\nwrote", OUT)