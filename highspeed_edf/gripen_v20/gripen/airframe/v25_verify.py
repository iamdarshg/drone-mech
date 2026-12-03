"""Verify v25 by volume accounting: each body must gain material, and the gain must be LESS than
the horn's own volume, which is only possible if the horn overlaps the plate (real fusion).

A gap-free union of disjoint solids would gain exactly the horn volume and stay two bodies; a
fabricated "fused" triangle soup would gain nothing. So the test has a direction.
"""
import json

import trimesh

S = 0.1132666
SRC = r"D:\ep-audit-evidence\gripen\airframe\gripen_surfaces_v20_cut.stl"
OUT = r"D:\ep-audit-evidence\gripen\airframe\gripen_surfaces_v25_horns.stl"
REP = r"D:\ep-audit-evidence\gripen\airframe\v25_verification.json"

def mp(v):
    return v * (S * 1000) ** 3

src = trimesh.load(SRC, force="mesh").split(only_watertight=False)
out = trimesh.load(OUT, force="mesh").split(only_watertight=False)

plates_src = sorted([b for b in src if max(b.extents) * S * 1000 > 20], key=lambda b: -abs(b.volume))
horns_src = [b for b in src if max(b.extents) * S * 1000 < 20]
horn_vol = sum(abs(mp(b.volume)) for b in horns_src) / len(horns_src)
plates_out = sorted(out, key=lambda b: -b.volume)

rows = []
for i, (a, b) in enumerate(zip(plates_src, plates_out)):
    v_a, v_b = abs(mp(a.volume)), abs(mp(b.volume))
    gain = v_b - v_a
    rows.append({"plate": i, "src_mm3": round(v_a, 1), "out_mm3": round(v_b, 1),
                 "gain_mm3": round(gain, 1), "horn_mm3": round(horn_vol, 1),
                 "overlap_mm3": round(horn_vol - gain, 1),
                 "fused": bool(gain > 0 and gain < horn_vol),
                 "positive": bool(b.volume > 0), "watertight": bool(b.is_watertight)})

ok = all(r["fused"] and r["positive"] and r["watertight"] for r in rows)
rep = {"horn_volume_mm3": round(horn_vol, 1), "rows": rows,
       "bodies_in": len(src), "bodies_out": len(out),
       "all_fused": ok,
       "winding_fixed": all(b.volume > 0 for b in out),
       "out_watertight": bool(all(b.is_watertight for b in out))}
for r in rows:
    print(f"  plate {r['plate']}: {r['src_mm3']:9.1f} -> {r['out_mm3']:9.1f} mm3 "
          f"(+{r['gain_mm3']:6.1f}, horn {r['horn_mm3']:.1f}, overlap {r['overlap_mm3']:5.1f}) "
          f"fused={r['fused']} positive={r['positive']} watertight={r['watertight']}")
print(f"bodies {len(src)} -> {len(out)}; all four horns fused: {ok}")

with open(REP, "w", encoding="utf-8") as fh:
    json.dump(rep, fh, indent=2)
print("wrote", REP)