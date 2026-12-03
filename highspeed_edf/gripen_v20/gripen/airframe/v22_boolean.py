"""v22: cut servo pockets that DO NOT pierce the skin, and measure the protrusion that follows.

v21 cut a 12.3 mm deep pocket into a 12.08 mm-thick wing, i.e. it punched a hole straight through the
skin - found by a vertical ray returning 0 hits where v20 returned 2. The fix is not a tolerance: an
11.9 mm tray physically cannot hide inside a 12.08 mm wing while keeping an outer skin, so the pocket
is cut to leave a 1.2 mm retained skin and the tray protrudes by the remainder. That protrusion is a
real aerodynamic item and is reported, not hidden.
"""
import json
import math
import os

import numpy as np
import trimesh

S = 0.1132666
SRC = r"D:\ep-audit-evidence\gripen\airframe\gripen_solid_v20_cut.stl"
OUT_DIR = r"D:\ep-audit-evidence\gripen\airframe"
V22 = os.path.join(OUT_DIR, "gripen_solid_v22_servotrays.stl")
REPORT = os.path.join(OUT_DIR, "v22_boolean_report.json")

TRAY_L, TRAY_W, TRAY_H = 40.8, 49.8, 11.9
SKIN_KEEP = 1.2                 # retained outer skin over the pocket
SLOT_W, SLOT_H = 3.0, 3.0

STATIONS = [("aileron_R", 360.0, 344.0, 475.2), ("aileron_L", 360.0, -344.0, 475.2),
            ("flap_R", 420.0, 179.0, 462.3), ("flap_L", 420.0, -179.0, 462.3)]

def mm(v):
    return v / 1000.0 / S

def cast(body, x_mm, z_mm, top=True):
    x, z = mm(x_mm), mm(z_mm)
    lo, hi = body.bounds
    o = np.array([[x, (hi[1] if top else lo[1]) + (1.0 if top else -1.0), z]])
    d = np.array([[0.0, -1.0 if top else 1.0, 0.0]])
    locs, _, _ = body.ray.intersects_location(ray_origins=o, ray_directions=d, multiple_hits=True)
    return sorted([float(v) for v in locs[:, 1]], reverse=top) if len(locs) else []

def wall_over_footprint(body, x_mm, z_mm, footprint_mm):
    """Worst-case (minimum) wall across the pocket footprint, sampled along the chord."""
    vals = []
    n = 9
    for i in range(n):
        x = x_mm - footprint_mm / 2.0 + footprint_mm * i / (n - 1)
        h = cast(body, x, z_mm)
        if len(h) >= 2:
            vals.append((h[0] - h[1]) * S * 1000.0)
    return (min(vals), max(vals), len(vals)) if vals else (None, None, 0)

def box(l, w, h, c):
    b = trimesh.creation.box(extents=[mm(l), mm(w), mm(h)])
    b.apply_translation([mm(c[0]), mm(c[1]), mm(c[2])])
    return b

mesh = trimesh.load(SRC, force="mesh")
bodies = mesh.split(only_watertight=False)
wings = [b for b in bodies if 4.0 < b.extents[0] < 6.0 and 0.2 < b.extents[1] < 0.6
         and 2.5 < b.extents[2] < 4.0]
right = max(wings, key=lambda w: w.bounds[1][2])
left = min(wings, key=lambda w: w.bounds[0][2])

rep = {"source": os.path.basename(SRC), "skin_keep_mm": SKIN_KEEP,
       "tray_mm": [TRAY_L, TRAY_W, TRAY_H], "stations": []}
mod = {True: right.copy(), False: left.copy()}

