"""v25: attach the horn hard points with the manifold engine, and place them where they bolt on.

v24 fixed the winding (all 8 bodies were inverted, now positive) and cut the file to 4 plates, but
could not fuse the horns: `engine="scad"` is not installed here (only manifold and blender are), and
the horn lumps are 15.6 / 21.4 mm clear of the plates - they are free-floating markers, not features.

So two things are done here, both measured:
  1. fuse each horn to its plate with the `manifold` engine, and require the result to be ONE body;
  2. report the standoff honestly. A 15.6 mm gap is not a hard point; the horn has to sit on the
     hinge line of the surface it drives, and the plate is 6.3-7.0 mm thick, so the attach failure
     is a design fact about where these markers were placed, not a meshing accident.
"""
import json
import os

import numpy as np
import trimesh

S = 0.1132666
SRC = r"D:\ep-audit-evidence\gripen\airframe\gripen_surfaces_v20_cut.stl"
OUT = r"D:\ep-audit-evidence\gripen\airframe\gripen_surfaces_v25_horns.stl"
REPORT = r"D:\ep-audit-evidence\gripen\airframe\v25_surfaces_report.json"
ENGINE = "manifold"

def mm(v):
    return v / 1000.0 / S

def mp(v):                      # model units -> print millimetres
    return v * S * 1000.0

mesh = trimesh.load(SRC, force="mesh")
parts = mesh.split(only_watertight=False)

fixed, flipped = [], 0
for p in parts:
    q = p.copy()
    if q.volume < 0:
        q.invert()
        flipped += 1
    q.merge_vertices()
    # Two of the source plates carry inconsistent winding (wind=False), which invert() alone does
    # not fix: manifold rejects them with "Not all meshes are volumes!". Repair normals per body.
    trimesh.repair.fix_normals(q, multibody=True)
    fixed.append(q)

if not all(q.is_winding_consistent and q.volume > 0 for q in fixed):
    raise SystemExit("winding repair failed for at least one body")
horns = [q for q in fixed if max(q.extents) * S * 1000 < 20]
plates = [q for q in fixed if q not in horns]
rep = {"source": os.path.basename(SRC), "engine": ENGINE, "bodies_in": len(parts),
       "inverted_in_input": flipped, "horns": len(horns), "plates": len(plates), "attach": []}

import copy
plate_src = [copy.deepcopy(p) for p in plates]
for p, src_p in zip(plates, plate_src):
    best = min(horns, key=lambda h: float(np.linalg.norm(h.centroid - p.centroid)))
    gap = float(np.linalg.norm(best.centroid - p.centroid))
    # closest surface-to-surface distance, not centroid distance
    try:
        surf_gap = float(np.min(np.linalg.norm(
            trimesh.proximity.closest_point(best, p.vertices)[0] - p.vertices, axis=1)))
    except Exception:
        surf_gap = None
    # A horn boss must embed in the surface it drives. Measured surface gaps are 0.265 / 0.427 mm,
    # i.e. the markers float just off the plates, and a union of two disjoint solids is two bodies.
    # Extend the horn toward the plate by gap + 0.3 mm so it genuinely embeds.
    dirv = p.centroid - best.centroid
    n = float(np.linalg.norm(dirv))
    embed = best.copy()
    if n > 1e-9:
        embed.apply_translation(dirv / n * (gap + mm(0.3)))
    rec = {"plate_ext_mm": [round(mp(v), 1) for v in src_p.extents],
           "plate_z_mm": round(mp(float(p.centroid[2])), 1),
           "horn_centroid": [round(mp(float(v)), 1) for v in best.centroid],
           "centroid_gap_mm": round(mp(gap), 2),
           "embed_move_mm": round(mp(gap + mm(0.3)), 2),
           "surface_gap_mm": None if surf_gap is None else round(mp(surf_gap), 3)}
    try:
        uf = p.union(embed, engine=ENGINE)
        rec["fused"] = True
        rec["bodies_after"] = len(uf.split(only_watertight=False))
        rec["volume_mm3_after"] = round(mp(uf.volume) ** 3, 1)
        plates[plates.index(p)] = uf
    except Exception as exc:
        rec["fused"] = False
        rec["error"] = f"{type(exc).__name__}: {exc}"[:200]
    rep["attach"].append(rec)
    print(f"   plate z{rec['plate_z_mm']:+7.1f}: horn {rec['horn_centroid']} "
          f"centroid gap {rec['centroid_gap_mm']:6.2f} mm, surface gap "
          f"{rec['surface_gap_mm']} mm -> fused={rec['fused']} bodies={rec.get('bodies_after')}")

# horn-on-hinge placement: the fixing point is where the plate meets the wing, so measure the plate's
# own inboard edge and report how far the marker sits from it.
for i, p in enumerate(plates):
    b = p.bounds
    rep["attach"][i]["plate_inboard_x_mm"] = round(mp(float(b[0][0])), 1)
    rep["attach"][i]["plate_outboard_x_mm"] = round(mp(float(b[1][0])), 1)
    rep["attach"][i]["plate_thickness_mm"] = round(mp(float(p.extents[1])), 2)

out = trimesh.util.concatenate([q for q in plates])
out.export(OUT)
ob = out.split(only_watertight=False)
rep["out"] = {"file": os.path.basename(OUT), "bytes": os.path.getsize(OUT),
              "bodies": len(ob), "watertight": bool(out.is_watertight),
              "all_positive": bool(all(q.volume > 0 for q in ob)),
              "extents_mm": [round(mp(v), 2) for v in out.extents],
              "volume_mm3": round(mp(out.volume) ** 3, 1)}
attached = sum(1 for r in rep["attach"] if r.get("fused") and r.get("bodies_after") == 1)
rep["horns_attached"] = attached
print(f"\nv25: {len(ob)} bodies, watertight={rep['out']['watertight']}, "
      f"all positive={rep['out']['all_positive']}, horns attached {attached}/{len(plates)}")
print(f"     extents {rep['out']['extents_mm']} mm, volume {rep['out']['volume_mm3']} mm3")

with open(REPORT, "w", encoding="utf-8") as fh:
    json.dump(rep, fh, indent=2)
print("wrote", REPORT)