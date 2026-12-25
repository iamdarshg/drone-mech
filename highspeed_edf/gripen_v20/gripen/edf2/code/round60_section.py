#!/usr/bin/env python3
"""Round 60: independent check of the root load and section from the STL.

Computes, from the closed blade STL:
  * the CROSS-SECTION at span cuts x = 11.5 .. 15 mm: ordered polygon, area,
    centroid, principal second moments, extreme fibres.  The section is obtained by
    chaining the plane/triangle intersection segments (angle sorting a thin
    airfoil outline self-intersects and gives nonsense moments).
  * band-integrated body-force resultants (force and moment about the cut) for the
    45500 rpm rotor spin about Z;
  * beam-theory stress at the cut: N/A + bending in the principal frame.

The schedule's root chord is 13.14 mm (stage_geometry.json), NOT the 21.9 mm
mid-span chord used by blade_root_stress.json.
"""
import json
import math
import os
import struct

import numpy as np

EDF2 = r"D:\ep-audit-evidence\push\drone-mech\highspeed_edf\gripen_v20\gripen\edf2"
STL = os.path.join(EDF2, "geometry", "stage1_blade.stl")
RPM = 45500.0
OMEGA = 2.0 * math.pi * RPM / 60.0
RHO = 1550.0


def load_stl(path):
    d = open(path, "rb").read()
    n = struct.unpack("<I", d[80:84])[0]
    return np.frombuffer(d[84:84 + n * 50], dtype=np.dtype(
        [("n", "<3f4"), ("v", "<9f4"), ("a", "<u2")]))["v"].reshape(-1, 3, 3).astype(float)


def mesh_moments(tri):
    a, b, c = tri[:, 0], tri[:, 1], tri[:, 2]
    v = np.einsum("ij,ij->i", a, np.cross(b, c)) / 6.0
    cen = (a + b + c) / 4.0
    return v, cen, RHO * v * 1e-9


def section_loop(tri, x0, tol=0.02):
    """Ordered polygon of the surface cut x = x0 (segments chained end to end)."""
    lo = tri[:, :, 0].min(1)
    hi = tri[:, :, 0].max(1)
    tt = tri[(lo <= x0) & (hi >= x0)]
    segs = []
    for t in tt:
        pts = []
        for k in range(3):
            p, q = t[k], t[(k + 1) % 3]
            if (p[0] - x0) * (q[0] - x0) < 0:
                s = (x0 - p[0]) / (q[0] - p[0])
                pts.append(p + s * (q - p))
        if len(pts) == 2:
            segs.append((pts[0][1:], pts[1][1:]))
    if not segs:
        return np.zeros((0, 2))
    # chain
    used = [False] * len(segs)
    loop = [segs[0][0], segs[0][1]]
    used[0] = True
    while True:
        cur = loop[-1]
        best, bi = None, None
        for i, (a, b) in enumerate(segs):
            if used[i]:
                continue
            da = np.hypot(*(a - cur))
            db = np.hypot(*(b - cur))
            if da < tol and (best is None or da < best):
                best, bi = da, (i, 0)
            if db < tol and (best is None or db < best):
                best, bi = db, (i, 1)
        if bi is None:
            break
        i, flip = bi
        used[i] = True
        nxt = segs[i][1 - flip]
        loop.append(nxt)
    return np.array(loop[:-1])


def poly_props(P):
    """Exact area, centroid and second moments of an ordered polygon in (y, z)."""
    P = np.asarray(P, dtype=float)
    if np.sum(P[:, 0] * np.roll(P[:, 1], -1) - P[:, 1] * np.roll(P[:, 0], -1)) < 0:
        P = P[::-1].copy()          # make the loop counter-clockwise
    y, z = P[:, 0], P[:, 1]
    y2, z2 = np.roll(y, -1), np.roll(z, -1)
    cr = y * z2 - z * y2
    A = 0.5 * cr.sum()
    cy = (y + y2) * cr
    cz = (z + z2) * cr
    Cy, Cz = cy.sum() / (6.0 * A), cz.sum() / (6.0 * A)
    Iy0 = ((z * z + z * z2 + z2 * z2) * cr).sum() / 12.0   # int z^2 dA
    Iz0 = ((y * y + y * y2 + y2 * y2) * cr).sum() / 12.0   # int y^2 dA
    Iyz0 = ((y * z2 + 2 * y * z + 2 * y2 * z2 + y2 * z) * cr).sum() / 24.0
    Iyc = Iy0 - A * Cz * Cz
    Izc = Iz0 - A * Cy * Cy
    Iyzc = Iyz0 - A * Cy * Cz
    I1 = 0.5 * (Iyc + Izc) + math.sqrt((0.5 * (Iyc - Izc)) ** 2 + Iyzc ** 2)
    I2 = 0.5 * (Iyc + Izc) - math.sqrt((0.5 * (Iyc - Izc)) ** 2 + Iyzc ** 2)
    th = 0.5 * math.atan2(2 * Iyzc, Iyc - Izc)  # principal axis u in (y,z)
    dy, dz = y - Cy, z - Cz
    u = dy * math.cos(th) + dz * math.sin(th)
    w = -dy * math.sin(th) + dz * math.cos(th)
    # verify the rotated moments
    Iu = float((w * w).sum())  # placeholder, not used
    return dict(A=float(A), Cy=float(Cy), Cz=float(Cz),
                Iy=float(Iyc), Iz=float(Izc), Iyz=float(Iyzc),
                I1=float(I1), I2=float(I2), theta_deg=math.degrees(th),
                u_max=float(np.abs(u).max()), w_max=float(np.abs(w).max()),
                z_span=float(z.max() - z.min()), y_span=float(y.max() - y.min()),
                chord=float(math.hypot(u.max() - u.min(), w.max() - w.min())))