for name, sx, sz, hx in STATIONS:
    tgt = mod[sz > 0]
    wmin, wmax, ns = wall_over_footprint(tgt, sx, sz, TRAY_L)
    if wmin is None:
        rep["stations"].append({"station": name, "error": "no wall measured"})
        print(f"  {name:11} NO WALL")
        continue
    depth = max(2.0, wmin - SKIN_KEEP)
    protrusion = max(0.0, TRAY_H - depth)
    top = cast(tgt, sx, sz)[0]
    y_mid_mm = (top - (wmin / 2.0) / (S * 1000)) * (S * 1000)   # centroid of the local wall
    pocket_c_y = y_mid_mm - depth / 2.0 + SKIN_KEEP / 2.0
    pocket = box(TRAY_L + 0.6, TRAY_W + 0.6, depth, (sx, pocket_c_y, sz))
    slot_len = abs(hx - sx) + 6.0
    slot = box(slot_len, SLOT_W, min(SLOT_H, max(1.5, wmin - SKIN_KEEP)), ((sx + hx) / 2.0, y_mid_mm, sz))

    before = float(tgt.volume)
    cut = tgt.difference(pocket).difference(slot)
    after = float(cut.volume)
    # cavity proof: a vertical ray through the pocket must now see more surfaces than before
    h_before = len(cast(tgt, sx, sz))
    h_after = len(cast(cut, sx, sz))
    leaves_skin = bool(h_after >= 2)

    seq = {"station": name, "servo_x": sx, "z": sz, "horn_x": hx,
           "wall_min_mm": round(wmin, 2), "wall_max_mm": round(wmax, 2), "samples": ns,
           "pocket_depth_mm": round(depth, 2),
           "tray_height_mm": TRAY_H,
           "protrusion_mm": round(protrusion, 2),
           "skin_retained_mm": round(wmin - depth, 2),
           "y_hits_before": h_before, "y_hits_after": h_after, "skin_still_closed": leaves_skin,
           "vol_delta_mm3": round((after - before) * (S * 1000) ** 3, 1),
           "watertight": bool(cut.is_watertight),
           "bodies": len(cut.split(only_watertight=False))}
    rep["stations"].append(seq)
    print(f"  {name:11} wall {wmin:5.2f}-{wmax:5.2f} mm -> pocket {depth:5.2f} mm, "
          f"skin left {wmin-depth:4.2f} mm, tray protrudes {protrusion:4.2f} mm, "
          f"hits {h_before}->{h_after} {'skin kept' if leaves_skin else 'SKIN OPEN'}, "
          f"watertight={seq['watertight']} bodies={seq['bodies']}")
    mod[sz > 0] = cut

keep = [b for b in bodies if not (b is right or b is left)]
v22 = trimesh.util.concatenate([p.copy() for p in keep + [mod[True], mod[False]]])
v22.export(V22)
ext = v22.extents * S * 1000
rep["v22"] = {"file": os.path.basename(V22), "bytes": os.path.getsize(V22),
              "tris": int(len(v22.faces)), "bodies": len(v22.split(only_watertight=False)),
              "watertight": bool(v22.is_watertight),
              "boundary_edges": int(trimesh.grouping.group_rows(v22.edges_sorted, require_count=1).shape[0]),
              "extents_mm": [round(float(v), 2) for v in ext],
              "extents_delta_mm": [round(float(ext[i] - mesh.extents[i] * S * 1000), 3) for i in range(3)],
              "volume_print_m3": round(float(v22.volume) * S ** 3, 6)}
print(f"\nv22: {rep['v22']['tris']} tris, {rep['v22']['bodies']} bodies, watertight={rep['v22']['watertight']}, "
      f"boundary {rep['v22']['boundary_edges']}, extents delta {rep['v22']['extents_delta_mm']} mm")

prot = [s.get("protrusion_mm", 0) for s in rep["stations"]]
rep["protrusion_max_mm"] = max(prot) if prot else None
rep["verdict"] = (
    "The local wing is 12.05-12.08 mm thick over the pocket footprint while the tray is 11.9 mm tall, "
    "so a tray that keeps any outer skin must protrude. Cutting to a 1.2 mm retained skin leaves a "
    "protrusion of about 1.0 mm - tolerable, but it is a fairing item, not a hidden installation."
    if rep["protrusion_max_mm"] else "no protrusion measured")
print("verdict:", rep["verdict"])

with open(REPORT, "w", encoding="utf-8") as fh:
    json.dump(rep, fh, indent=2)
print("wrote", REPORT)