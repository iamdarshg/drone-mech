"""Blade-element / momentum theory (BEMT) for a ducted-fan rotor.

Formulation
-----------
Annulus momentum with swirl, in the *induced-velocity* form so that V0 = 0
(static) is not singular:

    dT/dr = 4*pi*rho*r*u*vi*F            u = V0 + vi        (axial momentum)
    dQ/dr = 4*pi*rho*u*omega*r^3*a'*F    w = omega*r*a'      (swirl momentum)
    dT/dr = 0.5*rho*W^2*B*c*Cn           Cn = Cl cos(phi) - Cd sin(phi)
    dQ/dr = 0.5*rho*W^2*B*c*Ct*r         Ct = Cl sin(phi) + Cd cos(phi)
    W = sqrt(u^2 + (omega*r - w)^2)      phi = atan2(u, omega*r - w)

In this model the annuli are independent (no radial induction coupling), so
each one is solved on its own: brentq on the axial-momentum residual with the
swirl induction a' updated until consistent.  This is robust at static, where
the classic a-iteration is singular (a -> 1).  Prandtl tip+hub loss uses the
current iterate's phi; the section polar comes from edf_common
(compressibility corrected).  No CFD, no "EDF factor": thrust and torque are
the blade integrals, and both momentum residuals are reported so the user can
see whether the solution is actually converged.

Installed (ducted) thrust
-------------------------
The rotor is treated as an isolated disk and the duct system enters as an
explicit total-pressure loss at the fan face:

    T_installed = T_rotor - K_duct * A_d * 0.5*rho*Va^2

K_duct is an input whose provenance is duct.py.  "Rotor" numbers are solver
output; "installed" numbers carry that K.

Run:
    python bemt.py --validate
    python bemt.py --case 78.1 44000 0.0      # D mm, rpm, V0 m/s
"""
import argparse
import json
import math

import numpy as np
from scipy.optimize import brentq

import edf_common as C
import edf_common as CV          # viscosity/kinematics, aliased for clarity
from airfoil import polar as airfoil_polar   # spanwise section model


def annulus_grid(R, r_hub, n):
    xi = 0.5 * (1.0 - np.cos(np.linspace(0.0, math.pi, n + 1)))
    r_edges = r_hub + (R - r_hub) * xi
    r = 0.5 * (r_edges[1:] + r_edges[:-1])
    return r_edges, r, np.diff(r_edges), (r - r_hub) / (R - r_hub)


