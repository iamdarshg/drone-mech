"""Cantilever beam FE plus Theodorsen strip aeroelasticity, ported into the repo.

Why this file exists
  The flutter and beam code that produced the structural numbers in
  D:\\ep-audit-evidence\\gripen\\struct\\ lived only in that scratch tree. The
  repository could quote V_flutter = 147.4 m/s for the fin without being able
  to recompute it, so no downstream model could ask "and what happens when the
  mass or the stiffness changes". This is that maths, moved in with its
  provenance intact, so the coupled solve in airframe_coupling.py can call it.

Provenance
  - Section properties: thin-walled NACA contour integration. Closed single
    cell for J, and the unbonded seam value kept alongside because a printed
    skin with an unglued trailing edge is the real risk, not a curiosity.
  - Beam: 2-node Hermite bending + linear torsion, cantilever at node 0.
  - Unsteady aero: Theodorsen 2-D strip theory at reduced frequency k, with
    the lift-deficiency function from Hankel functions.
  - Method for flutter: the k-method eigenvalue sweep, tracking each branch
    continuously in k, then a determinant residual check at the root.

What this is NOT
  No 3-D panel method, no finite wing correction beyond a 2-D strip
  idealisation, no composite layup, no contact, no buckling. The eaf = 0.45
  effective-aerofoil fraction baked into the reference numbers is an
  assumption, not a measurement, and it is carried here as a parameter rather
  than hidden.
"""

import numpy as np
from scipy.linalg import eigh
from scipy.special import hankel2

RHO_AIR = 1.225


# ------------------------------------------------------------------ sections
def naca_contour(c, tmax, n=121):
    """Closed NACA 4-digit thickness line for chord c.

    tmax is an ABSOLUTE thickness in the same units as c, not a t/c ratio --
    the measured geometry stores `thick` in metres (0.0088 at the fin root for
    a 0.4299 m chord), so the ratio is formed here. Treating tmax as t/c
    directly makes every section 2.3x too thin and every Ix 5.4x too small,
    which is a whole flutter speed of error.

    The duplicated trailing/leading-edge points are dropped (up[:-1], lo[:-1])
    so the contour closes without a zero-length segment, which would otherwise
    enter `ds` as a spurious node.
    """
    beta = np.linspace(0.0, np.pi, n)
    x = 0.5 * (1.0 - np.cos(beta))
    tc = tmax / c
    yt = 5.0 * tc * (0.2969 * np.sqrt(x) - 0.1260 * x - 0.3516 * x**2
                     + 0.2843 * x**3 - 0.1036 * x**4)
    up = np.column_stack([x * c, yt * c])
    lo = np.column_stack([x[::-1] * c, -yt[::-1] * c])
    return np.vstack([up[:-1], lo[:-1]])


def section_props(c, tmax, t_wall, n=121):
    """Thin-walled properties of one section, in SI (m, m^2, m^4).

    Ix is about the chord line (bending due to lift), Iy about the thickness
    axis, J the closed-cell torsion constant. J_open is the same wall with the
    seam unbonded; the ratio J_open/J is the price of a bad glue line.
    """
    p = naca_contour(c, tmax, n)
    q = np.roll(p, -1, axis=0)
    ds = np.hypot(q[:, 0] - p[:, 0], q[:, 1] - p[:, 1])
    s = ds.sum()
    a0 = 0.5 * abs(np.sum(p[:, 0] * q[:, 1] - q[:, 0] * p[:, 1]))
    ix = t_wall * np.sum(ds * (p[:, 1]**2 + p[:, 1] * q[:, 1] + q[:, 1]**2) / 3.0)
    iy = t_wall * np.sum(ds * (p[:, 0]**2 + p[:, 0] * q[:, 0] + q[:, 0]**2) / 3.0)
    ymax = np.abs(p[:, 1]).max()
    j = 4.0 * a0**2 * t_wall / s
    j_open = np.sum(ds * t_wall**3) / 3.0
    return dict(A0=a0, s=s, Ix=ix, Iy=iy, ymax=ymax, J=j, J_open=j_open,
                Z=ix / ymax if ymax > 0 else np.nan,
                A_shell=s * t_wall, c=c, tmax=tmax, t=t_wall)


# ---------------------------------------------------------------- beam FE
def _kb(L, ei):
    return ei / L**3 * np.array([
        [12, 6 * L, -12, 6 * L],
        [6 * L, 4 * L**2, -6 * L, 2 * L**2],
        [-12, -6 * L, 12, -6 * L],
        [6 * L, 2 * L**2, -6 * L, 4 * L**2]], float)


def _mb(L, m):
    return m * L / 420.0 * np.array([
        [156, 22 * L, 54, -13 * L],
        [22 * L, 4 * L**2, 13 * L, -3 * L**2],
        [54, 13 * L, 156, -22 * L],
        [-13 * L, -3 * L**2, -22 * L, 4 * L**2]], float)


