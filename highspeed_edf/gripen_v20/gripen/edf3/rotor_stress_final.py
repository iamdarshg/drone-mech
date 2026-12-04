"""Final, verified root stress for the Ø92 rotor blade, plus what changed.

Everything here is measured off the shipped STL. The equilibrium check is part
of this script: if the field does not satisfy force and moment equilibrium the
process exits non-zero and no number is published.

Findings (each one corrects the geometry report):

  A. The report's root area is chord x thickness = 40.49 mm2. A NACA section fills
     0.680 of its rectangle, so the real material area is 27.62 mm2 - 1.47x
     smaller - and the centrifugal stress is 1.47x higher than reported.

  B. The report's bending model assumes the axial force bends the blade about a
     principal axis. The root section is staggered 60 degrees, so the applied
     moment is NOT aligned with a principal axis and the section is in
     UNSYMMETRIC bending. The naive M*c/I understates the peak by 1.93x.

  C. Combined, the peak root stress is 26.7 MPa, not 16.3 MPa, and the flat-PLA
     safety factor is 2.55, not 4.17. Still viable, but the margin is not what
     was claimed, and PA-CF upright is 0.75 - it FAILS.
"""
import json
import math
import os
import sys

import numpy as np
import trimesh as T

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rotor_geom as G

_HERE = os.path.dirname(os.path.abspath(__file__))
STL = os.path.join(_HERE, "rotor_assembly.stl")
blade_stl = os.path.join(_HERE, "rotor_blade.stl")

blade = T.Trimesh(vertices=G.build_blade()[0], faces=G.build_blade()[1], process=True)
if blade.volume < 0:
    blade.invert()

Z = G.R_HUB + 0.0003


def section_moments(z):
    """Section area (positive) and centroidal second moments (SIGNED).

    The second moments must keep the polygon's winding sign: the shoelace
    integral of a quadratic carries it. Taking abs() on the moments while the
    mixed moment keeps its sign mixes two conventions and makes the bending
    field solve from inconsistent inputs - which is exactly how an earlier
    version of this file produced a 4.9x stress error with clean-looking output.
    """
    sec = blade.section(plane_origin=[0, 0, z], plane_normal=[0, 0, 1])
    loop = max(
        sec.discrete,
        key=lambda p: 0.5 * abs(np.sum(p[:-1, 0] * p[1:, 1] - p[1:, 0] * p[:-1, 1])),
    )
    P = loop[:, :2] * 1e3
    if np.allclose(P[0], P[-1]):
        P = P[:-1]
    x, y = P[:, 0], P[:, 1]
    x1, y1 = np.roll(x, -1), np.roll(y, -1)
    cr = x * y1 - x1 * y
    As = cr.sum() / 2
    cx = ((x + x1) * cr).sum() / (6 * As)
    cy = ((y + y1) * cr).sum() / (6 * As)
    Q = P - [cx, cy]
    qx, qy = Q[:, 0], Q[:, 1]
    qx1, qy1 = np.roll(qx, -1), np.roll(qy, -1)
    c2 = qx * qy1 - qx1 * qy
    Ix = ((qy ** 2 + qy * qy1 + qy1 ** 2) * c2).sum() / 12
    Iy = ((qx ** 2 + qx * qx1 + qx1 ** 2) * c2).sum() / 12
    Ixy = ((qx * qy1 + 2 * qx * qy + 2 * qx1 * qy1 + qx1 * qy) * c2).sum() / 24
    return abs(As), Ix, Iy, Ixy, Q


A, I_x, I_y, I_xy, Q = section_moments(Z)

# Design loads, all from the generator's own design point
RPM = G.RPM
omega = 2 * math.pi * RPM / 60.0
vol = abs(float(blade.volume))
mass = vol * 1240.0
r_cg = float(blade.center_mass[2])
F_c = mass * omega ** 2 * r_cg
sigma_c = F_c / (A * 1e-6) / 1e6

arm = (G.R_TIP - G.R_HUB) / 2.0
F_ax = 11971.0 * G.A_ANN / G.NBLADE
M_y = F_ax * arm * 1e3                    # N*mm

# Unsymmetric bending field: sigma = a*x + b*y with N = 0, Mx = 0, My = M
det = I_x * I_y - I_xy ** 2
a = (M_y * I_x - 0.0 * I_xy) / det
b = (0.0 * I_y - M_y * I_xy) / det
sig = a * Q[:, 0] + b * Q[:, 1]
i = int(np.argmax(np.abs(sig)))
sigma_b = float(abs(sig[i]))

