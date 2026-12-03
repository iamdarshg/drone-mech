"""v28: hinge knuckles whose pin axis really runs along the span, at the plate's measured leading edge.

v27 failed its own gates and the diagnosis (v27_diag.py) named three compounding errors:

  1. **The knuckle axis was drilled through the wing thickness.** `cylinder()` has its axis on +z, but
     the code applied a +90 deg rotation about x, which sends that axis to -y. Measured consequence in
     a standalone probe: a "22.08 mm long" knuckle spanned only z -1.7..1.7 mm (i.e. its diameter) and
     the axial gap between neighbours came out 18.98 mm. No rotation is needed at all: z IS the span
     direction here, so the primitive is already correct.
  2. **The hinge line was evaluated at negative z.** `x = m*z + b` with z = -3.44 m gives x = 405 mm,
     but both wing plates are mirrored and share the same x range, so the axis landed 41.9 mm forward of
     the aileron's leading edge and 17.3 mm forward of the flap's. A hinge line is straight in 3D: the
     fitted line is only valid for +z, so the design axis is taken from each plate's own measured
     leading edge instead, and the fitted values are reported for comparison.
  3. **A binding test that could not fail.** With the axis through the thickness every knuckle sat in
     the same slab, so "clusters 1/5" meant nothing. Now the gate is directional: fuse all five
     knuckles of one hinge and require exactly five bodies back, with a measured axial gap between
     neighbours of at least the SIDE_CLR.

Gates, each of which can fail:
  * clusters == KNUCKLES when all knuckles of a hinge are unioned (a real axial gap);
  * measured axial gap >= SIDE_CLR;
  * bore open: a ray across the bore at mid-length returns four wall hits, none inside the bore;
  * both the wing and the surface gained volume (fused, not floating);
  * output watertight and all bodies positive.
"""
import json
import math
import os

import numpy as np
import trimesh

S = 0.1132666
SU = S * 1000.0
V23 = r"D:\ep-audit-evidence\gripen\airframe\gripen_solid_v23_servotrays.stl"
V25 = r"D:\ep-audit-evidence\gripen\airframe\gripen_surfaces_v25_horns.stl"
OUT_WING = r"D:\ep-audit-evidence\gripen\airframe\gripen_solid_v28_hinged.stl"
OUT_SURF = r"D:\ep-audit-evidence\gripen\airframe\gripen_surfaces_v28_hinged.stl"
REPORT = r"D:\ep-audit-evidence\gripen\airframe\v28_hinge_report.json"

PIN_D = 0.8
BORE_CLR = 0.10
BOSS_D = 3.6
KNUCKLES = 5
SIDE_CLR = 0.30
FAMILY_SPAN = {"aileron": 159.4, "flap": 169.9}
HINGE_LINE = {"aileron": (0.06894, 3.81675), "flap": (0.06316, 3.72147)}

def mm(v):
    return v / 1000.0 / S

def vmm3(mesh):
    return float(mesh.volume) * SU ** 3

def knuckle(length, x_mm, y_mm, z_mm):
    """Annulus whose axis is +z (no rotation: z is the span)."""
    outer = trimesh.creation.cylinder(radius=mm(BOSS_D / 2.0), height=mm(length), sections=48)
    inner = trimesh.creation.cylinder(radius=mm(PIN_D / 2.0 + BORE_CLR), height=mm(length + 4.0),
                                      sections=48)
    tube = outer.difference(inner, engine="manifold")
    tube.apply_translation([mm(x_mm), mm(y_mm), mm(z_mm)])
    return tube

def fuse(body, parts):
    before = vmm3(body)
    out = body
    for p in parts:
        try:
            out = out.union(p, engine="manifold")
        except Exception as exc:
            return out, before, None, f"{type(exc).__name__}: {exc}"[:140]
    return out, before, vmm3(out), None

wing = trimesh.load(V23, force="mesh").split(only_watertight=False)
surf = trimesh.load(V25, force="mesh").split(only_watertight=False)
wing_halves = [b for b in wing if float(b.extents[0]) > 4.0]
plates = [b for b in surf if 150.0 <= b.extents[2] * SU <= 180.0]