def beam_matrices(x, EI, GJ, m, Ip):
    """Global K and M for a beam whose nodes are at span stations x.

    Three DOF per node: bending w, rotation theta, torsion phi.
    """
    nn = len(x)
    K = np.zeros((3 * nn, 3 * nn))
    M = np.zeros((3 * nn, 3 * nn))
    for e in range(nn - 1):
        L = x[e + 1] - x[e]
        ei, gj = 0.5 * (EI[e] + EI[e + 1]), 0.5 * (GJ[e] + GJ[e + 1])
        mm, ip = 0.5 * (m[e] + m[e + 1]), 0.5 * (Ip[e] + Ip[e + 1])
        dofs = [3 * e, 3 * e + 1, 3 * e + 2, 3 * e + 3, 3 * e + 4, 3 * e + 5]
        sub = np.zeros((6, 6))
        sub[np.ix_([0, 1, 3, 4], [0, 1, 3, 4])] = _kb(L, ei)
        sub[np.ix_([2, 5], [2, 5])] = gj / L * np.array([[1., -1.], [-1., 1.]])
        K[np.ix_(dofs, dofs)] += sub
        subm = np.zeros((6, 6))
        subm[np.ix_([0, 1, 3, 4], [0, 1, 3, 4])] = _mb(L, mm)
        subm[np.ix_([2, 5], [2, 5])] = ip * L / 6.0 * np.array([[2., 1.], [1., 2.]])
        M[np.ix_(dofs, dofs)] += subm
    return K, M


def _hermite(xi, L):
    return np.array([1 - 3 * xi**2 + 2 * xi**3,
                     L * (xi - 2 * xi**2 + xi**3),
                     3 * xi**2 - 2 * xi**3,
                     L * (-xi**2 + xi**3)])


def solve_beam(x, EI, GJ, m, Ip, q, mz=None):
    """Static cantilever response to a spanwise lift and pitching moment.

    q  : lift per unit span [N/m], applied at the elastic axis
    mz : torque per unit span [N m/m] about the elastic axis
    Returns per-node w, theta, phi plus the root reactions.
    """
    nn = len(x)
    K, M = beam_matrices(x, EI, GJ, m, Ip)
    F = np.zeros(3 * nn)
    for e in range(nn - 1):
        L = x[e + 1] - x[e]
        qe = 0.5 * (q[e] + q[e + 1])
        me = 0.5 * (mz[e] + mz[e + 1]) if mz is not None else 0.0
        v = np.array([qe * L / 2.0, qe * L**2 / 12.0,
                      me * L / 2.0,
                      qe * L / 2.0, -qe * L**2 / 12.0,
                      me * L / 2.0])
        F[3 * e:3 * e + 6] += v
    free = np.arange(3, 3 * nn)
    d = np.zeros(3 * nn)
    d[free] = np.linalg.solve(K[np.ix_(free, free)], F[free])
    r = K @ d - F
    # Reaction at the clamped node 0. The three DOF are (w, theta, phi), so the
    # three reactions are a shear force, a bending moment and a torque. They are
    # SCALARS, not arrays: indexing them is a bug, and the names say which is
    # which rather than reusing Mx/My axes that mean nothing here.
    return dict(w=d[0::3], theta=d[1::3], phi=d[2::3], d=d,
                reaction_shear_N=float(r[0]),
                reaction_bending_Nm=float(r[1]),
                reaction_torque_Nm=float(r[2]))


def statics_MV(x, q):
    """Root-referenced shear and bending moment by integrating the span load.

    Independent of the FE solve on purpose: if the two disagree the FE or the
    load application is wrong, and computing it once by each route is how that
    gets noticed.
    """
    x = np.asarray(x, float)
    q = np.asarray(q, float)
    v = np.zeros_like(q)
    mom = np.zeros_like(q)
    for i in range(len(x) - 1, -1, -1):
        if i == len(x) - 1:
            v[i] = 0.0
            mom[i] = 0.0
        else:
            dx = x[i + 1] - x[i]
            v[i] = v[i + 1] + 0.5 * (q[i] + q[i + 1]) * dx
            mom[i] = mom[i + 1] + v[i + 1] * dx + 0.5 * (q[i] * dx) * (dx / 3.0) \
                + 0.5 * (q[i + 1] * dx) * (2.0 * dx / 3.0)
    return mom, v


