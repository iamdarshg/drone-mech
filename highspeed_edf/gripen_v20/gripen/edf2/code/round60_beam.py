"""Round 60: correct beam-fibre stress at the root cut (direct linear solve)."""
import math

import numpy as np

from round60_section import load_stl, section_loop, band, STL, OMEGA


def props(P):
    P = np.asarray(P, float)
    if np.sum(P[:, 0] * np.roll(P[:, 1], -1) - P[:, 1] * np.roll(P[:, 0], -1)) < 0:
        P = P[::-1].copy()
    y, z = P[:, 0], P[:, 1]
    y2, z2 = np.roll(y, -1), np.roll(z, -1)
    cr = y * z2 - z * y2
    A = 0.5 * cr.sum()
    cy = ((y + y2) * cr).sum() / (6 * A)
    cz = ((z + z2) * cr).sum() / (6 * A)
    yc, zc = y - cy, z - cz
    yc2, zc2 = np.roll(yc, -1), np.roll(zc, -1)
    crc = yc * zc2 - zc * yc2
    Iy = ((zc * zc + zc * zc2 + zc2 * zc2) * crc).sum() / 12.0
    Iz = ((yc * yc + yc * yc2 + yc2 * yc2) * crc).sum() / 12.0
    Iyz = ((yc * zc2 + 2 * yc * zc + 2 * yc2 * zc2 + yc2 * zc) * crc).sum() / 24.0
    return A, cy, cz, Iy, Iz, Iyz, yc, zc


def main():
    tri = load_stl(STL)
    for x0 in (11.52, 12.0, 12.5, 13.0):
        P = section_loop(tri, x0)
        A, cy, cz, Iy, Iz, Iyz, yc, zc = props(P)
        F, M0, _, _ = band(tri, x0)
        c0 = np.array([x0 * 1e-3, cy * 1e-3, cz * 1e-3])
        Mc = M0 - np.cross(c0, F)
        # moment about the cut centroid, components in the section plane
        My = Mc[1] * 1e3      # N.mm about y
        Mz = Mc[2] * 1e3      # N.mm about z
        N = F[0]              # N
        a0 = N / A
        # solve [Iz Iyz; Iyz Iy] [a1;a2] = [Mz; -My]  (sign of My irrelevant for |max|)
        M = np.array([[Iz, Iyz], [Iyz, Iy]])
        a1, a2 = np.linalg.solve(M, [Mz, -My])
        sig = a0 + a1 * yc + a2 * zc
        i = int(np.argmax(np.abs(sig)))
        print("x=%.2f  A=%.2f C=(%.2f,%.2f) Iy=%.1f Iz=%.1f Iyz=%.2f  "
              "N=%.1f My=%.1f Mz=%.1f  axial=%.1f  sigma_max=%.1f at (%.2f,%.2f)"
              % (x0, A, cy, cz, Iy, Iz, Iyz, N, My, Mz, a0, abs(sig).max(),
                 P[i, 0], P[i, 1]))
        # stress distribution on the boundary: report the 2 extreme fibres
        idx = np.argsort(-np.abs(sig))[:4]
        for j in idx:
            print("      fibre (%.2f, %.2f) sigma=%.1f" % (P[j, 0], P[j, 1], sig[j]))


if __name__ == "__main__":
    main()