def solve_rotor(D, B, rpm, V0=0.0, r_hub_ratio=None, chord_tip_ratio=0.32,
                beta_tip_deg=22.0, beta_root_deg=50.0, n=140,
                use_loss=True, use_profile_drag=True, cd0_scale=1.0,
                duct_K=0.0, rho=C.RHO, geom=None, max_outer=30,
                return_annuli=False, sections=None):
    """Solve one operating point.  Returns a dict of scalars.

    chord_tip_ratio : c_tip / R
    beta_*_deg      : geometric pitch (zero-lift line) at root / tip
    geom            : optional (r_edges, chord, beta_rad) to override the
                      schedule (used by the manufactured-solution test)
    sections        : optional airfoil.SectionSchedule (or a list of Sections,
                      one per annulus). When given, each annulus evaluates its
                      own polar -- thickness, camber and Reynolds all vary with
                      radius. When None, the legacy single global polar in
                      edf_common is used, so old results stay comparable.
    """
    R = D / 2.0
    if geom is not None:
        r_edges, chord, beta = geom
        r = 0.5 * (r_edges[1:] + r_edges[:-1])
        dr = np.diff(r_edges)
        r_hub = r_edges[0]
        n = len(r)
    else:
        r_hub = (C.D_HUB / 2.0 / R * (D / C.D_EXPANDED) if r_hub_ratio is None
                 else r_hub_ratio) * R
        r_hub = min(r_hub, 0.45 * R)
        r_edges, r, dr, rn = annulus_grid(R, r_hub, n)
        chord = chord_tip_ratio * R * np.array([C.chord_schedule(x) for x in rn])
        beta = np.radians(np.array([C.twist_schedule(x, beta_tip_deg, beta_root_deg)
                                    for x in rn]))

    # ---- per-annulus section lookup --------------------------------------
    # Resolve to a per-annulus list so the hot loop does no scheduling work.
    if sections is None:
        secs = None
    else:
        from airfoil import SectionSchedule
        r_norm = (r - r_hub) / max(R - r_hub, 1e-12)
        if isinstance(sections, SectionSchedule):
            secs = [sections.at(float(x)) for x in r_norm]
        else:
            secs = list(sections)
            if len(secs) == 1:
                secs = secs * n
            if len(secs) != n:
                raise ValueError(
                    f"sections has {len(secs)} entries for {n} annuli; pass a "
                    f"SectionSchedule or exactly one Section per annulus")
    omega = 2.0 * math.pi * rpm / 60.0

    def blade(vi, ap, i):
        u = V0 + vi
        vt = max(omega * r[i] * (1.0 - ap), 1e-3)
        W = math.hypot(u, vt)
        phi = math.atan2(u, vt)
        if secs is None:
            cl, cd = C.section_polar(math.degrees(beta[i] - phi), W / C.A_SOUND)
        else:
            cl, cd = airfoil_polar(secs[i], math.degrees(beta[i] - phi),
                                   W / C.A_SOUND, W * chord[i] / CV.NU)
        if not use_profile_drag:
            cd = 0.0
        cd *= cd0_scale
        cn = cl * math.cos(phi) - cd * math.sin(phi)
        ct = cl * math.sin(phi) + cd * math.cos(phi)
        F = C.prandtl(B, r[i], R, r_hub, phi) if use_loss else 1.0
        q = 0.5 * rho * W * W * B * chord[i]
        return q * cn, q * ct * r[i], F, phi, cl, cd

    vi = np.empty(n); ap = np.empty(n); phis = np.empty(n)
    cls = np.empty(n); cds = np.empty(n); Fs = np.empty(n)
    valid = np.ones(n, dtype=bool)
    for i in range(n):
        lo, hi = 1e-4, max(4.0 * omega * r[i], 8.0)

        def resid_T(x, a_p):
            dT, _, F, _, _, _ = blade(x, a_p, i)
            return dT - 4.0 * math.pi * rho * r[i] * (V0 + x) * x * F

        def at_ap(a_p):
            """Solve the axial equation for this a', return (vi, dQ, F)."""
            if resid_T(lo, a_p) * resid_T(hi, a_p) > 0:
                return None
            x = brentq(resid_T, lo, hi, args=(a_p,), xtol=1e-8, rtol=1e-11,
                       maxiter=100)
            _, dQ, F, _, _, _ = blade(x, a_p, i)
            return x, dQ, F

        def resid_Q(a_p):
            s = at_ap(a_p)
            if s is None:
                return 1e9
            x, dQ, F = s
            return dQ - 4.0 * math.pi * rho * (V0 + x) * omega * r[i] ** 3 * a_p * F

        first = at_ap(0.0)
        if first is None:
            vi[i], ap[i], valid[i] = 0.20 * omega * r[i], 0.0, False
        else:
            # bracket the swirl equation, warm-started from the previous annulus
            ap_lo = max(0.0, ap[i - 1] - 0.08) if i else 0.0
            ap_hi = min(0.4999, ap[i - 1] + 0.08) if i else 0.4999
            r_lo, r_hi = resid_Q(ap_lo), resid_Q(ap_hi)
            if not (r_lo * r_hi <= 0 and abs(r_lo) < 1e8 and abs(r_hi) < 1e8):
                grid = [0.0, 0.02, 0.05, 0.08, 0.12, 0.18, 0.25, 0.33, 0.40, 0.46, 0.4999]
                vals = [resid_Q(x) for x in grid]
                found = False
                for j in range(1, len(grid)):
                    if vals[j - 1] >= 0.0 > vals[j]:
                        ap_lo, ap_hi = grid[j - 1], grid[j]
                        found = True
                        break
                if not found:
                    ap_lo = ap_hi = None
            if ap_lo is not None and ap_hi is not None and ap_lo < ap_hi:
                ap[i] = brentq(resid_Q, ap_lo, ap_hi, xtol=1e-9, rtol=1e-11,
                               maxiter=100)
                vi[i] = at_ap(ap[i])[0]
            else:                               # no swirl root: pure axial
                ap[i] = 0.0
                vi[i] = first[0]
                valid[i] = False
        _, _, Fs[i], phis[i], cls[i], cds[i] = blade(vi[i], ap[i], i)

    dT = np.empty(n); dQ = np.empty(n)
    for i in range(n):
        dT[i], dQ[i], Fs[i], phis[i], cls[i], cds[i] = blade(vi[i], ap[i], i)
        if not valid[i]:          # hub loss core: no through-flow solution
            dT[i] = dQ[i] = 0.0
    T = float(np.sum(dT * dr)); Q = float(np.sum(dQ * dr))
    mdot = float(np.sum(2.0 * math.pi * r * rho * (V0 + vi) * dr * valid))
    A_d = math.pi * (R * R - r_hub * r_hub)
    A_valid = float(np.sum(2.0 * math.pi * r * dr * valid))
    Va = mdot / (rho * A_valid) if (mdot > 0 and A_valid > 0) else 0.0
    T_inst = T - duct_K * A_d * 0.5 * rho * Va * Va
    P = Q * omega
    vi_mass = T / mdot if mdot > 0 else 0.0
    # ---- power decomposition -------------------------------------------------
    # P_induced = sum dT*u ; P_profile = sum (section drag torque)*omega ;
    # the remainder is the swirl (wake-rotation) power.  A real EDF carries an
    # outlet guide vane row that turns the swirl back to axial, recovering it
    # as static pressure; without OGVs it is charged as loss.  Both are
    # reported: FM_bare (no stators) and FM_ogv (swirl recovered).
    P_ind = 0.0; P_prof = 0.0; P_sw = 0.0
    for i in range(n):
        if not valid[i]:
            continue
        W = math.hypot(V0 + vi[i], omega * r[i] * (1.0 - ap[i]))
        qq = 0.5 * rho * W * W * B * chord[i]
        dQ_prof = qq * cds[i] * math.cos(phis[i]) * r[i]
        P_ind += dT[i] * (V0 + vi[i]) * dr[i]
        P_prof += dQ_prof * omega * dr[i]
    P_sw = max(P - P_ind - P_prof, 0.0)
    P_eff = P_ind + P_prof                      # OGV-equipped duct
    vi_id = momentum_limit(T, A_d, V0, rho)
    P_ideal = T * (V0 + vi_id)
    rt = dT - 4.0 * math.pi * rho * r * (V0 + vi) * vi * Fs
    rq = dQ - 4.0 * math.pi * rho * (V0 + vi) * omega * r ** 3 * ap * Fs
    out = dict(
        D=D, B=B, rpm=rpm, V0=V0, T=T, T_inst=T_inst, Q=Q, P=P,
        eta=(T * V0 / P if (V0 > 0 and P > 1e-9) else 0.0),
        FM=(P_ideal / P if P > 1e-9 else 0.0), mdot=mdot, Va=Va, vi_mean=vi_mass,
        # --- power split -----------------------------------------------------
        # P_ind + P_prof + P_sw = P.  A duct with an outlet guide vane row turns
        # the swirl back to axial and recovers P_sw, giving P_eff and FM_ogv;
        # a bare rotor (no stators) charges it as loss.  Both are reported so
        # the reader can see which one a quoted number used.
        P_ind=P_ind, P_prof=P_prof, P_sw=P_sw, P_eff=P_eff, P_ideal=P_ideal,
        FM_ogv=(P_ideal / P_eff if P_eff > 1e-9 else 0.0),
        swirl_frac=(P_sw / P if P > 1e-9 else 0.0),
        eta_ogv=(T * V0 / P_eff if (V0 > 0 and P_eff > 1e-9) else 0.0),
        A_d=A_d, A_disk=math.pi * R * R, r_hub=r_hub,
        tip_mach=omega * R / C.A_SOUND, tip_speed=omega * R,
        alpha_root=math.degrees(beta[0] - phis[0]),
        alpha_tip=math.degrees(beta[-1] - phis[-1]),
        cl_max=float(np.max(np.abs(cls))), cl_tip=float(cls[-1]),
        cd_mean=float(np.mean(cds)), loss_tip=float(Fs[-1]),
        n_invalid=int((~valid).sum()), area_valid_frac=float(A_valid / A_d),
        res_T=(float(np.max(np.abs(rt[valid]))) if valid.any() else float("nan")),
        res_Q=(float(np.max(np.abs(rq[valid]))) if valid.any() else float("nan")),
    )
    if return_annuli:
        out["annuli"] = dict(r=r, chord=chord, beta=np.degrees(beta),
                             phi=np.degrees(phis), cl=cls, cd=cds, vi=vi,
                             ap=ap, valid=valid, dT=dT, dr=dr)
    return out


