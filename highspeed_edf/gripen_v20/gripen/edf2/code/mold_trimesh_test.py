"""Independent verdict: does the scaled-up cavity really enclose the blade?

The OCC route used in mold_blade gives self-contradictory answers (a point moved
OUTWARD by 0.10 mm reads MORE inside than a point on the surface). Both OCC
oracles traverse the same B-rep, which is built from 3102 individual triangle
faces -- legal enough for Volume(), not trustworthy for ray parity.

So this test does not use OCC at all. It uses trimesh's ray-casting
`contains` on the SCALED TRIANGLE MESH, which is constructed by scaling the
vertices directly. That makes it an independent instrument on the same question.

Three sets of points, all objective:
  blade vertices                -> must be INSIDE the cavity (enclosure)
  blade vertices pushed out 0.30 -> must be OUTSIDE (the cavity is only 0.05/side)
  points far outside the bbox    -> must be OUTSIDE (negative control)

A uniform scale about the centroid is NOT guaranteed to enclose a non-convex
body, so set 1 is a genuine question and not a formality.
"""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import mold_blade as M


def classify_trimesh(mesh_scaled, pts):
    return np.asarray(mesh_scaled.contains(pts), dtype=bool)


def main():
    for k in (1, 2, 3):
        stl = os.path.join(HERE, '..', 'geometry', 'stage%d_blade.stl' % k)
        mesh = M.load_mesh(stl)
        v = np.asarray(mesh.vertices, dtype=np.float64)
        f = np.asarray(mesh.faces, dtype=np.int64)
        centre, axes = M.frame_of(mesh)

        lo, hi = v.min(axis=0), v.max(axis=0)
        ext = hi - lo
        thin = float(ext.min())
        s = 1.0 + 2.0 * M.CLEARANCE_MM / thin
        c = v.mean(axis=0)

        import trimesh
        cav = trimesh.Trimesh(vertices=c + (v - c) * s, faces=f, process=False)
        print('stage %d  scale %.6f  thin extent %.3f mm  growth/side %.4f mm'
              % (k, s, thin, thin * (s - 1.0) / 2.0))

        # 1. enclosure of the original surface
        inside = classify_trimesh(cav, v)
        print('   blade vertices inside cavity      : %.4f  (%d of %d)'
              % (inside.mean(), int(inside.sum()), len(v)))

        # 2. a point 0.30 mm further out must be outside
        nrm = np.asarray(mesh.vertex_normals, dtype=np.float64)
        out = v + nrm * 0.30
        out_inside = classify_trimesh(cav, out)
        print('   verts +0.30 mm outside, inside    : %.4f  (must be low)'
              % out_inside.mean())

        # 3. negative control: far away
        far = v.mean(axis=0) + np.array([500.0, 500.0, 500.0])
        foo = classify_trimesh(cav, far[None, :])
        print('   far point inside                  : %s  (must be False)'
              % bool(foo[0]))

        # 4. AND the inverse: which cavity points fall outside the blade after
        #    shrinking back -- an independent handle on the same defect
        cavity_only = ~classify_trimesh(mesh, c + (v - c) * s)
        print('   scaled verts outside ORIGINAL     : %.4f  (expect ~1.0 for a '
              'true offset, this is the scale artefact)'
              % cavity_only.mean())
        print()
    return 0


if __name__ == '__main__':
    sys.exit(main())