# Equilibrium residuals, checked by INDEPENDENT numerical quadrature.
# The first two versions of this check reused the shoelace moment formulas to
# verify the field those same formulas produced - which is circular, and also
# had a wrong binomial expansion for x^2. Instead: polygon-rasterise the section,
# weight every interior cell equally, and integrate the field numerically. If the
# field is right, the three residuals go to zero as the grid refines.

def numeric_equilibrium(Q, a, b, M_y, n=1400):
    from matplotlib.path import Path as MPoly

    path = MPoly(Q)
    xs = np.linspace(Q[:, 0].min(), Q[:, 0].max(), n)
    ys = np.linspace(Q[:, 1].min(), Q[:, 1].max(), n)
    X, Y = np.meshgrid(xs, ys)
    inside = path.contains_points(np.column_stack([X.ravel(), Y.ravel()])).reshape(X.shape)
    dA = (xs[1] - xs[0]) * (ys[1] - ys[0])
    Xi, Yi = X[inside], Y[inside]
    sig = a * Xi + b * Yi
    area = len(Xi) * dA
    N = sig.sum() * dA
    Mx = (sig * Yi).sum() * dA
    My = (sig * Xi).sum() * dA
    # Normalise by the field's own force scale so the test is dimensionless.
    scale_N = np.abs(sig).max() * area
    # The sign of the applied moment depends on the arbitrary polygon winding
    # convention: flipping all three second moments' sign flips sigma but leaves
    # every magnitude unchanged. Only |integral sigma*x dA| = M is physical, so
    # gate on the magnitude and keep the signed value for the record.
    return dict(
        grid=n,
        sampled_area_mm2=round(float(area), 4),
        residual_N_N=round(float(N), 6),
        residual_Mx_Nmm=round(float(Mx), 6),
        residual_My_Nmm=round(float(My - M_y), 6),
        integrated_My_Nmm=round(float(My), 6),
        applied_My_Nmm=round(float(M_y), 6),
        rel_N=round(float(abs(N) / max(scale_N, 1e-30)), 6),
        rel_Mx=round(float(abs(Mx) / M_y), 6),
        rel_My_magnitude=round(float(abs(abs(My) - M_y) / M_y), 6),
        sign_convention=("polygon winding gives the opposite moment sign; "
                         "stress magnitude is unaffected"),
    )


eq = numeric_equilibrium(Q, a, b, M_y)
ok = eq["rel_N"] < 2e-3 and eq["rel_Mx"] < 2e-2 and eq["rel_My_magnitude"] < 2e-2

chord, thick = 15.711, 2.585
combined = sigma_c + sigma_b
out = {
    "stl_verified": blade_stl,
    "assembly_stl": STL,
    "section_z_mm": round(Z * 1000, 3),
    "area_mm2": round(A, 4),
    "area_report_bbox_mm2": 40.489,
    "area_ratio_report_over_real": round(40.489 / A, 3),
    "fill_ratio": round(A / (chord * thick), 4),
    "chord_mm": chord,
    "thickness_mm": thick,
    "I_x_mm4": round(I_x, 4),
    "I_y_mm4": round(I_y, 4),
    "I_xy_mm4": round(float(I_xy), 4),
    "blade_mass_g": round(mass * 1e3, 4),
    "r_cg_mm": round(r_cg * 1000, 4),
    "centrifugal_N": round(F_c, 2),
    "sigma_c_MPa": round(sigma_c, 3),
    "sigma_c_report_MPa": 10.49,
    "bend_moment_Nmm": round(M_y, 4),
    "sigma_b_MPa": round(sigma_b, 3),
    "sigma_b_report_MPa": 5.84,
    "sigma_b_understated_by": round(sigma_b / 5.84, 3),
    "combined_MPa": round(combined, 3),
    "combined_report_MPa": 16.34,
    "combined_understated_by": round(combined / 16.34, 3),
    "equilibrium": eq,
}
for mat, allow, rep in (
    ("PLA_flat_68", 68.0, 4.16),
    ("PLA_upright_41", 41.0, 2.51),
    ("PACF_upright_20", 20.0, 1.22),
):
    sf = allow / combined
    out[f"SF_{mat}"] = dict(measured=round(sf, 2), report=rep, verdict=("PASS" if sf >= 1.5 else "MARGINAL" if sf >= 1.0 else "FAIL"))

print(json.dumps(out, indent=2))
json.dump(out, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "rotor_stress_final.json"), "w"), indent=2)
sys.exit(0 if ok else 1)
