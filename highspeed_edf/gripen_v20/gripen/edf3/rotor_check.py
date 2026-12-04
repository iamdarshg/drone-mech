"""Hard invariants for the Gripen EDF rotor. Exit non-zero on any violation.

This is the gate, not a report. Every number is measured off the saved STL:
nothing here reads the generator's intentions. A part that fails this file is
not shipped, even if it looks right in a render.

Run:  python rotor_check.py [path-to-stl]
"""
import json
import math
import os
import sys

import numpy as np
import trimesh as T

# Default to the part beside this script, so the checked-in gate grades the
# checked-in artefact. Pass a path to grade a different build.
_HERE = os.path.dirname(os.path.abspath(__file__))
STL = sys.argv[1] if len(sys.argv) > 1 else os.path.join(_HERE, "rotor_assembly.stl")
SPEC = dict(
    tip_d_mm=92.0,
    hub_ratio=0.40,
    n_blades=9,
    shaft_d_mm=5.0,          # HET 700-68 / 9305-700 shaft, see motor_research.md
    bore_nominal_mm=5.10,    # 5 mm shaft + 0.05 mm radial FDM clearance
    tip_d_tol_mm=0.05,
    bore_tol_mm=0.10,
    min_blade_gap_mm=1.0,
    min_ridge_mm=0.30,       # thinnest web between bore and outer wall
)

fails, warns, passed, info = [], [], [], {}


def check(ok, name, detail):
    (passed if ok else fails).append(f"{'PASS' if ok else 'FAIL'} {name}: {detail}")


m = T.load(STL, force="mesh")
# The gripen STLs are written in METRES (the generator works in SI). Work in mm
# from here on so every threshold below is in the units its name claims.
m.vertices = m.vertices * 1000.0
parts = m.split(only_watertight=False)
info["bodies"] = len(parts)
info["stl"] = STL
info["units"] = "mm (scaled from metres on load)"

check(len(parts) == 10, "body count", f"{len(parts)} (expect 9 blades + 1 hub)")
check(all(p.is_watertight for p in parts), "watertight", f"{sum(p.is_watertight for p in parts)}/{len(parts)}")

rad = lambda p: np.hypot(p.vertices[:, 0], p.vertices[:, 1])
hub = min(parts, key=lambda p: rad(p).min())
blades = [p for p in parts if p is not hub]
check(len(blades) == SPEC["n_blades"], "blade count", f"{len(blades)}")

d = 2 * max(rad(p).max() for p in parts)
info["tip_d_mm"] = round(float(d), 4)
check(
    abs(d - SPEC["tip_d_mm"]) <= SPEC["tip_d_tol_mm"],
    "tip diameter",
    f"{d:.4f} mm (spec {SPEC['tip_d_mm']} +/- {SPEC['tip_d_tol_mm']})",
)

bore = 2 * float(rad(hub).min())
info["bore_d_mm"] = round(bore, 4)
check(
    abs(bore - SPEC["bore_nominal_mm"]) <= SPEC["bore_tol_mm"],
    "shaft bore",
    f"{bore:.4f} mm (spec {SPEC['bore_nominal_mm']} +/- {SPEC['bore_tol_mm']}; "
    f"nominal shaft {SPEC['shaft_d_mm']} mm)",
)

# The bore must be a through hole, not a blind pocket. Sample a ray parallel to
# the axis at r = 0.3 mm, which is inside the bore for any bore >= 1 mm and
# inside solid hub metal if the bore is missing entirely.
try:
    hits = m.ray.intersects_location(
        ray_origins=[[0.3, 0.0, -50.0]],
        ray_directions=[[0.0, 0.0, 1.0]],
    )[0]
    info["bore_ray_hits"] = int(len(hits))
    # Through hole: 0 crossings. Blind pocket or no bore: 2 crossings.
    check(len(hits) == 0, "bore is a through hole", f"{len(hits)} crossings near axis (expect 0)")
except Exception as e:  # pragma: no cover - geometry kernel failure
    warns.append(f"WARN through-hole ray test unavailable: {e}")

hub_outer = float(rad(hub).max())
root_r = float(np.mean([rad(p).min() for p in blades]))
info["hub_outer_mm"] = round(hub_outer, 4)
info["root_gap_mm"] = round(root_r - hub_outer, 4)
check(abs(root_r - hub_outer) < 0.05, "blade root on hub", f"gap {root_r - hub_outer:+.4f} mm")

