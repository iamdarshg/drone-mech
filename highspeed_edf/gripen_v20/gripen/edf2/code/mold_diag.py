"""Diagnose why the mould cavity coverage reads 0.108 instead of ~1.0.

Three independent questions, answered separately so a failure names itself:
  A. do the blade samples sit where the cavity was built (frame consistency)?
  B. is the grown cavity actually a solid that encloses the blade?
  C. does the half-clip plus the coverage indexing lose points?

Run on the smallest stage so it is quick.
"""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import mold_blade as M


def ray_hits(solid, p):
    from OCP.gp import gp_Pnt, gp_Dir, gp_Lin
    from OCP.IntCurvesFace import IntCurvesFace_ShapeIntersector
    inter = IntCurvesFace_ShapeIntersector()
    inter.Load(solid.wrapped, 1e-6)
    line = gp_Lin(gp_Pnt(float(p[0]), float(p[1]), float(p[2])),
                  gp_Dir(0.0, 0.0, 1.0))
    inter.Perform(line, 0.0, 1e6)
    return int(inter.NbPnt())


def main():
    k = 3
    stl = os.path.join(HERE, '..', 'geometry', 'stage%d_blade.stl' % k)
    mesh = M.load_mesh(stl)
    centre, axes = M.frame_of(mesh)
    samples, normals = M.surface_samples(mesh)
    sl = (samples - centre) @ axes

    print('mesh verts %d faces %d area %.1f mm2'
          % (len(mesh.vertices), len(mesh.faces), float(mesh.area)))
    print('local extent  x %.3f..%.3f  y %.3f..%.3f  z %.3f..%.3f'
          % (sl[:, 0].min(), sl[:, 0].max(), sl[:, 1].min(), sl[:, 1].max(),
             sl[:, 2].min(), sl[:, 2].max()))
    print('fraction of samples with z >= 0 : %.4f'
          % float(np.mean(sl[:, 2] >= 0)))

    # ---- A. is the OCC solid built from these same coordinates? -----------
    solid, v_local = M.to_local(mesh, centre, axes)
    dv = np.abs(v_local - (np.asarray(mesh.vertices) - centre) @ axes).max()
    print('A  |v_local - verts_local| max = %.3e mm  (frame consistent if ~0)'
          % dv)
    bb = solid.BoundingBox()
    print('A  solid bbox  x %.3f..%.3f  y %.3f..%.3f  z %.3f..%.3f'
          % (bb.xmin, bb.xmax, bb.ymin, bb.ymax, bb.zmin, bb.zmax))
    print('A  solid volume %.4f mm3  valid %s'
          % (float(solid.Volume()), bool(solid.isValid())))

    # ---- B. does the grown cavity enclose the blade? ---------------------
    cav, scale, per_axis = M.grown(solid, M.CLEARANCE_MM, v_local)
    print('B  scale %.6f  per-axis growth mm %s'
          % (scale, [round(x, 4) for x in per_axis]))
    print('B  cavity volume %.4f mm3  valid %s'
          % (float(cav.Volume()), bool(cav.isValid())))
    # a point at the centroid must be inside BOTH the blade and the cavity
    c0 = np.array([0.0, 0.0, 0.0])
    print('B  ray hits at centroid: blade %d  cavity %d'
          % (ray_hits(solid, c0), ray_hits(cav, c0)))
    # and a point far outside must be 0
    far = np.array([bb.xmax + 50.0, bb.ymax + 50.0, bb.zmax + 50.0])
    print('B  ray hits far outside: cavity %d  (must be 0)' % ray_hits(cav, far))

    rng = np.random.default_rng(1)
    sub = rng.choice(len(sl), size=min(300, len(sl)), replace=False)
    hits = np.array([ray_hits(cav, sl[i]) for i in sub])
    frac = float(np.mean(hits % 2 == 1))
    print('B  samples inside the FULL grown cavity : %.4f  (expect ~1.0)' % frac)
    print('B  hit-count histogram %s' % dict(zip(*np.unique(hits, return_counts=True))))

    # ---- C. does the half-clip lose points? ------------------------------
    halves = {u: M.build_half(mesh, centre, axes, u) for u in (True, False)}
    for u in (True, False):
        h = halves[u]
        cb = h['cavity'].BoundingBox()
        print('C  %-5s cavity bbox z %.4f..%.4f  vol %.4f'
              % ('upper' if u else 'lower', cb.zmin, cb.zmax,
                 float(h['cavity'].Volume())))
        side = sl[:, 2] >= 0 if u else sl[:, 2] <= 0
        s2 = rng.choice(np.where(side)[0], size=min(150, int(side.sum())),
                        replace=False)
        # the code under test MIRRORS the point; the honest test does not
        mirrored = np.mean([ray_hits(h['cavity'], sl[i] * np.array([1, 1, -1 if not u else 1])) % 2 == 1 for i in s2])
        honest = np.mean([ray_hits(h['cavity'], sl[i]) % 2 == 1 for i in s2])
        print('C  %-5s samples on its own side %d   mirrored-point %.4f   '
              'honest-point %.4f' % ('upper' if u else 'lower', len(s2),
                                     mirrored, honest))

    print()
    print('C  the shipped coverage_check mirrors the POINT for the lower half')
    print('   while the lower cavity is not a mirror of the upper; it is the')
    print('   same cavity clipped to z <= 0.  An honest test uses the point as-is.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