def momentum_limit(T, A, V0, rho=C.RHO):
    """Induced velocity from momentum theory for a given thrust."""
    return 0.5 * (-V0 + math.sqrt(V0 * V0 + 2.0 * T / (rho * A)))


def manufactured_geometry(D, rpm, vi_d, B, alpha_d_deg, r_hub_ratio=0.35, n=140):
    """Rotor geometry implied by a uniform induced velocity vi_d (ideal disk).

    Both momentum equations are satisfied *by construction*: with a uniform
    axial induction vi_d the swirl induction that carries the blade torque is

        a'(1 - a') = (vi_d / (omega r))^2,   a' = (1 - sqrt(1 - 4*lambda))/2

    (real only where vi_d < omega*r/2 -- i.e. the hub cannot carry the loading).
    Then phi = atan2(vi_d, omega*r*(1-a')), beta = phi + alpha_d and

        c(r) = 8*pi*r*sin^2(phi) / (B*Cl*cos(phi))

    makes the blade thrust match the annulus momentum term at every station, so
    the solver must return T = 2 rho A vi_d^2 with FM = 1.  Losses and profile
    drag are switched off for this test.
    """
    R = D / 2.0
    r_edges, r, dr, rn = annulus_grid(R, r_hub_ratio * R, n)
    omega = 2 * math.pi * rpm / 60.0
    lam = (vi_d / (omega * r)) ** 2
    if np.any(lam > 0.25):
        raise ValueError("vi_d too high for the hub radius: max %.2f m/s"
                         % (0.5 * omega * r[0]))
    ap = 0.5 * (1.0 - np.sqrt(1.0 - 4.0 * lam))
    phi = np.arctan2(vi_d, omega * r * (1.0 - ap))
    mach = np.hypot(vi_d, omega * r * (1.0 - ap)) / C.A_SOUND
    cl = np.array([C.section_polar(alpha_d_deg, m)[0] for m in mach])
    chord = 8.0 * math.pi * r * np.sin(phi) ** 2 / (B * cl * np.cos(phi))
    beta = phi + math.radians(alpha_d_deg)
    return r_edges, chord, beta