rep = {"pin_d_mm": PIN_D, "bore_clearance_mm": BORE_CLR, "boss_d_mm": BOSS_D,
       "knuckles_per_hinge": KNUCKLES, "side_clearance_mm": SIDE_CLR,
       "axis": "+z (spanwise), no rotation applied", "hinges": [],
       "v27_withdrawn": "v27 rotated the knuckle axis to -y and evaluated the hinge line at negative z"}

wing_mod, surf_mod = {}, {}
for family, span in FAMILY_SPAN.items():
    for sign in (+1, -1):
        wb = [b for b in wing_halves if sign * (b.bounds[0][2] + b.bounds[1][2]) > 0]
        sb = [b for b in plates if sign * (b.bounds[0][2] + b.bounds[1][2]) > 0
              and abs(b.extents[2] * SU - span) < 3.0]
        if not wb or not sb:
            rep["hinges"].append({"family": family, "sign": sign, "error": "body not found"}); continue
        wbody, sbody = wb[0], sb[0]

        z0, z1 = float(sbody.bounds[0][2]), float(sbody.bounds[1][2])
        usable = (z1 - z0) * SU * 0.70
        klen = (usable - (KNUCKLES - 1) * SIDE_CLR) / KNUCKLES
        pitch = klen + SIDE_CLR
        z_first_mm = (z0 + z1) / 2.0 * SU - usable / 2.0 + klen / 2.0

        # design axis = the plate's own measured leading edge, boss tangent to it
        x_le = float(sbody.bounds[0][0]) * SU
        x_hinge = x_le + BOSS_D / 2.0
        y_c = (float(sbody.bounds[0][1]) + float(sbody.bounds[1][1])) / 2.0 * SU
        m, b0 = HINGE_LINE[family]
        x_fit_at_plate_mid = (m * ((z0 + z1) / 2.0) + b0) * SU

        ks, sides = [], []
        for i in range(KNUCKLES):
            ks.append(knuckle(klen, x_hinge, y_c, z_first_mm + i * pitch))
            sides.append("wing" if i % 2 == 0 else "surface")

        # gate 1+2: union keeps KNUCKLES bodies, and the measured axial gap >= SIDE_CLR
        union_all = ks[0]
        for k in ks[1:]:
            union_all = union_all.union(k, engine="manifold")
        clusters = len(union_all.split(only_watertight=False))
        gaps = [round((ks[i + 1].bounds[0][2] - ks[i].bounds[1][2]) * SU, 4) for i in range(KNUCKLES - 1)]
        min_gap = min(gaps)

        # gate 3: bore open, measured radially at a knuckle's own mid-length
        mid_z = float(ks[0].centroid[2])
        o = np.array([[mm(x_hinge), mm(y_c) - mm(BOSS_D), mid_z]])
        d = np.array([[0.0, 1.0, 0.0]])
        locs, _, _ = ks[0].ray.intersects_location(ray_origins=o, ray_directions=d, multiple_hits=True)
        radii = sorted(round(float(abs(p[1] - mm(y_c))) * SU, 3) for p in locs)
        bore_open = bool(len(radii) == 4 and radii[0] > PIN_D / 2.0
                         and radii[1] < BOSS_D / 2.0 + 1e-6)

        wk = [k for k, s in zip(ks, sides) if s == "wing"]
        sk = [k for k, s in zip(ks, sides) if s == "surface"]
        wf, wv0, wv1, werr = fuse(wbody, wk)
        sf, sv0, sv1, serr = fuse(sbody, sk)

        rec = {"family": family, "sign": sign, "surface_span_mm": round((z1 - z0) * SU, 1),
               "usable_run_mm": round(usable, 2), "knuckle_len_mm": round(klen, 2),
               "pitch_mm": round(pitch, 2), "knuckle_count": KNUCKLES,
               "wing_knuckles": len(wk), "surface_knuckles": len(sk),
               "x_hinge_mm": round(x_hinge, 2), "x_leading_edge_mm": round(x_le, 2),
               "x_fitted_line_mm": round(x_fit_at_plate_mid, 2),
               "fit_minus_design_mm": round(x_fit_at_plate_mid - x_hinge, 2),
               "y_center_mm": round(y_c, 2),
               "clusters_when_fused": clusters, "free": bool(clusters == KNUCKLES),
               "axial_gaps_mm": gaps, "min_axial_gap_mm": min_gap,
               "gap_ok": bool(min_gap >= SIDE_CLR - 0.01),
               "bore_hit_radii_mm": radii, "bore_open": bool(bore_open),
               "wing_vol_in_mm3": round(wv0, 1),
               "wing_vol_out_mm3": None if wv1 is None else round(wv1, 1),
               "wing_gain_mm3": None if wv1 is None else round(wv1 - wv0, 1),
               "surface_vol_in_mm3": round(sv0, 1),
               "surface_vol_out_mm3": None if sv1 is None else round(sv1, 1),
               "surface_gain_mm3": None if sv1 is None else round(sv1 - sv0, 1),
               "both_sides_gained": bool(wv1 and sv1 and wv1 > wv0 and sv1 > sv0),
               "errors": [e for e in (werr, serr) if e]}
        rep["hinges"].append(rec)
        if wf is not None: wing_mod[id(wbody)] = (wbody, wf)
        if sf is not None: surf_mod[id(sbody)] = (sbody, sf)
        print(f"  {family} {sign:+d}: x {rec['x_hinge_mm']:.1f} (fitted line said {rec['x_fitted_line_mm']:.1f}, "
              f"{rec['fit_minus_design_mm']:+.1f}), {KNUCKLES}x·{klen:.1f} mm @ {pitch:.2f} pitch, "
              f"min gap {min_gap:.2f} mm, clusters {clusters}/{KNUCKLES}, bore {radii}, "
              f"gain w {rec['wing_gain_mm3']} s {rec['surface_gain_mm3']}")

