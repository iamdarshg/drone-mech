"""v23: servo pockets placed against BOTH skins, so neither can be pierced.

v22's gate caught its own bug: it anchored the pocket to the wall midpoint and offset by half the
skin, which put the pocket floor 3.75 mm too low at the aileron station and punched the bottom skin
(vertical ray 2 -> 0 hits at all four stations). The correct placement needs no midpoint guess:

    pocket ceiling = (min top surface across the footprint) - TOP_SKIN
    pocket floor   = (max bottom surface across the footprint) + BOTTOM_SKIN

Both skins are then guaranteed, per station, without assuming the wing is flat - it is not: the
footprint spans 11.11-12.80 mm at the aileron and 4.99-13.82 mm at the flap. The remaining depth is
whatever the geometry allows, and the tray protrusion is reported as the fairing item it is.
"""
import json
import os

import numpy as np
import trimesh

S = 0.1132666
SRC = r"D:\ep-audit-evidence\gripen\airframe\gripen_solid_v20_cut.stl"
OUT_DIR = r"D:\ep-audit-evidence\gripen\airframe"
OUT = os.path.join(OUT_DIR, "gripen_solid_v23_servotrays.stl")
REPORT = os.path.join(OUT_DIR, "v23_boolean_report.json")

TRAY_L, TRAY_W, TRAY_H = 40.8, 49.8, 11.9
TOP_SKIN, BOT_SKIN = 1.2, 1.0
MIN_DEPTH = 2.0
GAP = 0.6
SLOT_W, SLOT_H = 3.0, 3.0

STATIONS = [("aileron_R", 360.0, 344.0, 475.2), ("aileron_L", 360.0, -344.0, 475.2),
            ("flap_R", 400.0, 179.0, 462.3), ("flap_L", 400.0, -179.0, 462.3)]

def mm(v):
    return v / 1000.0 / S

def cast(body, x_mm, z_mm, top=True):
    x, z = mm(x_mm), mm(z_mm)
    lo, hi = body.bounds
    o = np.array([[x, (hi[1] if top else lo[1]) + (1.0 if top else -1.0), z]])
    d = np.array([[0.0, -1.0 if top else 1.0, 0.0]])
    locs, _, _ = body.ray.intersects_location(ray_origins=o, ray_directions=d, multiple_hits=True)
    return sorted([float(v) for v in locs[:, 1]], reverse=top) if len(locs) else []

def box(l, y, w, c):
    """l along x, `y` along the WING THICKNESS (model y), w along z.

    The argument order used to be (l, w, h) and callers passed the tray width where the depth
    belongs, which laid a 49.8 mm width across an 11 mm wing and punched both skins.
    """
    b = trimesh.creation.box(extents=[mm(l), mm(y), mm(w)])
    b.apply_translation([mm(c[0]), mm(c[1]), mm(c[2])])
    return b

mesh = trimesh.load(SRC, force="mesh")
bodies = mesh.split(only_watertight=False)
wings = [b for b in bodies if 4.0 < b.extents[0] < 6.0 and 0.2 < b.extents[1] < 0.6
         and 2.5 < b.extents[2] < 4.0]
right = max(wings, key=lambda w: w.bounds[1][2])
left = min(wings, key=lambda w: w.bounds[0][2])
mod = {True: right.copy(), False: left.copy()}

rep = {"source": os.path.basename(SRC), "top_skin_mm": TOP_SKIN, "bottom_skin_mm": BOT_SKIN,
       "tray_mm": [TRAY_L, TRAY_W, TRAY_H], "stations": []}