def validate(print_table=True):
    rows = []
    for rpm, vi_d in ((44000, 30.0), (20000, 13.0)):
        D, B = 0.0781, 40
        R = D / 2.0; r_hub = 0.35 * R
        T_ref = 2 * C.RHO * math.pi * (R * R - r_hub * r_hub) * vi_d ** 2
        geom = manufactured_geometry(D, rpm, vi_d, B, 4.0)
        s = solve_rotor(D, B, rpm, 0.0, geom=geom, use_loss=False,
                        use_profile_drag=False, n=140)
        rows.append(dict(case=f"manufactured {rpm//1000}k vi={vi_d:.0f}: T",
                         model=s["T"], ref=T_ref, unit="N",
                         note=f"{100*(s['T']/T_ref-1):+.2f} % vs 2*rho*A*vi^2"))
        rows.append(dict(case=f"manufactured {rpm//1000}k vi={vi_d:.0f}: FM",
                         model=s["FM"], ref=1.0, unit="-",
                         note="no drag, no Prandtl loss, swirl-consistent geometry"))
    # grid convergence on the real 7-blade rotor
    fine = solve_rotor(0.0781, 7, 44000, 0.0, n=700)
    for nn in (70, 140, 280):
        s = solve_rotor(0.0781, 7, 44000, 0.0, n=nn)
        rows.append(dict(case=f"grid n={nn}", model=s["T"], ref=fine["T"], unit="N",
                         note=f"{(s['T']/fine['T']-1)*100:+.2f} % vs n=700"))
    s = solve_rotor(0.0781, 7, 44000)
    rows.append(dict(case="blade-vs-momentum residual", model=s["res_T"], ref=s["T"],
                     unit="N", note=f"{100*s['res_T']/s['T']:.3f} % of T"))
    rows.append(dict(case="swirl residual", model=s["res_Q"], ref=s["Q"], unit="N.m",
                     note=f"{100*s['res_Q']/s['Q']:.3f} % of Q"))
    ts = [solve_rotor(0.0781, 7, 44000, v)["T"] for v in (0, 10, 20, 30)]
    mono = all(ts[i] > ts[i + 1] for i in range(len(ts) - 1))
    rows.append(dict(case="T(V0) falls with speed", model=float(mono), ref=1.0,
                     unit="bool", note=", ".join(f"{t:.1f} N" for t in ts)
                     + " at 0/10/20/30 m/s"))
    if print_table:
        print(f"{'validation case':34s} {'model':>12s} {'reference':>12s} {'unit':>5s}  note")
        print("-" * 118)
        for r in rows:
            print(f"{r['case']:34s} {r['model']:12.4f} {r['ref']:12.4f} {r['unit']:>5s}  {r['note']}")
    return rows


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--validate", action="store_true")
    ap.add_argument("--case", nargs=3, type=float, metavar=("D_MM", "RPM", "V0"))
    a = ap.parse_args()
    if a.validate or not a.case:
        validate()
    if a.case:
        d, rpm, v0 = a.case
        s = solve_rotor(d / 1000.0, 7, rpm, v0)
        print(json.dumps({k: (round(v, 5) if isinstance(v, float) else v)
                          for k, v in s.items() if k != "annuli"}, indent=2))
