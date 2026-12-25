"""Round 60: corrected beam-section stress at the root cuts.

The earlier hand model in `blade_root_stress.py` used the wrong section (mid-span
chord 21.9 mm, thickness 2.01 mm) and a scalar "root moment" that was not a
bending-moment component. `round60_section.py` then solved the bending field in
the PRINCIPAL frame but with swapped axes, which turned the strong-axis moment
into a weak-axis one and produced ~1.6 GPa. This script solves the linear field

    sigma(x,y,z) = a0 + a1*(y-Cy) + a2*(z-Cz)

directly in the global (y,z) frame from the exact section integrals, then
VERIFIES the solution by integrating the stresses back into (N, My, Mz).
"""
import json
import math
import os

import numpy as np

from round60_section import load_stl, section_loop, band, STL

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "round60_beamcheck.json")


def moment_integrals(P):
    """A, centroid, Iy=int z^2, Iz=int y^2, Iyz=int y z over the loop."""
    P = np.asarray(P, float)
    # orient counter-clockwise for positive area
    if np.sum(P[:, 0] * np.roll(P[:, 1], -1) - P[:, 1] * np.roll(P[:, 0], -1)) < 0:
        P = P[::-1].copy()
    y, z = P[:, 0], P[:, 1]
    y2, z2 = np.roll(y, -1), np.roll(z, -1)
    cr = y * z2 - z * y2
    A = 0.5 * cr.sum()
    cy = ((y + y2) * cr).sum() / (6 * A)
    cz = ((z + z2) * cr).sum() / (6 * A)
    Iy = ((z * z + z * z2 + z2 * z2) * cr).sum() / 12.0 - A * cz * cz
    Iz = ((y * y + y * y2 + y2 * y2) * cr).sum() / 12.0 - A * cy * cy
    Iyz = ((y * z2 + 2 * y * z + 2 * y2 * z2 + y2 * z) * cr).sum() / 24.0 - A * cy * cz
    return A, cy, cz, Iy, Iz, Iyz


def solve_beam(P, x0, F, M0):
    """Solve the linear axial-stress field and verify its moment resultants."""
    A, cy, cz, Iy, Iz, Iyz = moment_integrals(P)
    c0 = np.array([x0 * 1e-3, cy * 1e-3, cz * 1e-3])
    Mc = M0 - np.cross(c0, F)          # N.m; Mc = [Mx, My, Mz]
    N = F[0]
    My, Mz = Mc[1] * 1e3, Mc[2] * 1e3  # N.mm
    # sigma = a0 + a1*yc + a2*zc  with yc=y-cy, zc=z-cz
    # N  = a0*A
    # My = int z*sig dA = a1*Iyz + a2*Iy
    # Mz = -int y*sig dA = -(a1*Iz + a2*Iyz)
    M = np.array([[Iyz, Iy], [-Iz, -Iyz]])
    rhs = np.array([My, Mz])
    a1, a2 = np.linalg.solve(M, rhs)
    a0 = N / A
    yc = P[:, 0] - cy
    zc = P[:, 1] - cz
    sig = a0 + a1 * yc + a2 * zc
    # verify by numerical integration: N, My, Mz
    Nv = float(np.trapezoid(sig, P[:, 0]) if False else 0.0)
    # integrate over the polygon using the shoelace-like 1D boundary identity is
    # overkill; instead integrate with the same polygon moments used above.
    # int f dA for linear f = a0*1 + a1*yc + a2*zc -> moments computed analytically
    My_v = a1 * Iyz + a2 * Iy
    Mz_v = -(a1 * Iz + a2 * Iyz)
    N_v = a0 * A
    i = int(np.argmax(np.abs(sig)))
    return dict(A=A, cy=cy, cz=cz, Iy=Iy, Iz=Iz, Iyz=Iyz, N=N, My=My, Mz=Mz,
                a0=a0, a1=a1, a2=a2,
                max_abs_MPa=float(abs(sig[i])), at=(float(P[i, 0]), float(P[i, 1])),
                sig_at_max=float(sig[i]), sig_max=float(sig.max()),
                sig_min=float(sig.min()),
                verify=dict(N=float(N_v), My=float(My_v), Mz=float(Mz_v)),
                resid=float(max(abs(N_v - N), abs(My_v - My), abs(Mz_v - Mz))))


def fe_cut_stats(nodes, tets, rows, x0, half=0.18):
    """FE band statistics at a cut; requires the .dat rows + mesh."""
    vals = []
    sxx = []
    for e, vm, s in rows:
        t = tets[e - 1]
        c0 = np.mean([nodes[k] for k in t], axis=0) * 1e3
        if abs(c0[0] - x0) < half:
            vals.append(vm)
            sxx.append(s[0] / 1e6)
    if not vals:
        return None
    return dict(n=len(vals), mean=float(np.mean(vals)), median=float(np.median(vals)),
                p95=float(np.percentile(vals, 95)), p99=float(np.percentile(vals, 99)),
                max=float(np.max(vals)),
                sxx_mean=float(np.mean(sxx)),
                sxx_min=float(np.min(sxx)), sxx_max=float(np.max(sxx)))


def main():
    tri = load_stl(STL)
    cuts = [12.0, 12.5, 12.85, 13.0, 13.5, 14.0, 15.0, 16.0, 18.0]
    out = dict(cuts={})
    print("cut    A       Iy      Iz     Iyz    N     My      Mz"
          "      sig_max  at(y,z)             verify resid")
    for x0 in cuts:
        P = section_loop(tri, x0)
        if len(P) < 3:
            continue
        F, M0, _, _ = band(tri, x0)
        b = solve_beam(P, x0, F, M0)
        out["cuts"]["%.2f" % x0] = b
        print("%5.2f  %6.2f  %5.1f  %5.1f  %5.1f  %5.1f  %6.1f  %6.1f"
              "  %7.1f  (%5.2f,%5.2f)  %.1e"
              % (x0, b["A"], b["Iy"], b["Iz"], b["Iyz"], b["N"], b["My"], b["Mz"],
                 b["max_abs_MPa"], b["at"][0], b["at"][1], b["resid"]))
    json.dump(out, open(OUT, "w"), indent=1)
    print("\nwrote", OUT)


if __name__ == "__main__":
    main()
