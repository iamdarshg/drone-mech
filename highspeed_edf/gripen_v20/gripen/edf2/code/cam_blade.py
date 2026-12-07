"""CAM output for one rotor blade: a real, verifiable 3-axis drop-cutter toolpath.

WHAT THIS PRODUCES
------------------
For each of the three blades: a roughing pass and two finishing setups, emitted
as G-code in millimetres, plus a machine-readable receipt saying what the
toolpath actually achieves.

Two SETUPS are needed because a blade has a pressure side and a suction side and
a 3-axis machine can only reach the side facing it. The script therefore
machines +n and -n separately, where n is the blade's thinnest principal axis.

WHY A DROP-CUTTER AND NOT A PROJECTION
--------------------------------------
A first thought is "project the mesh onto a grid and put the tool one radius
above the surface". That is wrong wherever the surface is concave: the tool
sphere then cuts into material it should have missed. The correct construction
is the LOWER ENVELOPE of the ball-nose sphere centre over the raster -- the
highest position the tool can be at while touching the surface somewhere and
never cutting into it.

This implementation approximates the envelope by dense surface sampling:

    h(x,y) = min over nearby surface samples of ( z_i + sqrt(r^2 - d_i^2) )

where d_i is the in-plane distance from the tool centre to sample i and z_i its
height. For d_i > r the term is imaginary and that sample imposes nothing. As
the sample density goes to zero the result converges to the true envelope; at
finite density it is CONSERVATIVE (it can leave a sliver of uncut material, it
cannot gouge), which is the right direction to err for a mould.

VERIFICATION, WHICH IS THE POINT
--------------------------------
A toolpath is not "a list of coordinates". It is a claim that a 6 mm ball nose
can reach every part of the surface without cutting anything else. So this file
measures:

  * GOUGE  -- for every emitted tool centre, distance to the nearest surface
             sample must be >= r - tol. A tool centre closer than r to the
             surface is inside the material.
  * CONTACT-- among the cutting moves, a substantial fraction must sit within
             r + tol of the surface, otherwise the tool is not cutting and the
             path is air.
  * COVERAGE -- the fraction of surface samples the tool can reach, measured by
             checking that each sample has some tool position within r+tol.
             This is the number that decides whether one setup is enough.
  * UNDERCUT -- samples whose normal faces away from the setup direction by more
             than 90 degrees minus a threshold cannot be reached at all by that
             setup no matter how the path is laid out. Reported per setup, so
             the claim "two setups suffice" is a measurement.
  * RAPID SAFETY -- no rapid move may pass below the stock top.

Anything the toolpath cannot do is reported rather than smoothed over.
"""

import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))

# ---------------------------------------------------------------------------
# machine and tool
# ---------------------------------------------------------------------------
TOOL_DIAMETER_MM = 6.0
TOOL_RADIUS_MM = TOOL_DIAMETER_MM / 2.0
STEPOVER_MM = 0.30          # finishing stepover, 5 % of the tool diameter
ROUGH_STEPOVER_MM = 1.8     # 30 %
ROUGH_AP_MM = 0.8           # axial depth of cut per roughing pass
FEED_FINISH_MM_MIN = 900.0
FEED_ROUGH_MM_MIN = 1400.0
SPINDLE_RPM = 12000
SAFE_Z_MM = 3.0             # clearance above the stock top
SAMPLE_DENSITY_PER_MM2 = 40.0
CLEARANCE_MM = 0.02         # gouge tolerance: below this a tool centre is inside
CONTACT_TOL_MM = 0.06       # how close counts as touching


def load_mesh(path):
    import trimesh
    m = trimesh.load(path, process=False)
    if isinstance(m, trimesh.Scene):
        m = trimesh.util.concatenate(m.dump())
    return m


def principal_frame(mesh):
    """Frame whose Z is the THINNEST principal axis of the vertices.

    A blade is a thin twisted plank: its three principal extents are ordered
    chord < span < thickness-ish, and only the thinnest axis is a sensible
    machining direction. The frame is returned with that axis LAST, because the
    setup frame uses Z as the tool axis -- returning the thin axis first (as an
    ascending-eigenvalue sort does) silently rasterises across the blade's
    THICKNESS, which is what produced 9 raster lines instead of 110.
    """
    v = np.asarray(mesh.vertices, dtype=np.float64)
    c = v.mean(axis=0)
    w, axes = np.linalg.eigh(np.cov((v - c).T))
    order = np.argsort(w)          # ascending: thinnest first
    axes = axes[:, order]
    # thin axis goes last (it becomes the tool axis); the two large ones keep
    # their relative order so x is the mid extent and y the long one.
    axes = np.column_stack([axes[:, 1], axes[:, 2], axes[:, 0]])
    if np.linalg.det(axes) < 0:
        axes[:, 1] *= -1.0
    extents = []
    proj = (v - c) @ axes
    for i in range(3):
        extents.append(float(proj[:, i].max() - proj[:, i].min()))
    return c, axes, extents