def beam_modes(K, Mmat, nmodes=4):
    """Cantilever modes: the first three DOFs of node 0 are fixed.

    scipy.linalg.eigh, not numpy's: the generalised problem needs a second
    matrix, and numpy's eigh has no such overload. Ported straight from the
    reference implementation for that reason.
    """
    nd = K.shape[0]
    free = np.arange(3, nd)
    lam, vec = eigh(K[np.ix_(free, free)], Mmat[np.ix_(free, free)])
    full = np.zeros((nd, nmodes))
    full[free, :] = vec[:, :nmodes]
    f = np.sqrt(np.maximum(lam[:nmodes], 0.0)) / (2 * np.pi)
    return f, full


def modal_matrices(K, Mmat, phis):
    return phis.T @ K @ phis, phis.T @ Mmat @ phis


# ------------------------------------------------------------------- aero
def theodorsen_C(k):
    """C(k) = H1(2) / (H1(2) + i H0(2)); the k -> infinity limit is 0.5.

    hankel2 overflows to nan above k ~ 50, so the limit is used there.
    """
    k = np.atleast_1d(np.asarray(k, float))
    kk = np.clip(np.abs(k), 1e-6, 50.0)
    H1 = hankel2(1, kk)
    H0 = hankel2(0, kk)
    C = H1 / (H1 + 1j * H0)
    C = np.where(np.isfinite(C), C, 0.5 + 0j)
    return C if C.size > 1 else C[0]


def strip_weights(y):
    """Trapezoid span weights, so a per-unit-span load sums to a force."""
    y = np.asarray(y, float)
    if y.size < 2:
        return np.ones_like(y)
    dy = np.diff(y)
    w = np.zeros_like(y)
    w[:-1] += 0.5 * dy
    w[1:] += 0.5 * dy
    return w


def generalised_aero(k, y, chord, ea_frac, hmodes, amodes, rho=RHO_AIR):
    """Non-dimensional unsteady strip loads, F_i = rho V^2 sum_j A[i,j] q_j."""
    nm = len(hmodes)
    A = np.zeros((nm, nm), dtype=complex)
    Ck = theodorsen_C(k)
    dy = strip_weights(y)
    for yi, ci, wi in zip(y, chord, dy):
        b = 0.5 * ci
        a = 2.0 * ea_frac - 1.0
        h = np.array([f(yi) for f in hmodes])
        al = np.array([f(yi) for f in amodes])
        Lh = -np.pi * k**2 + 2 * np.pi * 1j * k * Ck
        La = (1j * np.pi * k * b + np.pi * a * k**2 * b
              + 2 * np.pi * b * Ck + 2 * np.pi * 1j * k * b * (0.5 - a) * Ck)
        Mh = -np.pi * a * b * k**2 + 2 * np.pi * 1j * k * b * (a + 0.5) * Ck
        Ma = (-1j * np.pi * b**2 * k * (0.5 - a) + np.pi * b**2 * k**2 * (1 / 8 + a**2)
              + 2 * np.pi * b**2 * (a + 0.5) * Ck
              + 2 * np.pi * 1j * k * b**2 * (a + 0.5) * (0.5 - a) * Ck)
        A += wi * (np.outer(h, Lh * h + La * al) + np.outer(al, Mh * h + Ma * al))
    return A


def steady_aero(y, chord, ea_frac, hmodes, amodes, rho=RHO_AIR):
    """Steady (k = 0, C = 1) non-dimensional stiffness matrix A0."""
    nm = len(hmodes)
    A0 = np.zeros((nm, nm))
    dy = strip_weights(y)
    for yi, ci, wi in zip(y, chord, dy):
        b = 0.5 * ci
        a = 2.0 * ea_frac - 1.0
        h = np.array([f(yi) for f in hmodes])
        al = np.array([f(yi) for f in amodes])
        A0 += wi * (np.outer(h, 2 * np.pi * b * al)
                    + np.outer(al, 2 * np.pi * b**2 * (a + 0.5) * al))
    return A0


def divergence(Kq, A0, rho=RHO_AIR):
    """Steady divergence from det(K - q A0) = 0.

    A0 is rank deficient (pure bending carries no steady incidence), so det
    A0 = 0 and the quadratic collapses to one root. Handled both ways: the
    general quadratic when |det A0| is meaningful, otherwise the linear form.
    """
    c1 = (Kq[0, 0] * A0[1, 1] + Kq[1, 1] * A0[0, 0]
          - Kq[0, 1] * A0[1, 0] - Kq[1, 0] * A0[0, 1])
    detK = Kq[0, 0] * Kq[1, 1] - Kq[0, 1] * Kq[1, 0]
    detA = A0[0, 0] * A0[1, 1] - A0[0, 1] * A0[1, 0]
    if abs(detA) > 1e-12 * max(abs(A0).max()**2, 1e-30):
        roots = np.roots([detA, -c1, detK])
        qs = [r.real for r in roots if abs(r.imag) < 1e-9 and r.real > 0]
        q = min(qs) if qs else np.nan
    else:
        q = detK / c1 if c1 != 0 else np.nan
    return (np.sqrt(2 * q / rho) if (q == q and q > 0) else np.nan), q


