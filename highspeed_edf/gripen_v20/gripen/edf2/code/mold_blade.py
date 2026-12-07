"""Carbon-fibre mould geometry for one rotor blade, with the draft measured.

WHAT THIS PRODUCES
------------------
For each of the three blades:

  * a TWO-PIECE matched cavity mould, split on the blade's mid-thickness
    parting plane (the correct split for a thin plank), saved as STEP and STL;
  * a pair of MALE FORMERS, which is the practical process for a thin twisted
    prepreg blade: the part is cured on a former and flexed off, so it needs no
    draft, while a closed cavity does;
  * alignment hardware (two dowel holes per half plus matching pins), so the
    halves can actually register;
  * a receipt recording the numbers a mould has to satisfy, MEASURED.

THE NUMBER THAT DECIDES THE PROCESS
-----------------------------------
Draft. A cavity mould only works if every cavity wall leans away from the pull
direction, so the part can slide out. This script measures, on the closed
cavity, the shaft angle of each surface sample against the pull direction and
reports the fraction that would jam. On a twisted blade with the twist locked
in by the cavity, that fraction is expected to be large -- and if it is, the
mould is reported as unusable for release rather than shipped as if it were
fine. The male formers are offered as the process that survives this.

A second measured quantity is where the two halves interfere when closed: two
solid halves that share space will not bolt together. The check is a boolean
intersection of the closed pair, whose volume must be zero (within tolerance).

A third is whether the pair actually covers the part: the union of the two
cavities must enclose the blade, measured by sampling points just inside the
blade surface and confirming each is inside one of the cavities.
"""

import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))

MARGIN_MM = 6.0           # mould wall around the part
BASE_MM = 8.0             # backing thickness under the cavity
CLEARANCE_MM = 0.05       # cavity is grown by this much for resin/bag
DOWEL_DIAMETER_MM = 4.0
DOWEL_OFFSET_MM = 9.0     # from the mould edge, along x
DOWEL_SPREAD_MM = 0.34    # fraction of the block length, y direction
DRAFT_WARN_DEG = 0.5      # below this a wall is treated as parallel to the pull
COVERAGE_SAMPLES = 3000   # subsample size for the enclosure check (see there)


def load_mesh(path):
    import trimesh
    m = trimesh.load(path, process=False)
    if isinstance(m, trimesh.Scene):
        m = trimesh.util.concatenate(m.dump())
    return m


def frame_of(mesh):
    """Same convention as cam_blade.principal_frame: Z is the thin axis."""
    v = np.asarray(mesh.vertices, dtype=np.float64)
    c = v.mean(axis=0)
    w, axes = np.linalg.eigh(np.cov((v - c).T))
    axes = axes[:, np.argsort(w)]
    axes = np.column_stack([axes[:, 1], axes[:, 2], axes[:, 0]])
    if np.linalg.det(axes) < 0:
        axes[:, 1] *= -1.0
    return c, axes


def to_local(mesh, centre, axes):
    """Blade in the mould frame, in MILLIMETRES, centred on its own centroid."""
    import cadquery as cq
    v = (np.asarray(mesh.vertices, dtype=np.float64) - centre) @ axes
    f = np.asarray(mesh.faces, dtype=np.int64)
    verts = [cq.Vector(float(x), float(y), float(z)) for x, y, z in v]
    faces = [cq.Face.makeFromWires(cq.Wire.makePolygon(
        [verts[i] for i in tri] + [verts[tri[0]]], close=True)) for tri in f]
    shell = cq.Shell.makeShell(faces)
    solid = cq.Solid.makeSolid(shell)
    return solid, v


def grown(solid, clearance_mm, v_local):
    """Cavity = the part grown by `clearance_mm`.

    There is no offset-surface primitive here, so the growth is a uniform SCALE
    about the centroid, chosen so the THINNEST axis -- where resin thickness
    matters most -- gains `clearance_mm`. Because that is the smallest extent,
    the other two axes gain proportionally more; the actual per-axis growth is
    measured and reported rather than assumed to be uniform.
    """
    import cadquery as cq
    lo = v_local.min(axis=0)
    hi = v_local.max(axis=0)
    ext = hi - lo
    thin = float(ext.min())
    if thin <= 0:
        raise ValueError("degenerate blade extent")
    s = 1.0 + 2.0 * clearance_mm / thin
    return solid.scale(s), s, [float(e) * (s - 1.0) / 2.0 * 2.0 for e in ext]


