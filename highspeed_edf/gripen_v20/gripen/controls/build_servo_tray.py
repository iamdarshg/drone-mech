"""Build a printable servo tray for the Hitec D145SW and verify it.

Why a tray instead of a bay: the v20 solid is a sealed shell with zero interior voids (measured in
servo_bay_probe.json), so cutting a bay means opening a 0.99 mm pressure skin and re-sealing it.
A surface-mounted tray with a base flange glued to the inner skin, holding the servo through a lid,
achieves the same stiffness with no skin penetration beyond the pushrod slot.

Geometry (mm, print scale):
  servo envelope      37.0 (chord) x 30.0 (span) x 10.0 (thickness)   [published]
  tray wall            1.5                                            [chosen]
  floor                1.5
  base flange          8.0 each side along span, 1.5 thick (bond face)
  lid landing          2.0 all round, 1.5 thick, two M2 clearance holes

Outputs servo_tray_d145sw.stl plus servo_tray_d145sw.json with the verified numbers.
"""
import json
import os

import numpy as np
import trimesh

SERVO_L, SERVO_W, SERVO_H = 37.0, 30.0, 10.0   # chord, span, thickness
WALL = 1.5
FLOOR = 1.5
FLANGE = 8.0
FLANGE_T = 1.5
CLEAR = 0.4            # assembly clearance around the servo case
LID_LANDING = 2.0
M2_CLEAR = 2.2

OUT_DIR = r"D:\ep-audit-evidence\gripen\controls\servo_tray"
os.makedirs(OUT_DIR, exist_ok=True)

inner_l = SERVO_L + 2 * CLEAR
inner_w = SERVO_W + 2 * CLEAR
inner_h = SERVO_H + CLEAR

outer_l = inner_l + 2 * WALL
outer_w = inner_w + 2 * WALL
outer_h = inner_h + FLOOR


def box(sx, sy, sz, center):
    b = trimesh.creation.box(extents=[sx, sy, sz])
    b.apply_translation(center)
    return b


# body: outer shell minus the servo pocket (open at the top)
body = box(outer_l, outer_w, outer_h, [0, 0, outer_h / 2])
pocket = box(inner_l, inner_w, inner_h + 2.0, [0, 0, FLOOR + (inner_h + 2.0) / 2])
body = body.difference(pocket)

# base flanges: two tongues along the span so the tray glues down to the inner skin
for sy in (-1, 1):
    tongue = box(outer_l, FLANGE, FLANGE_T, [0, sy * (outer_w / 2 + FLANGE / 2), FLANGE_T / 2])
    body = body.union(tongue)

# rear end wall is already part of the shell; add a stiffening gusset at each side
for sy in (-1, 1):
    g = box(3.0, WALL, 6.0, [outer_l / 2 - 1.5, sy * (outer_w / 2 - WALL / 2), FLOOR + 3.0])
    body = body.union(g)

# two M2 screw holes through the flanges
for sy in (-1, 1):
    hole = trimesh.creation.cylinder(radius=M2_CLEAR / 2, height=FLANGE_T * 4, sections=48)
    hole.apply_translation([0, sy * (outer_w / 2 + FLANGE / 2), FLANGE_T / 2])
    body = body.difference(hole)

# lid: same footprint as the rim, lands 2 mm all round, with the same two screw holes
lid_l = outer_l + 2 * LID_LANDING
lid_w = outer_w + 2 * LID_LANDING
lid = box(lid_l, lid_w, WALL, [0, 0, -WALL / 2 - 0.01])
for sy in (-1, 1):
    hole = trimesh.creation.cylinder(radius=M2_CLEAR / 2, height=WALL * 3, sections=48)
    hole.apply_translation([0, sy * (outer_w / 2 + FLANGE / 2), -WALL / 2])
    lid = lid.difference(hole)