def vg_point(k, Kq, Mq, y, chord, ea_frac, hm, am, b_ref, rho=RHO_AIR):
    """(V, f, g) for every aeroelastic root at one reduced frequency k.

    The formulation matters and getting it wrong is not a small error. With
    harmonic motion at omega and k = omega*b/V:

        (K - omega^2 M) q = rho V^2 A(k) q ,  V^2 = omega^2 b^2 / k^2
        => K q = omega^2 [ M + rho (b^2/k^2) A(k) ] q

    Adding artificial damping gives omega^2 = (1+ig) lambda, so
    g = -Im(lambda)/Re(lambda) and V = sqrt(Re lambda) * b / k.

    The tempting rearrangement B = rho*A + (k^2/b^2)*M is (b^2/k^2) times the
    correct B. It scales lambda by (b/k)^2, which flips the sign of g AND makes
    V wrong by (b/k)^2. That was the root cause of every failed flutter attempt
    in the scratch tree, so it is spelled out here rather than fixed silently.
    """
    A = generalised_aero(k, y, chord, ea_frac, hm, am, rho)
    Bm = Mq + rho * (b_ref**2 / k**2) * A
    lam = np.linalg.eigvals(np.linalg.solve(Bm, Kq))
    lam = lam[np.isfinite(lam) & (np.real(lam) > 0)]
    if lam.size == 0:
        return np.zeros(0), np.zeros(0), np.zeros(0)
    omega = np.sqrt(np.real(lam))
    g = -np.imag(lam) / np.real(lam)
    return omega * b_ref / k, omega / (2 * np.pi), g


def vg_sweep(Kq, Mq, y, chord, ea_frac, hm, am, b_ref, rho=RHO_AIR,
             nk=600, kmin=1e-3, kmax=2.0):
    """Full k sweep as one table of (k, V, f, g) rows."""
    rows = []
    for k in np.geomspace(kmin, kmax, nk):
        V, f, g = vg_point(k, Kq, Mq, y, chord, ea_frac, hm, am, b_ref, rho)
        for Vi, fi, gi in zip(V, f, g):
            rows.append((k, Vi, fi, gi))
    return np.array(rows)


def first_crossing(tab, branch_f0, ftol=0.35, Vmin=1.0, Vmax=1e4):
    """Lowest V where the branch that starts near branch_f0 changes g sign.

    g > 0 is stable (damping must be added to reach neutral), g < 0 is growing,
    so flutter is a + -> - crossing with increasing V. Branch membership is by
    frequency proximity at each k, not by eigenvalue ordering, because the
    ordering is not continuous through a coalescence.
    """
    tab = tab[np.isfinite(tab).all(axis=1)]
    if len(tab) == 0:
        return None
    keep = []
    for k in np.unique(tab[:, 0]):
        sub = tab[tab[:, 0] == k]
        sub = sub[np.abs(sub[:, 2] - branch_f0) < ftol * max(branch_f0, 1.0)]
        if len(sub):
            keep.append(sub[np.argmin(np.abs(sub[:, 2] - branch_f0))])
    if not keep:
        return None
    o = np.array(keep)
    o = o[np.argsort(o[:, 1])]
    for i in range(len(o) - 1):
        if o[i, 3] > 0 >= o[i + 1, 3] and Vmin < o[i, 1] < Vmax:
            fr = o[i, 3] / (o[i, 3] - o[i + 1, 3])
            return dict(V=o[i, 1] + fr * (o[i + 1, 1] - o[i, 1]),
                        f=o[i, 2] + fr * (o[i + 1, 2] - o[i, 2]),
                        k=o[i, 0] + fr * (o[i + 1, 0] - o[i, 0]),
                        g_before=o[i, 3], g_after=o[i + 1, 3],
                        npts=len(o), tab=o)
    return None


def flutter_residual(V, f, Kq, Mq, y, chord, ea_frac, hm, am, b_ref, rho=RHO_AIR):
    """|det(K - w^2 M - rho V^2 A)| / scale^n at a claimed root.

    A flutter speed is only reported when this is small; the reference runs
    used < 1e-3. Without it a branch does not have to close at all and any
    crossing looks like a flutter point.
    """
    om = 2 * np.pi * f
    k = om * b_ref / V
    A = generalised_aero(k, y, chord, ea_frac, hm, am, rho)
    T1, T2, T3 = Kq, om**2 * Mq, rho * V**2 * A
    D = T1 - T2 - T3
    sc = max(np.abs(T1).max(), np.abs(T2).max(), np.abs(T3).max())
    return abs(np.linalg.det(D)) / sc**Kq.shape[0]