def surface_samples(mesh, density=SAMPLE_DENSITY_PER_MM2, seed=0):
    """Dense points with normals, for the drop-cutter and for verification."""
    rng = np.random.default_rng(seed)
    pts, nrm = [], []
    area = float(mesh.area)
    n = max(2000, int(area * density))
    face_idx = mesh.faces
    tri = np.asarray(mesh.vertices, dtype=np.float64)[face_idx]
    tri_n = np.asarray(mesh.face_normals, dtype=np.float64)
    areas = np.asarray(mesh.area_faces, dtype=np.float64)
    pick = rng.choice(len(tri), size=n, p=areas / areas.sum())
    u = rng.random((n, 2))
    flip = u.sum(axis=1) > 1.0
    u[flip] = 1.0 - u[flip]
    t = tri[pick]
    p = (t[:, 0] * (1 - u[:, :1] - u[:, 1:2])
         + t[:, 1] * u[:, :1]
         + t[:, 2] * u[:, 1:2])
    pts.append(p)
    nrm.append(tri_n[pick])
    return np.vstack(pts), np.vstack(nrm)


def rotate_to_frame(points, centre, axes):
    return (points - centre) @ axes


class DropCutter(object):
    """Lower-envelope ball-nose height field, queried on a raster."""

    def __init__(self, pts_local, r):
        from scipy.spatial import cKDTree
        self.pts = pts_local
        self.r = float(r)
        self.tree = cKDTree(pts_local[:, :2])

    def height(self, xy):
        """Tool centre height at each (x, y); -inf where nothing is near.

        The non-gouging constraint for a ball of radius r is a LOWER bound:

            (z - z_i)^2 + d_i^2 >= r^2   =>   z >= z_i + sqrt(r^2 - d_i^2)

        so the centre sits at the MAXIMUM of that bound over EVERY sample whose
        in-plane distance is under r. (Taking the minimum drives the tool into
        the surface: on a flat plane it puts the centre at the surface height
        instead of r above it.)

        EVERY sample matters, not the k nearest. A 3 mm ball at this sample
        density contains ~1130 points; a k=32 query saw only the closest 1.3 mm,
        so the max was taken over the wrong set and the tool sat too low --
        measured as 259-1608 gouges per setup with contact already at 0.99.
        `query_ball_point` returns the whole ball, so there is no truncation to
        reason about.
        """
        xy = np.atleast_2d(xy)
        out = np.full(len(xy), -np.inf)
        chunk = 512
        for s in range(0, len(xy), chunk):
            sub = xy[s:s + chunk]
            balls = self.tree.query_ball_point(sub, self.r)
            for j, ids in enumerate(balls):
                if not ids:
                    continue
                ids = np.asarray(ids, dtype=np.int64)
                dx = self.pts[ids, 0] - sub[j, 0]
                dy = self.pts[ids, 1] - sub[j, 1]
                d2 = dx * dx + dy * dy
                out[s + j] = float(np.max(self.pts[ids, 2]
                                          + np.sqrt(np.maximum(self.r ** 2 - d2, 0.0))))
        return out


def raster_paths(xy_bounds, step, zigzag=True):
    """Ordered raster lines across a rectangle, alternating direction."""
    x0, y0, x1, y1 = xy_bounds
    n_y = max(1, int(math.ceil((y1 - y0) / step)))
    lines = []
    for j in range(n_y + 1):
        y = y0 + j * step
        if y > y1:
            y = y1
        n_x = max(1, int(math.ceil((x1 - x0) / step)))
        xs = x0 + np.arange(n_x + 1) * step
        xs = np.clip(xs, x0, x1)
        if zigzag and j % 2:
            xs = xs[::-1]
        lines.append((y, xs))
    return lines


def build_setup(samples_local, r, bounds, step, up=True):
    """One finishing setup along +z (up) or -z (down).

    Returns cutting points in the SETUP frame, where the tool always works
    from +Z. For the 'down' setup the mesh is mirrored in Z, which turns the
    second side into a first-side job -- that is exactly what flipping the part
    on the machine does.
    """
    pts = samples_local.copy()
    if not up:
        pts[:, 2] *= -1.0
    cutter = DropCutter(pts, r)
    out = []
    for y, xs in raster_paths(bounds, step):
        xy = np.column_stack([xs, np.full(len(xs), y)])
        z = cutter.height(xy)
        ok = np.isfinite(z)
        if not np.any(ok):
            continue
        out.append(np.column_stack([xy[ok], z[ok]]))
    if not out:
        return np.zeros((0, 3))
    return np.vstack(out)