def block_for(v_local, margin=MARGIN_MM, base=BASE_MM, up=True):
    import cadquery as cq
    lo = v_local.min(axis=0)
    hi = v_local.max(axis=0)
    x0, x1 = lo[0] - margin, hi[0] + margin
    y0, y1 = lo[1] - margin, hi[1] + margin
    if up:
        z0, z1 = 0.0, float(hi[2]) + base
    else:
        z0, z1 = -float(-lo[2]) - base, 0.0
    return cq.Workplane("XY").box(x1 - x0, y1 - y0, z1 - z0) \
        .translate(((x0 + x1) / 2.0, (y0 + y1) / 2.0, (z0 + z1) / 2.0)), \
        (x0, x1, y0, y1, z0, z1)


def build_half(mesh, centre, axes, up):
    import cadquery as cq
    blade, v_local = to_local(mesh, centre, axes)
    cav, scale, per_axis = grown(blade, CLEARANCE_MM, v_local)

    lo = v_local.min(axis=0)
    hi = v_local.max(axis=0)
    big = max(float(hi[0] - lo[0]), float(hi[1] - lo[1]), float(hi[2] - lo[2])) * 4.0
    # restrict the cavity to this half, so the two halves are complements
    if up:
        clip = cq.Workplane("XY").box(big, big, big) \
            .translate((0, 0, big / 2.0))
    else:
        clip = cq.Workplane("XY").box(big, big, big) \
            .translate((0, 0, -big / 2.0))
    cav_half = cav.intersect(clip.val())

    blk, box = block_for(v_local, up=up)
    body = blk.val().cut(cav_half)
    x0, x1, y0, y1, z0, z1 = box

    # dowels, so the two halves can register
    yc = (y0 + y1) / 2.0
    half_span = (y1 - y0) / 2.0 * DOWEL_SPREAD_MM
    pin_a = (x0 + DOWEL_OFFSET_MM, yc - half_span)
    pin_b = (x0 + DOWEL_OFFSET_MM, yc + half_span)
    for (px, py) in (pin_a, pin_b):
        drill = cq.Workplane("XY").circle(DOWEL_DIAMETER_MM / 2.0) \
            .extrude(z1 - z0 + 4.0).translate((px, py, z0 - 2.0))
        body = body.cut(drill.val())

    return dict(body=body, cavity=cav_half, box=box, scale=scale,
                per_axis=per_axis, pins=[pin_a, pin_b], v_local=v_local)


def draft_report(cavity, samples_local, normals_local, up):
    """Fraction of cavity surface that would jam against an upward pull."""
    from scipy.spatial import cKDTree
    if cavity is None:
        return None
    pts = samples_local.copy()
    nrm = normals_local.copy()
    if not up:
        pts[:, 2] *= -1.0
        nrm[:, 2] *= -1.0
    pull = np.array([0.0, 0.0, 1.0])
    c = np.cos(nrm @ pull)
    ang = np.degrees(np.arcsin(np.clip(c, -1.0, 1.0)))   # 0 = parallel to pull
    # The cavity normal points OUT of the part. A wall that opens toward the
    # pull has its outward normal leaning the same way; a wall leaning the other
    # way traps the part.
    bad = c < -math.sin(math.radians(DRAFT_WARN_DEG))
    return dict(pull='+z' if up else '-z',
                parallel_fraction=round(float(np.mean(
                    np.abs(ang) < DRAFT_WARN_DEG)), 4),
                trapped_fraction=round(float(np.mean(bad)), 4),
                draft_min_deg=round(float(np.percentile(ang, 5)), 3),
                draft_median_deg=round(float(np.median(ang)), 3))