def band(tri, x0):
    v, cen, m = mesh_moments(tri)
    sel = cen[:, 0] > x0
    mm, cc = m[sel], cen[sel]
    F = (mm * OMEGA ** 2)[:, None] * np.column_stack(
        [cc[:, 0] * 1e-3, cc[:, 1] * 1e-3, np.zeros(len(cc))])
    Ftot = F.sum(0)
    r = np.column_stack([cc[:, 0] * 1e-3, cc[:, 1] * 1e-3, cc[:, 2] * 1e-3])
    M0 = np.cross(r, F).sum(0)          # N.m about the global origin
    return Ftot, M0, float(v[sel].sum()), float(mm.sum())


def main():
    tri = load_stl(STL)
    v, cen, m = mesh_moments(tri)
    V = float(v.sum()); mtot = float(m.sum())
    com = (m[:, None] * cen).sum(0) / mtot
    print("STL %d tris  V %.2f mm3  mass %.4f g  COM (%.2f, %.2f, %.2f) mm"
          % (len(tri), V, mtot * 1e3, *com))
    out = dict(rpm=RPM, omega=OMEGA, volume_mm3=V, mass_g=mtot * 1e3,
               com_mm=[float(x) for x in com], cuts={})
    for x0 in (11.52, 12.0, 12.5, 13.0, 14.0, 15.0, 20.0, 30.0):
        P = section_loop(tri, x0)
        s = poly_props(P)
        F, M0, vv, mm = band(tri, x0)
        c0 = np.array([x0 * 1e-3, s["Cy"] * 1e-3, s["Cz"] * 1e-3])
        Mc = M0 - np.cross(c0, F)       # N.m about the cut centroid
        print("\nx=%.2f  loop pts %d  A %.2f mm2  C=(%.2f, %.2f)  chord %.2f  "
              "y_span %.2f z_span %.2f" % (x0, len(P), s["A"], s["Cy"], s["Cz"],
                                          s["chord"], s["y_span"], s["z_span"]))
        print("   I1 %.1f  I2 %.1f  theta %.1f deg  u_max %.2f  w_max %.2f"
              % (s["I1"], s["I2"], s["theta_deg"], s["u_max"], s["w_max"]))
        print("   F = (%.2f, %.2f, %.2f) N |F|=%.2f   M_cut=(%.1f, %.1f, %.1f) N.mm"
              % (F[0], F[1], F[2], np.linalg.norm(F),
                 Mc[0] * 1e3, Mc[1] * 1e3, Mc[2] * 1e3))
        out["cuts"]["%.2f" % x0] = dict(section=s,
                                        F_N=[float(x) for x in F],
                                        M_cut_Nmm=[float(x * 1e3) for x in Mc],
                                        volume_mm3=vv, mass_g=mm * 1e3)

    # beam stress at the root cut
    s = out["cuts"]["11.52"]["section"]
    c0 = np.array([11.52e-3, s["Cy"] * 1e-3, s["Cz"] * 1e-3])
    F, M0, _, _ = band(tri, 11.52)
    Mc = M0 - np.cross(c0, F)
    N = F[0]
    th = math.radians(s["theta_deg"])
    # moment vector components in the (y,z) plane: M_y, M_z; project on the
    # principal axes u (along the section's long direction) and w
    My, Mz = Mc[1] * 1e3, Mc[2] * 1e3
    Mu = My * math.cos(th) + Mz * math.sin(th)
    Mw = -My * math.sin(th) + Mz * math.cos(th)
    sig_N = N / s["A"]
    sig_b = abs(Mu) * s["u_max"] / s["I1"] + abs(Mw) * s["w_max"] / s["I2"]
    print("\nROOT BEAM CHECK at x=11.52 mm (45500 rpm, spin Z)")
    print("  N=%.1f N  My=%.1f  Mz=%.1f N.mm   Mu=%.1f  Mw=%.1f" % (N, My, Mz, Mu, Mw))
    print("  A=%.2f  I1=%.2f I2=%.2f  u_max=%.2f w_max=%.2f  theta=%.1f"
          % (s["A"], s["I1"], s["I2"], s["u_max"], s["w_max"], s["theta_deg"]))
    print("  axial %.1f MPa + bending %.1f MPa = %.1f MPa"
          % (sig_N, sig_b, sig_N + sig_b))
    out["beam_root"] = dict(N_N=float(N), My_Nmm=float(My), Mz_Nmm=float(Mz),
                            Mu_Nmm=float(Mu), Mw_Nmm=float(Mw),
                            axial_MPa=float(sig_N), bending_MPa=float(sig_b),
                            combined_MPa=float(sig_N + sig_b))
    json.dump(out, open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                     "round60_section.json"), "w"), indent=1)
    print("\nwrote round60_section.json")


if __name__ == "__main__":
    main()
