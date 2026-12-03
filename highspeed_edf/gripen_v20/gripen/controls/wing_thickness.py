"""Local wing thickness at any (x, z) station, by ray casting through a watertight body.

The polygon-section approach was wrong twice over: `to_2D()` returns coordinates in its own frame
(so a model-space x queried against a 2D polygon missed every time), and a chordwise line
intersection needs the transform applied. Ray casting has no frame to get wrong: fire a ray down the
thickness axis from outside the body and measure the gap between the first two hits.
"""
import json
import math
import os

import numpy as np
import trimesh

S = 0.1132666

def thickness_at(body, x_mm, z_mm):
    """Return local thickness in mm at a point given in PRINT millimetres."""
    x = x_mm / 1000.0 / S
    z = z_mm / 1000.0 / S
    lo, hi = body.bounds
    origin = np.array([[x, hi[1] + 1.0, z]])
    direction = np.array([[0.0, -1.0, 0.0]])
    locs, idx_ray, idx_tri = body.ray.intersects_location(
        ray_origins=origin, ray_directions=direction, multiple_hits=True)
    if len(locs) < 2:
        return None
    ys = np.sort(locs[:, 1])[::-1]
    # the skin is thin, so take the outermost pair that is a genuine entry/exit
    t = ys[0] - ys[1]
    return float(t * S * 1000.0), [float(v) for v in (ys[0], ys[1])]

if __name__ == "__main__":
    stl = r"D:\ep-audit-evidence\gripen\airframe\gripen_solid_v20_cut.stl"
    mesh = trimesh.load(stl, force="mesh")
    wings = [b for b in mesh.split(only_watertight=False)
             if 4.0 < b.extents[0] < 6.0 and 0.2 < b.extents[1] < 0.6 and 2.5 < b.extents[2] < 4.0]
    right = max(wings, key=lambda w: w.bounds[1][2])
    print(f"right wing z {right.bounds[0][2]*S*1000:.1f} .. {right.bounds[1][2]*S*1000:.1f} mm, "
          f"x {right.bounds[0][0]*S*1000:.1f} .. {right.bounds[1][0]*S*1000:.1f} mm")
    for x_mm in (380, 400, 420, 440, 460, 480):
        for z_mm in (344.0, 179.0):
            r = thickness_at(right, x_mm, z_mm)
            print(f"  x {x_mm:4.0f} z {z_mm:+6.1f} mm -> " +
                  (f"{r[0]:5.2f} mm" if r else "no hit"))