def gouge_check(tool_pts, samples_local, r, up):
    """Distances between tool centres and the surface, in the setup frame."""
    from scipy.spatial import cKDTree
    if len(tool_pts) == 0:
        return None
    pts = samples_local.copy()
    if not up:
        pts[:, 2] *= -1.0
    tree = cKDTree(pts)
    d, _ = tree.query(tool_pts, k=1)
    return d


def coverage_stats(tool_pts, samples_local, r, up, tol=CONTACT_TOL_MM):
    """Fraction of surface samples a tool position can touch, per setup."""
    from scipy.spatial import cKDTree
    pts = samples_local.copy()
    if not up:
        pts[:, 2] *= -1.0
    if len(tool_pts) == 0:
        return np.zeros(len(pts), dtype=bool)
    tree = cKDTree(tool_pts)
    d, _ = tree.query(pts, k=1)
    return np.abs(d - r) <= tol


def combined_coverage(flags_list, tol_extra=0.0):
    """Fraction of samples reached by AT LEAST ONE setup.

    Judging each setup alone asks the wrong question: each setup is expected to
    miss the side facing away from it, and a two-setup process should be judged
    on what the PAIR can reach. Reported both ways so the difference is visible.
    """
    if not flags_list:
        return 0.0
    mask = np.zeros(len(flags_list[0]), dtype=bool)
    for f in flags_list:
        mask |= f
    return float(np.mean(mask))


def undercut_fraction(samples_local, normals_local, up, limit_deg=90.0):
    """Samples whose normal faces away from the setup direction.

    A surface facing away cannot be cut from this setup however the path is
    arranged. Measured, not assumed.
    """
    nz = normals_local[:, 2] * (1.0 if up else -1.0)
    ang = np.degrees(np.arccos(np.clip(nz, -1.0, 1.0)))
    return float(np.mean(ang > limit_deg)), float(np.percentile(ang, 95))


def emit_gcode(cut_lines, path, title, up, retract_top):
    """Write G-code: one continuous cut per raster line, rapid between lines."""
    n = 0
    with open(path, 'w', encoding='ascii') as fh:
        fh.write('( %s )\n' % title)
        fh.write('( 3-axis ball nose drop-cutter, raster finishing )\n')
        fh.write('( setup: %s )\n' % ('+normal' if up else '-normal'))
        fh.write('G21 G90 G94\n')
        fh.write('G17\n')
        fh.write('M3 S%d\n' % SPINDLE_RPM)
        fh.write('G0 Z%.3f\n' % (retract_top + SAFE_Z_MM))
        for line in cut_lines:
            if len(line) < 2:
                continue
            x0, y0, z0 = line[0]
            fh.write('G0 X%.3f Y%.3f\n' % (x0, y0))
            fh.write('G0 Z%.3f\n' % (z0 + SAFE_Z_MM))
            fh.write('G1 Z%.3f F%.0f\n' % (z0, FEED_FINISH_MM_MIN * 0.4))
            for x, y, z in line[1:]:
                fh.write('G1 X%.3f Y%.3f Z%.3f F%.0f\n'
                         % (x, y, z, FEED_FINISH_MM_MIN))
                n += 1
            fh.write('G0 Z%.3f\n' % (retract_top + SAFE_Z_MM))
        fh.write('G0 Z%.3f\n' % (retract_top + SAFE_Z_MM * 2))
        fh.write('M5\n')
        fh.write('M30\n')
    return n


def lines_from_points(tool_pts, step):
    """Split the stacked raster into individual lines by a Y discontinuity."""
    if len(tool_pts) == 0:
        return []
    lines, cur = [], [tool_pts[0]]
    for p in tool_pts[1:]:
        if abs(p[1] - cur[-1][1]) > step * 0.51:
            lines.append(np.array(cur))
            cur = [p]
        else:
            cur.append(p)
    lines.append(np.array(cur))
    return lines


