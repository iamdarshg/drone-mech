"""Which classifier tells the truth about a point inside a tessellated solid?

Two candidate oracles on the SAME geometry:
  (1) ray parity, as shipped in mold_blade._point_in_solid
  (2) BRepClass3d_SolidClassifier, which is OCC's own solid classifier

Ground truth is constructed, not assumed: a point is inside a convex solid built
as a box, and for the real cavity we test points displaced inward along the
surface normal by a known distance, plus points displaced OUTWARD by the same
distance. A correct oracle must accept one set and reject the other.
"""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import mold_blade as M


def classify_brep(solid, p, tol=1e-6):
    from OCP.gp import gp_Pnt
    from OCP.BRepClass3d import BRepClass3d_SolidClassifier
    from OCP.TopAbs import TopAbs_IN
    c = BRepClass3d_SolidClassifier(solid.wrapped, gp_Pnt(*map(float, p)), tol)
    return c.State() == TopAbs_IN


def main():
    import cadquery as cq
    # ---- control: an analytic box, where inside/outside is not in doubt -----
    box = cq.Workplane("XY").box(10.0, 10.0, 10.0).val()
    cases = [(np.array([0.0, 0.0, 0.0]), True),        # centre
             (np.array([4.9, 4.9, 4.9]), True),        # near a corner, in
             (np.array([5.5, 0.0, 0.0]), False),       # past a face, out
             (np.array([6.0, 6.0, 6.0]), False)]       # past a corner, out
    print('CONTROL box 10mm')
    for p, want in cases:
        got_ray = M._point_in_solid(box, p)
        got_brep = classify_brep(box, p)
        print('  %-18s want %-5s ray %-5s brep %-5s  %s'
              % (np.array2string(p, precision=1), want, got_ray, got_brep,
                 'ok' if got_brep == want else 'BREP WRONG'))

    # ---- the real part ----------------------------------------------------
    stl = os.path.join(HERE, '..', 'geometry', 'stage3_blade.stl')
    mesh = M.load_mesh(stl)
    centre, axes = M.frame_of(mesh)
    solid, v_local = M.to_local(mesh, centre, axes)
    cav, scale, per_axis = M.grown(solid, M.CLEARANCE_MM, v_local)
    print('\nREAL stage 3: cavity is blade grown %.3f mm on the thin axis'
          % (per_axis[2] / 2.0))

    samples, normals = M.surface_samples(mesh)
    sl = (samples - centre) @ axes
    nl = normals @ axes
    n = np.linalg.norm(nl, axis=1, keepdims=True)
    nl = nl / np.where(n > 0, n, 1.0)
    rng = np.random.default_rng(3)
    pick = rng.choice(len(sl), size=200, replace=False)

    for label, delta in (('inside  (blade+0.02)', -0.02),
                         ('on the blade      ', 0.0),
                         ('outside (blade+0.10)', +0.10)):
        pts = sl[pick] - nl[pick] * delta
        # inward along -normal when delta is negative
        r_ray = np.mean([M._point_in_solid(cav, p) for p in pts])
        r_brep = np.mean([classify_brep(cav, p) for p in pts])
        print('  %s  ray %.3f   brep %.3f' % (label, r_ray, r_brep))

    print('\nREAD: the cavity encloses the blade, so "inside" must be ~1.00 and')
    print('"outside by 0.10 mm" must be ~0.00. The cavity grows only 0.05 mm per')
    print('side, so the 0.10 mm row is the discriminator, not the 0.02 mm row.')
    return 0


if __name__ == '__main__':
    sys.exit(main())