PLA = 1240.0
PA_CF = 1180.0
report = {
    "servo": "Hitec D145SW",
    "servo_envelope_mm": [SERVO_L, SERVO_W, SERVO_H],
    "provenance": {
        "servo_envelope": "published datasheet 30.0 x 10.0 x 37.0 mm",
        "wing_section_thickness": "measured 19.0 / 22.8 / 25.8 mm at 0.30 / 0.45 / 0.60 span",
        "wall_and_clearance": "chosen, not measured",
    },
    "tray": {},
    "lid": {},
}

for name, mesh in (("tray", body), ("lid", lid)):
    mesh.apply_translation([0, 0, -mesh.bounds[0][2]])   # sit on z = 0 for printing
    path = os.path.join(OUT_DIR, f"servo_tray_d145sw_{name}.stl")
    mesh.export(path)
    v_mm3 = mesh.volume
    ext = mesh.extents
    report[name] = {
        "file": os.path.basename(path),
        "bytes": os.path.getsize(path),
        "watertight": bool(mesh.is_watertight),
        "bodies": len(mesh.split(only_watertight=False)),
        "triangles": int(len(mesh.faces)),
        "volume_mm3": round(float(v_mm3), 2),
        "mass_PLA_g": round(float(v_mm3) * PLA / 1e6, 2),
        "mass_PA_CF_g": round(float(v_mm3) * PA_CF / 1e6, 2),
        "extents_mm": [round(float(x), 2) for x in ext],
        "bbox_mm": [[round(float(v), 2) for v in mesh.bounds[0]],
                    [round(float(v), 2) for v in mesh.bounds[1]]],
    }
    print(f"{name:5} {report[name]['triangles']:5d} tris  watertight={report[name]['watertight']} "
          f"bodies={report[name]['bodies']}  {ext[0]:.1f} x {ext[1]:.1f} x {ext[2]:.1f} mm  "
          f"{v_mm3:.0f} mm3  {report[name]['mass_PLA_g']:.2f} g PLA")

# fit checks against the measured wing sections
checks = []
for label, t_mm in (("0.30 span", 19.0), ("0.45 span", 22.8), ("0.60 span", 25.8)):
    need = outer_h
    checks.append({"station": label, "wing_thickness_mm": t_mm, "tray_height_mm": round(outer_h, 2),
                   "fits": bool(need < t_mm), "margin_mm": round(t_mm - need, 2)})
    print(f"  {label}: wing {t_mm:5.1f} mm vs tray {outer_h:5.2f} mm -> "
          f"{'FITS' if need < t_mm else 'TOO DEEP'} (margin {t_mm - need:+.2f} mm)")
report["fit_checks"] = checks

total_pla = round(report["tray"]["mass_PLA_g"] + report["lid"]["mass_PLA_g"], 2)
report["assembly_four_servos_pla_g"] = round(total_pla * 4, 2)
print(f"per servo assembly {total_pla:.2f} g PLA; four servos {total_pla * 4:.1f} g")

# balance impact: 4 trays at x = 700 mm on a 2.855 kg / 890.7 mm aircraft
MAC_MM = 402.0
NP_MM = 938.9
AUW, CG0 = 2.855, 890.7
add_kg = total_pla * 4 / 1000.0
x_add = 700.0
auw = AUW + add_kg
cg = (AUW * CG0 + add_kg * x_add) / auw
report["balance"] = {
    "added_kg": round(add_kg, 4), "AUW_kg": round(auw, 3), "CG_mm": round(cg, 1),
    "CG_shift_mm": round(cg - CG0, 2),
    "static_margin_pct_MAC": round((NP_MM - cg) / MAC_MM * 100, 2),
}
print(f"balance: +{add_kg*1000:.1f} g at x={x_add:.0f} -> AUW {auw:.3f} kg, CG {cg:.1f} mm "
      f"({report['balance']['static_margin_pct_MAC']:.2f} % MAC)")

with open(os.path.join(OUT_DIR, "servo_tray_d145sw.json"), "w", encoding="utf-8") as fh:
    json.dump(report, fh, indent=2)
print("wrote", os.path.join(OUT_DIR, "servo_tray_d145sw.json"))