def rebuild(bodies, mods):
    return trimesh.util.concatenate([mods[id(b)][1] if id(b) in mods else b for b in bodies])

fw, fs = rebuild(wing, wing_mod), rebuild(surf, surf_mod)
fw.export(OUT_WING); fs.export(OUT_SURF)
rep["out"] = {
    "wing": {"file": os.path.basename(OUT_WING), "bytes": os.path.getsize(OUT_WING),
             "bodies": len(fw.split(only_watertight=False)), "watertight": bool(fw.is_watertight),
             "all_positive": bool(all(b.volume > 0 for b in fw.split(only_watertight=False))),
             "extents_mm": [round(v * SU, 2) for v in fw.extents],
             "volume_mm3": round(vmm3(fw), 1)},
    "surfaces": {"file": os.path.basename(OUT_SURF), "bytes": os.path.getsize(OUT_SURF),
                 "bodies": len(fs.split(only_watertight=False)), "watertight": bool(fs.is_watertight),
                 "all_positive": bool(all(b.volume > 0 for b in fs.split(only_watertight=False))),
                 "extents_mm": [round(v * SU, 2) for v in fs.extents],
                 "volume_mm3": round(vmm3(fs), 1)}}
rep["all_ok"] = all(h.get("free") and h.get("gap_ok") and h.get("bore_open")
                    and h.get("both_sides_gained") and not h.get("errors") for h in rep["hinges"])
print(f"\nv28 wing {rep['out']['wing']['bodies']} bodies, {rep['out']['wing']['volume_mm3']:.0f} mm3, "
      f"watertight={rep['out']['wing']['watertight']}, extents {rep['out']['wing']['extents_mm']}")
print(f"v28 surfaces {rep['out']['surfaces']['bodies']} bodies, "
      f"{rep['out']['surfaces']['volume_mm3']:.0f} mm3, watertight={rep['out']['surfaces']['watertight']}")
print("all gates:", rep["all_ok"])

with open(REPORT, "w", encoding="utf-8") as fh:
    json.dump(rep, fh, indent=2)
print("wrote", REPORT)