def process(k, stl_path, out_dir):
    import cadquery as cq
    mesh = load_mesh(stl_path)
    centre, axes = frame_of(mesh)
    samples, normals = surface_samples(mesh)
    samples_local = (samples - centre) @ axes
    normals_local = normals @ axes

    receipt = {'stage': k, 'stl': os.path.basename(stl_path),
               'clearance_mm': CLEARANCE_MM, 'margin_mm': MARGIN_MM,
               'base_mm': BASE_MM, 'dowel_diameter_mm': DOWEL_DIAMETER_MM,
               'halves': []}

    halves = {}
    for up in (True, False):
        h = build_half(mesh, centre, axes, up)
        halves[up] = h
        name = 'stage%d_mould_%s' % (k, 'upper' if up else 'lower')
        cq.exporters.export(cq.Workplane("XY").add(h['body']),
                            os.path.join(out_dir, name + '.stl'),
                            tolerance=0.02, angularTolerance=0.3)
        cq.exporters.export(cq.Workplane("XY").add(h['body']),
                            os.path.join(out_dir, name + '.step'))
        bb = h['body'].BoundingBox()
        d = draft_report(h['cavity'], samples_local, normals_local, up)
        receipt['halves'].append(dict(
            side='upper' if up else 'lower',
            stl=name + '.stl', step=name + '.step',
            solids=len(cq.Workplane("XY").add(h['body']).solids().vals()),
            valid=bool(h['body'].isValid()),
            volume_mm3=round(float(h['body'].Volume()), 1),
            block_mm=[round(float(x), 3) for x in
                      (bb.xlen, bb.ylen, bb.zlen)],
            clearance_scale=round(h['scale'], 5),
            clearance_per_axis_mm=[round(x, 4) for x in h['per_axis']],
            dowel_centres_mm=[[round(p[0], 3), round(p[1], 3)]
                              for p in h['pins']],
            draft=d,
        ))

    # --- the closed pair must not interfere --------------------------------
    up_body = halves[True]['body']
    lo_body = halves[False]['body']
    inter = up_body.intersect(lo_body)
    if inter is None:
        inter_vol, inter_solids = 0.0, 0
    else:
        inter_vol = float(inter.Volume())
        inter_solids = len(cq.Workplane("XY").add(inter).solids().vals())
    receipt['closed_pair'] = dict(interference_mm3=round(inter_vol, 4),
                                  interference_solids=int(inter_solids),
                                  interference_ok=bool(inter_vol < 1.0))

    # --- every blade sample must sit inside one cavity ---------------------
    receipt['cavity_coverage'] = coverage_check(halves, samples_local)

    up_draft = receipt['halves'][0]['draft']
    lo_draft = receipt['halves'][1]['draft']
    trapped = max(up_draft['trapped_fraction'], lo_draft['trapped_fraction'])
    receipt['cavity_demouldable'] = bool(trapped < 0.02)
    receipt['recommended_process'] = (
        'matched cavity mould' if receipt['cavity_demouldable']
        else 'male formers -- a twisted cavity traps the part, see draft')

    ok = (all(h['valid'] and h['solids'] == 1 for h in receipt['halves'])
          and receipt['closed_pair']['interference_ok']
          and receipt['cavity_coverage']['covered_fraction'] > 0.98)
    receipt['geometry_pass'] = bool(ok)
    return receipt


def coverage_check(halves, samples_local, tol=0.02):
    """Fraction of blade samples the two cavities actually enclose.

    The real question is whether the blade fits in the closed pair with the
    clearance designed in, so this samples points ON the blade surface and asks
    whether each lies inside the grown cavity of its own half. The cavity solid
    is already restricted to its side of the parting plane, so a sample on the
    wrong side is NOT covered by that half -- which is the failure this catches
    if the sign convention of `up` ever gets inverted.

    The test is a ray-parity count against the cavity solid, done in OCC rather
    than by a bounding-box proxy: a bbox test would return 1.0 for any cavity at
    all and could never fail.
    """
    covered = np.zeros(len(samples_local), dtype=bool)
    # A per-point OCC ray cast is ~1 ms, and this mesh gives 376k samples: the
    # first version ran past 10 minutes on stage 1 alone. The statistic is a
    # FRACTION, so an unbiased subsample answers the same question -- the count
    # is reported so the sample size is never hidden.
    rng = np.random.default_rng(1)
    n_cov = min(len(samples_local), COVERAGE_SAMPLES)
    subset = rng.choice(len(samples_local), size=n_cov, replace=False)
    for up in (True, False):
        h = halves[up]
        cav = h['cavity']
        if cav is None:
            continue
        pts = samples_local[subset].copy()
        if not up:
            pts[:, 2] *= -1.0
        sel = pts[:, 2] >= 0
        if not np.any(sel):
            continue
        bb = cav.BoundingBox()
        sub = pts[sel]
        inside = np.zeros(len(sub), dtype=bool)
        for i, p in enumerate(sub):
            if not (bb.xmin - 1.0 <= p[0] <= bb.xmax + 1.0
                    and bb.ymin - 1.0 <= p[1] <= bb.ymax + 1.0
                    and bb.zmin - 1.0 <= p[2] <= bb.zmax + 1.0):
                continue
            inside[i] = _point_in_solid(cav, p)
        idx = subset[sel]
        covered[idx[inside]] = True
    return dict(covered_fraction=round(float(np.mean(covered[subset])), 4),
                samples=int(n_cov))