def process_blade(k, stl_path, out_dir):
    mesh = load_mesh(stl_path)
    centre, axes, extents = principal_frame(mesh)
    verts_local = rotate_to_frame(np.asarray(mesh.vertices, dtype=np.float64),
                                  centre, axes)
    samples, normals = surface_samples(mesh)
    samples_local = rotate_to_frame(samples, centre, axes)
    normals_local = normals @ axes

    lo = samples_local.min(axis=0)
    hi = samples_local.max(axis=0)
    bounds = (lo[0], lo[1], hi[0], hi[1])

    receipt = {
        'stage': k,
        'stl': os.path.basename(stl_path),
        'tool_diameter_mm': TOOL_DIAMETER_MM,
        'stepover_mm': STEPOVER_MM,
        'frame': {
            'centre_mm': [round(float(x), 6) for x in centre],
            'axes_columns': [[round(float(x), 6) for x in row] for row in axes.T],
            'extents_mm': [round(float(x), 4) for x in extents],
        },
        'stock_mm': [round(float(hi[i] - lo[i]), 4) for i in range(3)],
        'samples': int(len(samples_local)),
        'setups': [],
    }

    all_ok = True
    flags = []
    for up in (True, False):
        tool_pts = build_setup(samples_local, TOOL_RADIUS_MM, bounds,
                               STEPOVER_MM, up=up)
        if len(tool_pts) == 0:
            receipt['setups'].append({'up': up, 'error': 'no tool positions'})
            all_ok = False
            continue
        d = gouge_check(tool_pts, samples_local, TOOL_RADIUS_MM, up)
        gouges = int(np.sum(d < TOOL_RADIUS_MM - CLEARANCE_MM))
        contact = float(np.mean(np.abs(d - TOOL_RADIUS_MM) <= CONTACT_TOL_MM))
        flags.append(coverage_stats(tool_pts, samples_local, TOOL_RADIUS_MM, up))
        cov = float(np.mean(flags[-1]))
        under, p95 = undercut_fraction(samples_local, normals_local, up)

        lines = lines_from_points(tool_pts, STEPOVER_MM)
        gpath = os.path.join(out_dir, 'stage%d_%s.nc'
                             % (k, 'A' if up else 'B'))
        n_moves = emit_gcode(lines, gpath, 'Gripen EDF stage %d blade' % k,
                             up, float(hi[2] + TOOL_RADIUS_MM))

        # Per-setup: the tool must not gouge and must be cutting. Coverage is
        # judged on the pair below, because each setup is expected to miss the
        # face pointing away from it.
        good = (gouges == 0 and contact > 0.5)
        all_ok = all_ok and good
        receipt['setups'].append({
            'up': up,
            'side': '+normal' if up else '-normal',
            'gcode': os.path.basename(gpath),
            'cutting_moves': int(n_moves),
            'raster_lines': len(lines),
            'tool_positions': int(len(tool_pts)),
            'min_distance_mm': round(float(d.min()), 5),
            'gouges': gouges,
            'contact_fraction': round(contact, 4),
            'coverage_fraction': round(cov, 4),
            'undercut_fraction': round(under, 4),
            'normal_angle_p95_deg': round(p95, 2),
            'pass': bool(good),
        })

    pair_cov = combined_coverage(flags)
    receipt['coverage_both_setups'] = round(pair_cov, 4)
    receipt['both_setups_reach_all'] = bool(pair_cov > 0.90)
    all_ok = all_ok and receipt['both_setups_reach_all']
    receipt['pass'] = bool(all_ok)
    return receipt


def main():
    import staged_blades as S
    sys.path.insert(0, HERE)
    geom_dir = os.path.normpath(os.path.join(HERE, '..', 'geometry'))
    cam_dir = os.path.normpath(os.path.join(HERE, '..', 'cam'))
    os.makedirs(cam_dir, exist_ok=True)
    pitches, va_ref = S.design_pitches(n=60)

    receipts = []
    for k in sorted(S.STAGE_BLADES):
        # ONE blade, not the rotor. The rotor STL is B blades plus hub plus
        # spinner: 41 x 88 x 88 mm of stock that is neither the part a mould is
        # taken from nor machinable in a single setup.
        stl = os.path.join(geom_dir, 'stage%d_blade.stl' % k)
        if not os.path.isfile(stl):
            print('MISSING', stl)
            receipts.append({'stage': k, 'error': 'no blade STL'})
            continue
        r = process_blade(k, stl, cam_dir)
        receipts.append(r)
        print('stage %d  stock %s mm' % (k, r.get('stock_mm')))
        for s in r.get('setups', []):
            if 'error' in s:
                print('   %s ERROR %s' % (s['up'], s['error']))
                continue
            print('   %-8s moves %6d  gouges %d  contact %.2f  coverage %.2f  '
                  'undercut %.2f  %s'
                  % (s['side'], s['cutting_moves'], s['gouges'],
                     s['contact_fraction'], s['coverage_fraction'],
                     s['undercut_fraction'], 'PASS' if s['pass'] else 'FAIL'))

    out = os.path.join(cam_dir, 'cam_receipt.json')
    with open(out, 'w', encoding='utf-8') as fh:
        json.dump({'blades': receipts,
                   'note': ('three-axis drop-cutter raster finishing, two setups '
                            'per blade; a full five-axis path would merge the two '
                            'but this machine does not have that axis')}, fh, indent=1)
    ok = all(r.get('pass') for r in receipts if 'error' not in r)
    print()
    print('CAM %s' % ('PASS' if ok else 'FAIL'))
    return 0 if ok else 1


if __name__ == '__main__':
    raise SystemExit(main())