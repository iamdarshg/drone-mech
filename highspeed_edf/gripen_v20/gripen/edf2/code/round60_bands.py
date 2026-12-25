"""Round 60: compare FE stress bands with the exact beam stress on the STL section.

The earlier `round60_section.py` reported `bending = |Mu|*u_max/I1 + |Mw|*w_max/I2`,
which adds the principal-axis contributions ABSOLUTELY. That ignores cancellation
and overstates the fibre stress. Here the linear field `sig = a0 + a1*yc + a2*zc`
is solved directly and evaluated on the real section loop, then compared with the
FE bands of the corrected-axis s1 field.
"""
import json
import math
import os

import numpy as np

from round60_probe import read_msh, MSH, DAT
from round60_section import load_stl, section_loop, band, STL, RPM, OMEGA

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "round60_bands.json")


def section_props(P):
    P = np.asarray(P, float)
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


def beam_field(P, F, M0, x0):
    A, cy, cz, Iy, Iz, Iyz = section_props(P)
    c0 = np.array([x0 * 1e-3, cy * 1e-3, cz * 1e-3])
    Mc = M0 - np.cross(c0, F)
    N = F[0]
    My, Mz = Mc[1] * 1e3, Mc[2] * 1e3
    det = Iy * Iz - Iyz * Iyz
    a0 = N / A
    # [ Iz Iyz; Iyz Iy ] [a1; a2] = [ -Mz; My ]   (My=int z sig dA, Mz=-int y sig dA)
    a1 = (-Mz * Iy + My * Iyz) / det
    a2 = (My * Iz - Iyz * (-Mz)) / det
    yc = P[:, 0] - cy
    zc = P[:, 1] - cz
    sig = a0 + a1 * yc + a2 * zc
    i = int(np.argmax(np.abs(sig)))
    return dict(A=A, cy=cy, cz=cz, Iy=Iy, Iz=Iz, Iyz=Iyz, N=N,
                My=My, Mz=Mz, a0=a0, a1=a1, a2=a2,
                max_abs_MPa=float(abs(sig[i])), at=(float(P[i, 0]), float(P[i, 1])),
                sig_at_peak_MPa=float(sig[i]), loop_max=float(sig.max()),
                loop_min=float(sig.min()))


def fe_bands(nodes, tets, rows, peak_xyz=None):
    arr = []
    for e, vm, s in rows:
        t = tets[e - 1]
        c0 = np.mean([nodes[k] for k in t], axis=0) * 1e3
        arr.append((c0[0], c0[1], c0[2], vm, s[0] / 1e6))
    a = np.array(arr)
    out = {}
    for x0 in (11.52, 12.0, 12.5, 12.85, 13.0, 13.5, 14.0, 15.0):
        m = np.abs(a[:, 0] - x0) < 0.18
        if not m.sum():
            continue
        out["%.2f" % x0] = dict(
            n=int(m.sum()), mean_vm=float(a[m, 3].mean()),
            median_vm=float(np.median(a[m, 3])),
            p99_vm=float(np.percentile(a[m, 3], 99)),
            max_vm=float(a[m, 3].max()),
            mean_sxx=float(a[m, 4].mean()),
            max_sxx=float(np.abs(a[m, 4]).max()),
            over350=int((a[m, 3] > 350).sum()),
        )
    # elements farther from root: radial slab stats
    return out


def main():
    tri = load_stl(STL)
    nodes, tets = read_msh(MSH)
    rows = []
    for line in open(DAT, errors="replace"):
        p = line.split()
        if len(p) < 8:
            continue
        try:
            e = int(p[0]); int(p[1]); s = [float(x) for x in p[2:8]]
        except ValueError:
            continue
        a, b, c, d, f, g = s
        vm = math.sqrt(0.5 * ((a - b) ** 2 + (b - c) ** 2 + (c - a) ** 2)
                       + 3.0 * (d * d + f * f + g * g)) / 1e6
        rows.append((e, vm, s))
    fe = fe_bands(nodes, tets, rows)

    print("cut    beam_max  beam@peak  FE_n  FE_mean  FE_med  FE_p99  FE_max  >350")
    out = dict(fe=fe, beam={})
    for x0 in (11.52, 12.0, 12.5, 12.85, 13.0, 13.5, 14.0, 15.0):
        P = section_loop(tri, x0)
        if not len(P):
            continue
        F, M0, _, _ = band(tri, x0)
        b = beam_field(P, F, M0, x0)
        out["beam"]["%.2f" % x0] = b
        f = fe.get("%.2f" % x0)
        if f:
            print("%5.2f  %8.1f  %9.1f  %5d  %7.1f  %6.1f  %7.1f  %7.1f  %4d"
                  % (x0, b["max_abs_MPa"], b["sig_at_peak_MPa"], f["n"],
                     f["mean_vm"], f["median_vm"], f["p99_vm"], f["max_vm"],
                     f["over350"]))
        else:
            print("%5.2f  %8.1f  %9.1f" % (x0, b["max_abs_MPa"],
                                           b["sig_at_peak_MPa"]))
    json.dump(out, open(OUT, "w"), indent=1)
    print("\nwrote", OUT)


if __name__ == "__main__":
    main()