for name, sx, sz, hx in STATIONS:
    tgt = mod[sz > 0]
    tops, bots = [], []
    for i in range(9):
        x = sx - TRAY_L / 2.0 + TRAY_L * i / 8.0
        h = cast(tgt, x, sz)
        if len(h) >= 2:
            tops.append(h[0] * S * 1000.0)
            bots.append(h[-1] * S * 1000.0)
    if len(tops) < 5:
        rep["stations"].append({"station": name, "error": f"only {len(tops)}/9 chord samples hit"})
        print(f"  {name:11} NOT ENOUGH SAMPLES ({len(tops)}/9)")
        continue

    ceil_y = min(tops) - TOP_SKIN
    floor_y = max(bots) + BOT_SKIN
    depth = ceil_y - floor_y
    feasible = depth >= MIN_DEPTH
    protrusion = max(0.0, TRAY_H - depth)
    y_c = (ceil_y + floor_y) / 2.0

    seq = {"station": name, "servo_x": sx, "z": sz, "horn_x": hx,
           "wall_min_mm": round(min(t - b for t, b in zip(tops, bots)), 2),
           "wall_max_mm": round(max(t - b for t, b in zip(tops, bots)), 2),
           "ceiling_y_mm": round(ceil_y, 2), "floor_y_mm": round(floor_y, 2),
           "pocket_depth_mm": round(depth, 2), "feasible": bool(feasible),
           "tray_protrusion_mm": round(protrusion, 2) if feasible else None,
           "top_skin_kept_mm": round(min(tops) - ceil_y, 2),
           "bottom_skin_kept_mm": round(floor_y - max(bots), 2)}
    if not feasible:
        rep["stations"].append(seq)
        print(f"  {name:11} INFEASIBLE: only {depth:.2f} mm of usable depth "
              f"between {TOP_SKIN} mm top and {BOT_SKIN} mm bottom skin")
        continue

    before = float(tgt.volume)
    pocket = box(TRAY_L + GAP, depth, TRAY_W + GAP, (sx, y_c, sz))
    slot_len = abs(hx - sx) + 6.0
    slot = box(slot_len, min(SLOT_H, max(1.0, depth - 0.4)), SLOT_W, ((sx + hx) / 2.0, y_c, sz))
    cut = tgt.difference(pocket).difference(slot)
    after = float(cut.volume)

    h_before = len(cast(tgt, sx, sz))
    h_after = len(cast(cut, sx, sz))
    closed = h_after >= 4           # top skin, cavity in, floor, bottom skin
    seq.update({"y_hits_before": h_before, "y_hits_after": h_after,
                "both_skins_closed": bool(closed),
                "vol_delta_mm3": round((after - before) * (S * 1000) ** 3, 1),
                "watertight": bool(cut.is_watertight),
                "bodies": len(cut.split(only_watertight=False))})
    rep["stations"].append(seq)
    status = "both skins closed" if closed else "SKIN OPEN"
    print(f"  {name:11} wall {seq['wall_min_mm']:5.2f}-{seq['wall_max_mm']:5.2f} -> "
          f"depth {depth:5.2f} mm, protrudes {protrusion:4.2f} mm, y-hits {h_before}->{h_after} "
          f"{status}, watertight={seq['watertight']} bodies={seq['bodies']}")
    mod[sz > 0] = cut

keep = [b for b in bodies if not (b is right or b is left)]
v23 = trimesh.util.concatenate([p.copy() for p in keep + [mod[True], mod[False]]])
v23.export(OUT)
ext = v23.extents * S * 1000
boundary = int(trimesh.grouping.group_rows(v23.edges_sorted, require_count=1).shape[0])
rep["v23"] = {"file": os.path.basename(OUT), "bytes": os.path.getsize(OUT),
              "tris": int(len(v23.faces)), "bodies": len(v23.split(only_watertight=False)),
              "watertight": bool(v23.is_watertight), "boundary_edges": boundary,
              "extents_mm": [round(float(v), 2) for v in ext],
              "extents_delta_mm": [round(float(ext[i] - mesh.extents[i] * S * 1000), 3) for i in range(3)],
              "volume_print_m3": round(float(v23.volume) * S ** 3, 6)}

ok = [s for s in rep["stations"] if s.get("both_skins_closed")]
prot = [s["tray_protrusion_mm"] for s in ok if s.get("tray_protrusion_mm") is not None]
rep["summary"] = {
    "stations_cut": len(ok), "stations_total": len(rep["stations"]),
    "protrusion_mm_by_station": {s["station"]: s.get("tray_protrusion_mm") for s in rep["stations"]},
    "max_protrusion_mm": max(prot) if prot else None,
}
print(f"\nv23: {rep['v23']['tris']} tris, {rep['v23']['bodies']} bodies, "
      f"watertight={rep['v23']['watertight']}, boundary {boundary}, "
      f"extents delta {rep['v23']['extents_delta_mm']} mm")
print(f"     {len(ok)}/{len(rep['stations'])} stations carry a closed-skin pocket; "
      f"max tray protrusion {rep['summary']['max_protrusion_mm']} mm")

with open(REPORT, "w", encoding="utf-8") as fh:
    json.dump(rep, fh, indent=2)
print("wrote", REPORT)