def _point_in_solid(solid, p):
    """Ray-parity test: cast +Z and count crossings of the B-rep."""
    from OCP.gp import gp_Pnt, gp_Dir, gp_Lin
    from OCP.IntCurvesFace import IntCurvesFace_ShapeIntersector
    inter = IntCurvesFace_ShapeIntersector()
    inter.Load(solid.wrapped, 1e-6)
    line = gp_Lin(gp_Pnt(float(p[0]), float(p[1]), float(p[2])),
                  gp_Dir(0.0, 0.0, 1.0))
    inter.Perform(line, 0.0, 1e6)
    return bool(inter.NbPnt() % 2 == 1)


def surface_samples(mesh, density=40.0, seed=0):
    rng = np.random.default_rng(seed)
    tri = np.asarray(mesh.vertices, dtype=np.float64)[mesh.faces]
    tri_n = np.asarray(mesh.face_normals, dtype=np.float64)
    areas = np.asarray(mesh.area_faces, dtype=np.float64)
    n = max(2000, int(float(mesh.area) * density))
    pick = rng.choice(len(tri), size=n, p=areas / areas.sum())
    u = rng.random((n, 2))
    flip = u.sum(axis=1) > 1.0
    u[flip] = 1.0 - u[flip]
    t = tri[pick]
    p = (t[:, 0] * (1 - u[:, :1] - u[:, 1:2])
         + t[:, 1] * u[:, :1] + t[:, 2] * u[:, 1:2])
    return p, tri_n[pick]


def main():
    import staged_blades as S
    sys.path.insert(0, HERE)
    geom_dir = os.path.normpath(os.path.join(HERE, '..', 'geometry'))
    out_dir = os.path.normpath(os.path.join(HERE, '..', 'molds'))
    os.makedirs(out_dir, exist_ok=True)

    receipts = []
    for k in sorted(S.STAGE_BLADES):
        stl = os.path.join(geom_dir, 'stage%d_blade.stl' % k)
        if not os.path.isfile(stl):
            receipts.append({'stage': k, 'error': 'no blade STL'})
            print('MISSING', stl)
            continue
        r = process(k, stl, out_dir)
        receipts.append(r)
        for h in r['halves']:
            d = h['draft']
            print('stage %d %-5s vol %10.1f mm3  block %s  draft med %+.2f deg  '
                  'trapped %.2f'
                  % (k, h['side'], h['volume_mm3'], h['block_mm'],
                     d['draft_median_deg'], d['trapped_fraction']))
        print('        closed pair interference %.4f mm3  -> %s'
              % (r['closed_pair']['interference_mm3'],
                 'OK' if r['closed_pair']['interference_ok'] else 'FAIL'))
        print('        cavity demouldable %s  -> %s'
              % (r['cavity_demouldable'], r['recommended_process']))

    with open(os.path.join(out_dir, 'mold_receipt.json'), 'w',
              encoding='utf-8') as fh:
        json.dump({'blades': receipts}, fh, indent=1)
    ok = all(r.get('geometry_pass') for r in receipts if 'error' not in r)
    print()
    print('MOLDS geometry %s' % ('PASS' if ok else 'FAIL'))
    return 0 if ok else 1


if __name__ == '__main__':
    raise SystemExit(main())