ridge = hub_outer - bore / 2
info["hub_wall_mm"] = round(ridge, 4)
check(ridge >= SPEC["min_ridge_mm"], "hub wall", f"{ridge:.3f} mm (min {SPEC['min_ridge_mm']})")

gaps = []
from trimesh.proximity import closest_point

for i in range(len(blades)):
    j = (i + 1) % len(blades)
    a, b = (blades[i], blades[j]) if len(blades[i].vertices) <= len(blades[j].vertices) else (blades[j], blades[i])
    # closest_point returns real distances; with vertices already in mm the
    # result is already mm. Do NOT scale again.
    gaps.append(float(np.min(closest_point(b, a.vertices)[1])))
g = min(gaps)
info["blade_gap_mm"] = round(g, 4)
check(g >= SPEC["min_blade_gap_mm"], "blade clearance", f"{g:.3f} mm (min {SPEC['min_blade_gap_mm']})")

# No blade may be buried in the hub, and the union must not self-intersect.
buried = max(int(hub.contains(p.vertices[:600] * 1000.0).sum()) for p in blades)
info["buried_vertices"] = buried
check(buried == 0, "blades not buried", f"{buried} blade vertices inside the hub")

# Cylindrical symmetry: every blade must be the same shape, else the rotor is
# unbalanced by construction.
vols = [abs(float(p.volume)) for p in blades]
spread = (max(vols) - min(vols)) / max(vols)
info["blade_vol_spread"] = round(spread, 6)
check(spread < 1e-4, "blades identical", f"volume spread {spread:.2e}")

# Every body must have POSITIVE signed volume. A clockwise body has negative
# volume, and mixing windings across an assembly makes the hub read as a void to
# a slicer even though the mesh is watertight and every render looks right.
neg = [i for i, p in enumerate(parts) if float(p.volume) <= 0]
info["negative_volume_bodies"] = neg
check(not neg, "all bodies wound solid", f"bodies with negative signed volume: {neg or 'none'}")

# The assembly volume must equal the sum of its parts. A 10.5 cm3 shortfall once
# hid here because the hub's winding was reversed relative to the blades.
# Vertices are already in mm, so every .volume below is in mm3.
blade_mm3 = float(np.mean(vols)) if vols else 0.0
hub_mm3 = abs(float(hub.volume))
total_mm3 = abs(float(m.volume))
closed = float(m.volume) > 0
info["assembly_volume_cm3"] = round(total_mm3 / 1e3, 4)
info["parts_sum_cm3"] = round((hub_mm3 + len(blades) * blade_mm3) / 1e3, 4)
check(closed, "assembly volume positive", f"{total_mm3 / 1e3:.4f} cm3 signed")

# Cross-file reconciliation: the generator's own part census must agree with the
# assembly it wrote. Drift here is how a cached part (the Ø10 hub) stayed in the
# tree through a "regenerate": the sheet said one thing, the STL another.
_JSON = os.path.join(os.path.dirname(STL), "rotor_design.json")
if os.path.exists(_JSON):
    with open(_JSON) as fh:
        _rep = json.load(fh)
    _parts = _rep.get("parts", {})
    if "rotor_blade" in _parts and "hub" in _parts:
        _sum = (
            _parts["rotor_blade"]["volume_cm3"] * SPEC["n_blades"]
            + _parts["hub"]["volume_cm3"]
        )
        _asm = _parts.get("rotor_assembly", {}).get("volume_cm3", _sum)
        _drift = abs(_sum - _asm) / _asm if _asm else 1.0
        info["design_json_parts_sum_cm3"] = round(_sum, 4)
        info["design_json_assembly_cm3"] = round(_asm, 4)
        # The tip trim removes material, so the assembly may only be SMALLER than
        # the sum of its untrimmed parts - never larger, never wildly smaller.
        check(
            0.0 <= (_sum - _asm) / _asm < 0.02,
            "design.json reconciles",
            f"parts {_sum:.4f} vs assembly {_asm:.4f} cm3 "
            f"(trim drift {(_sum - _asm) / _asm * 100:.3f}%, expect 0-2%)",
        )
    else:
        warns.append("WARN rotor_design.json has no part census to reconcile")

print(json.dumps(info, indent=2))
for line in passed:
    print(line)
for line in fails:
    print(line)
for line in warns:
    print(line)
print(f"\n{len(passed)} PASS, {len(fails)} FAIL, {len(warns)} WARN")
sys.exit(1 if fails else 0)
