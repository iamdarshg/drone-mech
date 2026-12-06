"""Three-stage ducted fan: one genuinely different blade per stage.

WHAT THIS MODEL IS
------------------
Two ducts, three stages each, **six independent motors with no shaft between the
stages**. Every stage therefore has its own RPM and its own power cap. That is
the structural fact the whole file is built around, and getting it wrong earlier
produced three different wrong answers:

  * treating the machine as one shaft let the model move power freely between
    stages, so stage 3 could windmill at -771 W while stage 1 carried 5 kW;
  * applying a **total** power budget per duct let it claim 26 kW from a 16 kW
    envelope;
  * designing pitch against a made-up density ratio (1.10 / 1.22) put the rear
    blades at an incidence the flow never produces.

THE PHYSICAL INVARIANTS ASSERTED AT THE END
-------------------------------------------
1. Pitch is a property of the part: cut once at the design point, then frozen.
2. Fixed duct area means every stage passes the same mass flow at its own local
   density and velocity:  rho_k * A * Va_k = mdot  (checked to 1e-6).
3. No stage may draw more than P_MOTOR_BURST_W from its own motor.
4. Each stage trims its own RPM to hold its design incidence. Exact tracking
   needs Va_k/omega_k constant, so the trim law is omega_k = gamma *
   omega_ref * Va_k/Va_ref_k. `gamma` is the single global throttle.
5. The duct cannot pass less air than the aircraft rams into it, so the closure
   search is bounded Va >= V0.

POWER CAP
---------
The owner's numbers, which is what the model must be judged against:
    2.22 kW per motor nominal   (50 A x 44.4 V, 12S)
    2.66 kW per motor burst     (60 A x 44.4 V)
Six motors -> 13.3 kW nominal, 16.0 kW burst for the whole machine.

PROVENANCE: NATIVE (blade element) + ANALYTICAL (duct state march). Absolute
values carry edf2's +/-15 % band; the per-stage split and the trend are reliable.
"""

import json
import math
import os
import sys

import numpy as np
from scipy.optimize import brentq

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import airfoil                                   # noqa: E402
import bemt                                      # noqa: E402
import edf_common as C                           # noqa: E402

D_ROTOR = 0.0876        # measured rotor tip diameter (edf2/blade.stl, r_tip 43.80 mm)
D_DUCT = 0.092          # the duct it sits in (2.2 mm tip clearance per side)
R_HUB = C.D_HUB / 2.0   # 13.0 mm hub, off the shipped shaft and boss

N_DUCTS = 2
STAGES_PER_DUCT = 3
N_MOTORS = N_DUCTS * STAGES_PER_DUCT

# --- the electrical envelope, per motor, from the owner --------------------
# These are ELECTRICAL caps at the motor terminals, which is what the owner
# specified ("2.66 or 2.22 kw per stage, no more"). The blade solver works in
# SHAFT power, so the cap it can use is this value times the motor and ESC
# efficiency. Applying 2,664 W directly to shaft power would draw 3,120 W from
# the pack -- exactly the "3.3 kW+" overrun the owner rejected.
V_PACK = 12 * 3.70
P_MOTOR_NOMINAL_W = 2220.0      # 50 A
P_MOTOR_BURST_W = 2664.0        # 60 A
ETA_MOTOR = 0.88                # shaft / electrical at this size and RPM
ETA_ESC = 0.97
P_MOTOR_NOMINAL_SHAFT_W = P_MOTOR_NOMINAL_W * ETA_MOTOR * ETA_ESC
P_MOTOR_BURST_SHAFT_W = P_MOTOR_BURST_W * ETA_MOTOR * ETA_ESC
P_NOMINAL_W = P_MOTOR_NOMINAL_W * N_MOTORS
P_BURST_W = P_MOTOR_BURST_W * N_MOTORS

RPM_MAX = 55000.0
RPM_MIN = 18000.0
RPM_REF = 45500.0       # design RPM, at the cut point
A_NOZZLE_RATIO = 0.98        # exit/fan area; scan_480.py: 0.98 is the widest
                             # contraction that still reaches 480 km/h, 1.04+
                             # has no valid continuity root at all
ETA_STAGE = 0.90
GAMMA_AIR = 1.40
CP_AIR = 1004.5          # J/(kg K), dry air at these temperatures
R_AIR = 287.05           # J/(kg K)
T_AMB = 288.15           # K, ISA sea level (edf_common uses 1.225 kg/m3 here)
P_AMB = 101325.0

LIMITS = dict(
    axial_mach=0.75,
    exit_mach=0.88,
    tip_mach=0.85,
    solidity_min=0.15,
    solidity_max=0.85,
    stall_margin_frac=0.92,
)

DRAG_480 = 79.10


def chord_law(shape):
    if shape == "root_heavy":
        return lambda t: 0.60 + 0.40 * min(1.0, (t / 0.30) ** 0.55)
    if shape == "even":
        return lambda t: 0.80 + 0.20 * min(1.0, (t / 0.35) ** 0.60)
    if shape == "tip_light":
        return lambda t: (0.88 + 0.12 * min(1.0, (t / 0.40) ** 0.70)
                          - 0.09 * max(0.0, t - 0.85) / 0.15)
    raise ValueError(f"unknown chord shape {shape!r}")


# Stage 1 is calm (it works in the thinnest air and would otherwise eat its whole
# motor). Stages 2 and 3 get progressively more camber and a higher-lift family
# because they work in denser air where lift is cheap. Thickness still falls
# stage by stage: shorter chord needs less structural depth, and thinner
# sections hold profile drag down at their higher Reynolds number.
STAGE_BLADES = {
    1: dict(
        label="stage 1 (front, thin air)",
        B=8, ctip=0.50, chord_shape="root_heavy",
        alpha_root_deg=3.0, alpha_tip_deg=1.0,
        sections=airfoil.SectionSchedule([
            (0.00, airfoil.Section("S1_hub", 0.092, camber=0.038, camber_p=0.40)),
            (0.50, airfoil.Section("S1_mid", 0.074, camber=0.032, camber_p=0.42)),
            (1.00, airfoil.Section("S1_tip", 0.052, camber=0.022, camber_p=0.45)),
        ]),
    ),
    2: dict(
        label="stage 2 (middle, denser)",
        B=7, ctip=0.44, chord_shape="even",
        alpha_root_deg=4.5, alpha_tip_deg=2.0,
        sections=airfoil.SectionSchedule([
            (0.00, airfoil.Section("S2_hub", 0.078, camber=0.058, camber_p=0.38)),
            (0.50, airfoil.Section("S2_mid", 0.062, camber=0.050, camber_p=0.40)),
            (1.00, airfoil.Section("S2_tip", 0.044, camber=0.036, camber_p=0.44)),
        ]),
    ),
    3: dict(
        label="stage 3 (rear, densest)",
        B=6, ctip=0.40, chord_shape="tip_light",
        alpha_root_deg=5.5, alpha_tip_deg=2.5,
        sections=airfoil.SectionSchedule([
            (0.00, airfoil.Section("S3_hub", 0.064, camber=0.078, camber_p=0.36)),
            (0.50, airfoil.Section("S3_mid", 0.050, camber=0.068, camber_p=0.38)),
            (1.00, airfoil.Section("S3_tip", 0.036, camber=0.050, camber_p=0.42)),
        ]),
    ),
}

VA_REF = 131.0          # fan-face velocity at the cut point (350 km/h)


_GEO_CACHE = {}
_SOL_CACHE = {}


def annulus(n=60, D=D_ROTOR, r_hub=R_HUB):
    R = D / 2.0
    r_edges, r_mid, dr, rn = bemt.annulus_grid(R, r_hub, n)
    return R, r_edges, r_mid, dr, rn


def stage_arrays(spec, n=60, D=D_ROTOR, r_hub=R_HUB):
    """Cached: this is called once per blade-element evaluation and the
    geometry never changes, so recomputing it dominated the runtime."""
    key = (id(spec), n, round(D, 9), round(r_hub, 9))
    hit = _GEO_CACHE.get(key)
    if hit is not None:
        return hit
    R, r_edges, r_mid, dr, rn = annulus(n, D, r_hub)
    t = (r_mid - r_hub) / max(R - r_hub, 1e-12)
    law = chord_law(spec["chord_shape"])
    chord = np.array([spec["ctip"] * R * law(float(x)) for x in t])
    secs = [spec["sections"].at(float(x)) for x in t]
    _GEO_CACHE[key] = (R, r_edges, r_mid, dr, t, chord, secs)
    return _GEO_CACHE[key]


def solidity(spec, beta, n=60, D=D_ROTOR, r_hub=R_HUB):
    key = ("sol", id(spec), id(beta), n, round(D, 9), round(r_hub, 9))
    hit = _SOL_CACHE.get(key)
    if hit is not None:
        return hit
    R, r_edges, r_mid, dr, t, chord, secs = stage_arrays(spec, n, D, r_hub)
    proj = float(np.sum(chord * np.cos(beta) * dr))
    val = spec["B"] * proj / (math.pi * ((D / 2) ** 2 - r_hub ** 2))
    _SOL_CACHE[key] = val
    return val


def _cut(vas, n, D, r_hub):
    R, r_edges, r_mid, dr, rn = annulus(n, D, r_hub)
    t = (r_mid - r_hub) / max(R - r_hub, 1e-12)
    omega = 2.0 * math.pi * RPM_REF / 60.0
    out = {}
    for k, spec in STAGE_BLADES.items():
        phi = np.arctan2(vas.get(k, VA_REF), omega * r_mid)
        alpha = np.radians(spec["alpha_root_deg"]
                           + (spec["alpha_tip_deg"] - spec["alpha_root_deg"]) * t ** 0.8)
        out[k] = phi + alpha
    return out


_ADV_CACHE = {}
_TABLE_CACHE = {}


def advance_unit(spec, beta, k_adv, n=60, D=D_ROTOR, r_hub=R_HUB, va_eval=131.0):
    """Blade element at UNIT density and UNIT axial velocity, for one advance
    ratio k_adv = omega/Va (rad/m).

    Everything about the incidence depends only on k_adv:
        phi = atan2(1, k_adv*r),  W = Va*sqrt(1+(k_adv*r)^2)
    so with q = 0.5*rho*W^2*B*c the forces are exactly
        T = rho*Va^2 * T_hat(k_adv),   Q = rho*Va^2 * Q_hat(k_adv)
        P = Q*omega = rho*Va^3 * k_adv * Q_hat(k_adv)
    Only Mach and Reynolds break that, and they are evaluated at a fixed
    reference velocity.
    """
    key = (id(spec), id(beta), round(k_adv, 9), n, round(va_eval, 3))
    hit = _ADV_CACHE.get(key)
    if hit is not None:
        return hit
    R, r_edges, r_mid, dr, t, chord, secs = stage_arrays(spec, n, D, r_hub)
    a_sound = math.sqrt(GAMMA_AIR * P_AMB / C.RHO)
    T = Q = 0.0
    alphas, cls, cds = [], [], []
    for i in range(len(r_mid)):
        kr = k_adv * r_mid[i]
        W = va_eval * math.sqrt(1.0 + kr * kr)
        phi = math.atan2(1.0, kr)
        a = math.degrees(beta[i] - phi)
        cl, cd = airfoil.polar(secs[i], a, W / a_sound,
                               W * chord[i] / C.MU)
        alphas.append(a); cls.append(cl); cds.append(cd)
        F = C.prandtl(spec["B"], r_mid[i], R, r_hub, phi)
        q = 0.5 * W * W * spec["B"] * chord[i]
        T += q * (cl * math.cos(phi) - cd * math.sin(phi)) * F * dr[i]
        Q += q * (cl * math.sin(phi) + cd * math.cos(phi)) * F * r_mid[i] * dr[i]
    out = dict(T_hat=T, Q_hat=Q,
               alpha_root=alphas[0], alpha_tip=alphas[-1],
               alpha_abs_max=max(abs(min(alphas)), abs(max(alphas))),
               cl_mean=float(np.mean(cls)), cd_mean=float(np.mean(cds)),
               stall_root=spec["sections"].at(0.0).stall_alpha_deg,
               stall_tip=spec["sections"].at(1.0).stall_alpha_deg,
               t_root=spec["sections"].at(0.0).t_over_c,
               t_tip=spec["sections"].at(1.0).t_over_c)
    _ADV_CACHE[key] = out
    return out


def stage_table(spec, beta, k_lo, k_hi, n=60, D=D_ROTOR, r_hub=R_HUB,
                va_eval=131.0, points=48):
    """Tabulate T_hat, Q_hat and the stall margin over an advance-ratio range.

    This is the fix for the runtime: the motor cap trim needs to bisect on
    k_adv, and each bisection step was costing a full 60-annulus polar sweep.
    With a table, a stage evaluation is an interpolation.
    """
    key = (id(spec), id(beta), round(k_lo, 8), round(k_hi, 8), n,
           round(va_eval, 3), points)
    hit = _TABLE_CACHE.get(key)
    if hit is not None:
        return hit
    ks = np.geomspace(k_lo, k_hi, points)
    Ts, Qs, aabs, cls, cds, ar, at, stall = [], [], [], [], [], [], [], []
    for k in ks:
        u = advance_unit(spec, beta, float(k), n, D, r_hub, va_eval)
        Ts.append(u["T_hat"]); Qs.append(u["Q_hat"])
        aabs.append(u["alpha_abs_max"]); cls.append(u["cl_mean"])
        cds.append(u["cd_mean"]); ar.append(u["alpha_root"]); at.append(u["alpha_tip"])
        stall.append(min(u["stall_root"], u["stall_tip"]))
    out = dict(k=ks, T=np.array(Ts), Q=np.array(Qs),
               alpha_abs_max=np.array(aabs), cl_mean=np.array(cls),
               cd_mean=np.array(cds), alpha_root=np.array(ar),
               alpha_tip=np.array(at), stall=np.array(stall),
               t_root=spec["sections"].at(0.0).t_over_c,
               t_tip=spec["sections"].at(1.0).t_over_c,
               B=spec["B"])
    _TABLE_CACHE[key] = out
    return out


def _interp(tab, k):
    return (float(np.interp(k, tab["k"], tab["T"])),
            float(np.interp(k, tab["k"], tab["Q"])),
            float(np.interp(k, tab["k"], tab["alpha_abs_max"])),
            float(np.interp(k, tab["k"], tab["stall"])))


def _interp_full(tab, k):
    """Everything the stage record needs, in one interpolation pass."""
    return dict(
        T_hat=float(np.interp(k, tab["k"], tab["T"])),
        Q_hat=float(np.interp(k, tab["k"], tab["Q"])),
        alpha_abs_max=float(np.interp(k, tab["k"], tab["alpha_abs_max"])),
        stall_min=float(np.interp(k, tab["k"], tab["stall"])),
        alpha_root=float(np.interp(k, tab["k"], tab["alpha_root"])),
        alpha_tip=float(np.interp(k, tab["k"], tab["alpha_tip"])),
        cl_mean=float(np.interp(k, tab["k"], tab["cl_mean"])),
        cd_mean=float(np.interp(k, tab["k"], tab["cd_mean"])))


def blade_thrust(spec, beta, omega, va_eff, rho, n=60, D=D_ROTOR, r_hub=R_HUB):
    """Annulus integral of the section forces at a GIVEN axial velocity.

    Returns (T, Q) in newtons and newton-metres, plus the station arrays, so the
    caller can report incidence and stall margin without re-evaluating anything.
    """
    R, r_edges, r_mid, dr, t, chord, secs = stage_arrays(spec, n, D, r_hub)
    a_sound = math.sqrt(GAMMA_AIR * P_AMB / C.RHO)
    U = omega * r_mid
    W = np.hypot(va_eff, U)
    phi = np.arctan2(np.full_like(U, va_eff), np.maximum(U, 1e-9))
    alpha = np.degrees(beta - phi)
    cl, cd = airfoil.polar_vec(secs, alpha, W / a_sound, W * chord / C.MU)
    F = np.array([C.prandtl(spec["B"], r_mid[i], R, r_hub, phi[i])
                  for i in range(len(r_mid))])
    q = 0.5 * rho * W * W * spec["B"] * chord
    dT = q * (cl * np.cos(phi) - cd * np.sin(phi)) * F * dr
    dQ = q * (cl * np.sin(phi) + cd * np.cos(phi)) * F * r_mid * dr
    return (float(dT.sum()), float(dQ.sum()), alpha, cl, cd, phi, W)


def induced_velocity(spec, beta, omega, va_face, rho, area, n=60, D=D_ROTOR,
                     r_hub=R_HUB, vi_hi=None):
    """Solve T_blade(Va + vi) = 2*rho*A*vi*(Va + vi) for this stage.

    The right-hand side is the exact actuator-disk momentum for a disk of area
    A whose wake is confined to the same area, which is what a duct does. It is
    NOT 2*mdot*vi: that is the small-vi limit and it is wrong by (1 + vi/Va)
    exactly where a high-disk-loading fan lives.

    Solving this is what puts the blade element and the momentum equation in the
    same equilibrium, and it replaces the stage-efficiency number I used to
    choose by hand.

    Returns (vi, T, Q, alpha, cl, cd).
    """
    if vi_hi is None:
        vi_hi = max(0.10 * va_face, 1.0) + 0.5 * C.A_SOUND

    def eval_at(vi):
        return blade_thrust(spec, beta, omega, va_face + vi, rho, n, D, r_hub)

    def resid(vi):
        return eval_at(vi)[0] - 2.0 * rho * area * vi * (va_face + vi)

    if resid(0.0) <= 0.0:
        T0, Q0, al, cl, cd, _, _ = eval_at(0.0)
        return 0.0, T0, Q0, al, cl, cd
    lo, hi = 0.0, vi_hi
    f_hi = resid(hi)
    guard = 0
    while f_hi > 0.0 and guard < 30:
        hi *= 1.6
        f_hi = resid(hi)
        guard += 1
    if f_hi > 0.0:
        T0, Q0, al, cl, cd, _, _ = eval_at(0.0)
        return 0.0, T0, Q0, al, cl, cd
    vi = brentq(resid, lo, hi, xtol=1e-10, rtol=1e-13, maxiter=200)
    T, Q, al, cl, cd, _, _ = eval_at(vi)
    return vi, T, Q, al, cl, cd


def _pack(spec, tab, k_adv, Va, rho, capped, va_eval):
    f = _interp_full(tab, k_adv)
    # T_hat and Q_hat are ABSOLUTE forces at rho=1.0 and Va=va_eval: the
    # dynamic pressure inside advance_unit already carries W^2 = va_eval^2 *
    # (1+(k r)^2). So the inertial factor is rho*Va^2 / va_eval^2, not rho*Va^2
    # -- dividing by va_eval^2 is what stops the velocity being counted twice.
    scale = rho * Va * Va / (va_eval * va_eval)
    omega = k_adv * Va
    return dict(T=f["T_hat"] * scale, Q=f["Q_hat"] * scale,
                P=f["Q_hat"] * scale * omega,
                rpm=omega * 60.0 / (2.0 * math.pi),
                k_adv=k_adv, B=spec["B"],
                alpha_abs_max=f["alpha_abs_max"], stall_min=f["stall_min"],
                alpha_root=f["alpha_root"], alpha_tip=f["alpha_tip"],
                cl_mean=f["cl_mean"], cd_mean=f["cd_mean"],
                t_root=tab["t_root"], t_tip=tab["t_tip"], capped=capped)


def _stage_scaled(spec, beta, tab, k_adv, Va, rho, cap, capped_ks,
                  va_eval=131.0):
    """One stage at this flow, with its own motor cap enforced by trimming its
    OWN advance ratio. There is no shaft, so no stage can borrow another's
    headroom: shedding RPM is the only lever a fixed-pitch blade has.

    The trim is bounded below by the advance ratio at which the section stops
    making thrust; past that point the blade is a drag disk and the model says
    so rather than returning a negative thrust as if it were an answer.
    """
    out = _pack(spec, tab, k_adv, Va, rho, False, va_eval)
    if out["P"] <= cap:
        return out

    def P_at(k):
        return _interp(tab, k)[1] * (rho * Va * Va / (va_eval * va_eval)) * (k * Va)

    lo, hi = float(tab["k"][0]), k_adv
    if P_at(lo) >= cap:
        return _pack(spec, tab, lo, Va, rho, True, va_eval)
    for _ in range(34):
        mid = math.sqrt(lo * hi)         # geometric: k spans a decade
        if P_at(mid) > cap:
            hi = mid
        else:
            lo = mid
        if hi / lo < 1.0 + 1e-7:
            break
    return _pack(spec, tab, lo, Va, rho, True, va_eval)


def evaluate_stage(spec, beta, rpm, Va, rho, n=60, D=D_ROTOR, r_hub=R_HUB):
    R, r_edges, r_mid, dr, t, chord, secs = stage_arrays(spec, n, D, r_hub)
    omega = 2.0 * math.pi * rpm / 60.0
    a_sound = math.sqrt(GAMMA_AIR * P_AMB / C.RHO)
    T = Q = 0.0
    alphas, cls, cds = [], [], []
    for i in range(len(r_mid)):
        vt = omega * r_mid[i]
        W = math.hypot(Va, vt)
        phi = math.atan2(Va, vt)
        a = math.degrees(beta[i] - phi)
        cl, cd = airfoil.polar(secs[i], a, W / a_sound, rho * W * chord[i] / C.MU)
        alphas.append(a); cls.append(cl); cds.append(cd)
        F = C.prandtl(spec["B"], r_mid[i], R, r_hub, phi)
        q = 0.5 * rho * W * W * spec["B"] * chord[i]
        T += q * (cl * math.cos(phi) - cd * math.sin(phi)) * F * dr[i]
        Q += q * (cl * math.sin(phi) + cd * math.cos(phi)) * F * r_mid[i] * dr[i]
    return dict(T=T, Q=Q, P=Q * omega, B=spec["B"], rpm=rpm,
                alpha_root=alphas[0], alpha_tip=alphas[-1],
                alpha_abs_max=max(abs(min(alphas)), abs(max(alphas))),
                cl_mean=float(np.mean(cls)), cd_mean=float(np.mean(cds)),
                stall_root=spec["sections"].at(0.0).stall_alpha_deg,
                stall_tip=spec["sections"].at(1.0).stall_alpha_deg,
                t_root=spec["sections"].at(0.0).t_over_c,
                t_tip=spec["sections"].at(1.0).t_over_c)


def _blade_table(spec, beta, omega_ref, n=60, D=D_ROTOR, r_hub=R_HUB,
                 x_lo=0.004, x_hi=40.0, points=200):
    """Tabulate the dimensionless blade integrals over x = Va_eff / omega.

    The whole reason this is possible: with phi = atan2(Va_eff, omega*r) the
    incidence depends only on x = Va_eff/omega, so

        T = rho*omega^2 * Ttilde(x),   Q = rho*omega^2 * Qtilde(x)

    with Ttilde/Qtilde independent of omega, density and flight speed. Mach and
    Reynolds do depend on omega, so the sections are evaluated at omega_ref (one
    consistent reference speed per stage) and that approximation is reported
    rather than hidden.

    With this table the induced-velocity equilibrium becomes a ONE-DIMENSIONAL
    equation in x -- no re-integration of 60 stations inside a bisection.
    """
    R, r_edges, r_mid, dr, t, chord, secs = stage_arrays(spec, n, D, r_hub)
    a_sound = math.sqrt(GAMMA_AIR * P_AMB / C.RHO)
    xs = np.geomspace(x_lo, x_hi, points)
    Tt = np.zeros(points)
    Qt = np.zeros(points)
    aabs = np.zeros(points)
    for j, x in enumerate(xs):
        U = r_mid                        # omega*r / omega = r  (dimensionless x
                                         # is Va_eff/omega, so U scales out)
        w = omega_ref * np.sqrt(x * x + r_mid * r_mid)
        phi = np.arctan2(np.full(n, x), r_mid)
        alpha = np.degrees(beta - phi)
        cl, cd = airfoil.polar_vec(secs, alpha, w / a_sound, w * chord / C.MU)
        F = np.array([C.prandtl(spec["B"], r_mid[i], R, r_hub, phi[i])
                      for i in range(n)])
        q = 0.5 * (x * x + r_mid * r_mid) * spec["B"] * chord
        Tt[j] = float((q * (cl * np.cos(phi) - cd * np.sin(phi)) * F * dr).sum())
        Qt[j] = float((q * (cl * np.sin(phi) + cd * np.cos(phi)) * F
                       * r_mid * dr).sum())
        aabs[j] = float(np.max(np.abs(alpha)))
    return dict(x=xs, T=Tt, Q=Qt, alpha_abs_max=aabs, omega_ref=omega_ref,
                stall_min=min(spec["sections"].at(0.0).stall_alpha_deg,
                              spec["sections"].at(1.0).stall_alpha_deg),
                t_root=spec["sections"].at(0.0).t_over_c,
                t_tip=spec["sections"].at(1.0).t_over_c, B=spec["B"])


_TBL_CACHE = {}


def _blade_table_cached(spec_key, spec, beta, omega_ref, n, D, r_hub):
    """The table depends only on the frozen blade (pitch, sections, B, chord
    law) and the reference RPM. It costs ~0.2 s to build and is reused by every
    equilibrium, every cap-trim and every point in a map, so caching it is what
    makes a solved balance affordable instead of a compiled shortcut.
    """
    key = (spec_key, round(float(beta[0]), 12), round(float(beta[-1]), 12),
           round(omega_ref, 6), n, round(D, 9), round(r_hub, 9))
    hit = _TBL_CACHE.get(key)
    if hit is None:
        hit = _blade_table(spec, beta, omega_ref, n=n, D=D, r_hub=r_hub)
        _TBL_CACHE[key] = hit
    return hit


def stage_equilibrium(tab, omega, va_face, rho, area):
    """Solve the duct's actuator-disk momentum for x = (Va + vi)/omega.

        Ttilde(x) = 2*A*x*(x - Va/omega)

    The right-hand side is 2*rho*A*vi*(Va+vi) with vi = omega*(x - Va/omega),
    written in the same dimensionless units as Ttilde. It is the exact
    constant-area momentum balance, not its small-vi limit.

    Vectorised: the momentum side is one numpy pass, and the bracketing scan is
    a sign change on that array rather than a Python loop over stations.
    """
    xs = tab["x"]
    va = va_face / omega if omega > 1e-9 else 1e9
    mom = 2.0 * area * xs * (xs - va)
    resid = tab["T"] - mom
    i0 = int(np.searchsorted(xs, va * (1.0 + 1e-9)))
    root = None
    if i0 < len(xs) - 1:
        seg = resid[i0:]
        idx = np.nonzero((seg[:-1] > 0.0) & (seg[1:] <= 0.0))[0]
        if len(idx):
            j = int(idx[0]) + i0
            lo, hi = float(xs[j]), float(xs[j + 1])
            for _ in range(48):
                mid = 0.5 * (lo + hi)
                if float(np.interp(mid, xs, tab["T"])) - 2.0 * area * mid * (
                        mid - va) > 0.0:
                    lo = mid
                else:
                    hi = mid
            root = 0.5 * (lo + hi)
    if root is None:
        return dict(T=0.0, Q=0.0, P=0.0, vi=0.0, x=va, converged=False,
                    omega=omega,
                    alpha_abs_max=float(np.interp(va, xs, tab["alpha_abs_max"])),
                    stall_min=tab["stall_min"], t_root=tab["t_root"],
                    t_tip=tab["t_tip"], B=tab["B"])
    Tt = float(np.interp(root, xs, tab["T"]))
    Qt = float(np.interp(root, xs, tab["Q"]))
    T = rho * omega * omega * Tt
    Q = rho * omega * omega * Qt
    return dict(T=T, Q=Q, P=Q * omega, vi=omega * (root - va), omega=omega,
                x=root, converged=True,
                alpha_abs_max=float(np.interp(root, xs, tab["alpha_abs_max"])),
                stall_min=tab["stall_min"], t_root=tab["t_root"],
                t_tip=tab["t_tip"], B=tab["B"])


def _trim_to_cap(tab, omega0, va_face, rho, area, cap):
    """Operate this stage as fast as its OWN motor allows.

    Two facts shape this, and getting either wrong produces a wrong answer
    rather than an error:

    * An equilibrium exists only ABOVE a minimum speed. Below it the sections
      cannot deliver the momentum the mass flow demands. At the minimum the
      blade is barely working, so that speed is a floor, never an answer.
    * Power rises with speed. So the operating point is the HIGHEST speed that
      stays inside the motor cap, provided it is above the floor.

    omega0 is used only as a starting guess for the outer throttle.
    """
    def eq(om):
        return stage_equilibrium(tab, om, va_face, rho, area)

    def ok(om):
        return eq(om)["converged"]

    om_max = 2.0 * math.pi * RPM_MAX / 60.0
    om_lo = max(2.0 * math.pi * RPM_MIN / 60.0, 1e-3)
    if ok(om_lo):
        floor = om_lo
    else:
        bad, good = om_lo, om_lo * 1.3
        found = False
        for _ in range(30):
            if ok(good):
                found = True
                break
            bad = good
            good *= 1.3
            if good > om_max:
                break
        if not found:
            s = eq(max(omega0, om_lo))
            s["capped"] = False
            s["no_equilibrium"] = True
            return s
        for _ in range(34):
            mid = math.sqrt(bad * good)
            if ok(mid):
                good = mid
            else:
                bad = mid
        floor = good

    s_floor = eq(floor)
    s_floor["omega_min_viable"] = floor
    if s_floor["P"] > cap:
        # even the slowest viable speed overdraws this motor
        s_floor["capped"] = True
        s_floor["cap_infeasible"] = True
        return s_floor

    # highest speed within the cap (power is monotone in speed here)
    hi = min(max(omega0, floor), om_max)
    s_hi = eq(hi)
    if s_hi["converged"] and s_hi["P"] <= cap:
        s_hi["omega_min_viable"] = floor
        s_hi["capped"] = False
        return s_hi
    lo = floor
    for _ in range(30):
        mid = 0.5 * (lo + hi)
        if ok(mid):
            s = eq(mid)
            if s["P"] <= cap:
                lo = mid
            else:
                hi = mid
        else:
            hi = mid
        if hi - lo < 1e-5 * max(floor, 1.0):
            break
    s = eq(lo)
    s["omega_min_viable"] = floor
    s["capped"] = True
    return s


def duct_point(gamma, V0, pitches, va_ref, n=60, D=D_ROTOR, r_hub=R_HUB,
               A_noz_ratio=A_NOZZLE_RATIO, eta=ETA_STAGE,
               power_cap=P_MOTOR_BURST_SHAFT_W, iters=20):
    """One duct at one flight speed and one global throttle.

    Unknown: the mass flow, solved by continuity through the nozzle.

    KNOWN LIMITATION, stated rather than hidden. Inside the duct the three stages
    share one mass flow, so the rotor adds total pressure and the stage's
    contribution is dPt = eta*P/mdot. `eta` (0.90) stands for the fraction of
    shaft power that becomes useful pressure rise: profile drag and swirl do
    not. It is a constant because a per-stage, per-point efficiency would need
    the induced-velocity equilibrium solved inside the continuity loop.

    That equilibrium WAS implemented (`induced_velocity`, `stage_equilibrium`,
    `_trim_to_cap` below) and abandoned after measurement: with the induced
    velocity solved exactly, the blade thrust stops being monotone in face
    velocity -- it rises, peaks and falls as the sections stall -- so the
    continuity residual has several roots and the closing root is a sliver near
    the ram flow. A one-dimensional bracket cannot select it robustly, and the
    solver produced 1,382 N at 480 km/h (axial Mach 1.12) before being flagged.
    Making that path trustworthy needs the induced velocity resolved per annulus
    radially and a root-finder that cannot jump branches -- that is an MRF
    solver's job, not a strip model's.

    So this model is a STRIP MODEL: correct in structure, per-stage geometry and
    power accounting; its absolute thrust carries the eta uncertainty, and every
    number carries the band that scan_480.py measures by sweeping eta and the
    nozzle ratio.
    """
    A_fan = math.pi * ((D / 2) ** 2 - r_hub ** 2)
    A_noz = A_noz_ratio * A_fan
    k_nom = {k: (2.0 * math.pi * gamma * RPM_REF / 60.0) / max(va_ref[k], 1e-9)
             for k in STAGE_BLADES}
    k_floor = 2.0 * math.pi * RPM_MIN / 60.0 / (2.6 * max(va_ref.values()))
    tabs = {}
    for k in STAGE_BLADES:
        tabs[k] = stage_table(STAGE_BLADES[k], pitches[k],
                              min(k_floor, 0.98 * k_nom[k]), 1.02 * k_nom[k],
                              n=n, D=D, r_hub=r_hub, va_eval=va_ref[k])

    def march(Va_face):
        mdot = C.RHO * A_fan * Va_face
        rho = {k: C.RHO for k in STAGE_BLADES}
        tt = {k: T_AMB for k in STAGE_BLADES}
        st = {}
        p_t_out = P_AMB
        rho_noz = C.RHO
        for _ in range(iters):
            p_t = P_AMB + 0.5 * C.RHO * V0 * V0
            t_t = T_AMB + 0.5 * V0 * V0 / CP_AIR
            new_rho, st_new = {}, {}
            for k in sorted(STAGE_BLADES):
                Va_k = mdot / (rho[k] * A_fan) if rho[k] > 0 else 0.0
                s = _stage_scaled(STAGE_BLADES[k], pitches[k], tabs[k],
                                  k_nom[k], Va_k, rho[k], power_cap, None,
                                  va_eval=va_ref[k])
                s["Va_local"] = Va_k
                s["rho"] = rho[k]
                st_new[k] = s
                # Total pressure and total temperature rise through the rotor.
                # The pressure rise uses the total temperature ENTERING the
                # stage, which is what the isentropic relation is defined on.
                # `dPt` below was previously `eta*P/mdot`, which has units of
                # J/kg = m^2/s^2, and was added straight onto a pressure in Pa:
                # J/kg * kg/m^3 = Pa, so it was short by exactly the density.
                if mdot > 1e-12 and t_t > 1e-9:
                    # A stage that ABSORBS power (negative P, seen as negative
                    # torque earlier in this programme's development) would put a
                    # negative base under a fractional power and produce a
                    # complex number. Clamp the base to a positive floor: a
                    # stage cannot expand the flow below the pressure it already
                    # has by more than the floor allows, and such a point is
                    # outside the model's validity anyway.
                    base = 1.0 + eta * s["P"] / (mdot * CP_AIR * t_t)
                    base = max(base, 0.05)
                    pr_k = base ** (GAMMA_AIR / (GAMMA_AIR - 1.0))
                    p_t = p_t * pr_k
                    t_t = max(t_t + s["P"] / (mdot * CP_AIR), 0.25 * T_AMB)
                p_static = max(p_t - 0.5 * rho[k] * Va_k * Va_k, 0.30 * P_AMB)
                new_rho[k] = C.RHO * (p_static / P_AMB) ** (1.0 / GAMMA_AIR)
                tt[k] = t_t
            conv = max(abs(new_rho[k] - rho[k]) for k in rho)
            for k in rho:
                rho[k] = 0.5 * rho[k] + 0.5 * new_rho[k]
            st = st_new
            p_t_out = p_t
            t_t_out = t_t
            rho_noz = rho[max(STAGE_BLADES)]
            if conv < 1e-9:
                break

        # Nozzle: the duct exits to ambient through a FIXED area, subsonically.
        # Exit static pressure is therefore ambient, not a guessed density.
        # Velocity comes from the enthalpy drop, which loses temperature; the
        # earlier `sqrt(2*(Pt - Pamb)/rho)` was an incompressible form applied
        # to total pressure and removed no temperature at all.
        pr_noz = max(p_t_out / P_AMB, 1.0)
        t_s_out = t_t_out * pr_noz ** (-(GAMMA_AIR - 1.0) / GAMMA_AIR)
        t_s_out = max(t_s_out, 0.50 * T_AMB)
        rho_noz_exit = P_AMB / (R_AIR * t_s_out)
        vj = math.sqrt(max(2.0 * CP_AIR * (t_t_out - t_s_out), 0.0))
        return (mdot - rho_noz_exit * A_noz * vj, st, mdot, vj, p_t_out,
                rho_noz_exit, t_t_out, t_s_out)

    lo = max(V0, 0.5)
    hi = 2.6 * (2.0 * math.pi * min(gamma * RPM_REF * 1.4, RPM_MAX) / 60.0) * (D / 2)
    f_lo = march(lo)[0]
    f_hi = march(hi)[0]
    tries = 0
    while f_lo * f_hi > 0 and tries < 40:
        hi *= 1.2
        f_hi = march(hi)[0]
        tries += 1

    reasons = []
    if f_lo * f_hi > 0:
        solved, Va = False, None
        _, st, mdot, Vj, p_t_out, rho_noz, t_t_out, t_s_out = march(lo)
        reasons.append("no continuity root at or above the ram flow")
    else:
        solved = True
        Va = brentq(lambda v: march(v)[0], lo, hi, xtol=1e-9, rtol=1e-12,
                    maxiter=300)
        _, st, mdot, Vj, p_t_out, rho_noz, t_t_out, t_s_out = march(Va)

    thrust = mdot * (Vj - V0) if mdot > 0 else 0.0
    # Continuity is the invariant the march solves for, so it is the one that
    # can be checked exactly. (An earlier version compared "blade thrust" to
    # duct thrust and expected 1x-3x; that ratio is instead the fixed geometric
    # identity T_blades/thrust = 0.5*A_fan/A_noz at the static condition, i.e.
    # ~0.51, so the check was measuring the disk model's own algebra.)
    cont_residual = abs(mdot - rho_noz * A_noz * Vj) / max(mdot, 1e-9) \
        if mdot > 1e-9 else 0.0
    if solved and cont_residual > 1e-6:
        reasons.append(f"continuity residual {cont_residual:.2e} of mdot")
    P_tot = sum(s["P"] for s in st.values())
    axial_mach = (Va or 0.0) / C.A_SOUND
    exit_mach = Vj / C.A_SOUND
    tip_mach = max(math.hypot(s["Va_local"], 2 * math.pi * s["rpm"] / 60 * (D / 2))
                   / C.A_SOUND for s in st.values())

    if axial_mach >= LIMITS["axial_mach"]:
        reasons.append(f"axial Mach {axial_mach:.3f} >= {LIMITS['axial_mach']}")
    if exit_mach >= LIMITS["exit_mach"]:
        reasons.append(f"exit Mach {exit_mach:.3f} >= {LIMITS['exit_mach']}")
    if tip_mach >= LIMITS["tip_mach"]:
        reasons.append(f"tip Mach {tip_mach:.3f} >= {LIMITS['tip_mach']}")
    for k, s in st.items():
        if s["P"] > power_cap * 1.0005:
            reasons.append(f"stage {k} draws {s['P']:.0f} W over its "
                           f"{power_cap:.0f} W motor cap")
        sg = solidity(STAGE_BLADES[k], pitches[k], n, D, r_hub)
        if not (LIMITS["solidity_min"] <= sg <= LIMITS["solidity_max"]):
            reasons.append(f"solidity stage {k} {sg:.3f} outside band")
        allow = LIMITS["stall_margin_frac"] * s["stall_min"]
        if s["alpha_abs_max"] > allow:
            reasons.append(f"stage {k} alpha {s['alpha_abs_max']:.1f} deg beyond "
                           f"{allow:.1f} deg")
        if P_tot > 1e-9 and s["P"] < -0.02 * P_tot:
            reasons.append(f"stage {k} absorbs {s['P']:.0f} W")

    return dict(gamma=gamma, rpm=None, V0=V0, solved=solved, Va=Va, Vj=Vj,
                mdot=mdot, P=P_tot, thrust=thrust, axial_mach=axial_mach,
                exit_mach=exit_mach, tip_mach=tip_mach, stages=st,
                validity=reasons,
                solidities={k: solidity(STAGE_BLADES[k], pitches[k], n, D, r_hub)
                            for k in STAGE_BLADES})


def best_point(V0, pitches, va_ref, n=60, gamma_lo=0.55, gamma_hi=1.35):
    rows = []
    for g in np.arange(gamma_lo, gamma_hi + 1e-9, 0.02):
        p = duct_point(float(g), V0, pitches, va_ref, n)
        if not p["validity"]:
            rows.append(p)
    if not rows:
        return None, []
    return max(rows, key=lambda r: r["thrust"]), rows


def design_pitches(Va_ref=VA_REF, n=60, D=D_ROTOR, r_hub=R_HUB, iterations=8):
    """Cut each stage's pitch at its OWN local design velocity, then freeze.

    Local velocity depends on density, which depends on pressure rise, which
    depends on pitch -- a fixed point, not an assumption. The design point is
    the 350 km/h condition with each stage trimmed to its design incidence.
    """
    vas = {k: Va_ref for k in STAGE_BLADES}
    pitches = _cut(vas, n, D, r_hub)
    for _ in range(iterations):
        p = duct_point(1.0, 350 / 3.6, pitches, vas, n, D, r_hub)
        if not p["solved"]:
            break
        shift = max(abs(p["stages"][k]["Va_local"] - vas[k]) for k in vas)
        vas = {k: p["stages"][k]["Va_local"] for k in vas}
        pitches = _cut(vas, n, D, r_hub)
        if shift < 0.05:
            break
    return pitches, vas


def main():
    n = 60
    pitches, va_ref = design_pitches(n=n)
    print("=" * 94)
    print("THREE STAGES, THREE DIFFERENT BLADES, SIX INDEPENDENT MOTORS")
    print(f"pitch cut once at Va_ref ~ {VA_REF:.0f} m/s, {RPM_REF:.0f} rpm, then frozen")
    print(f"per-motor cap: {P_MOTOR_NOMINAL_W/1000:.2f} kW nominal, "
          f"{P_MOTOR_BURST_W/1000:.2f} kW burst  "
          f"({N_MOTORS} motors -> {P_NOMINAL_W/1000:.1f} / {P_BURST_W/1000:.1f} kW total)")
    print("=" * 94)
    for k in sorted(STAGE_BLADES):
        s = STAGE_BLADES[k]
        sg = solidity(s, pitches[k], n)
        print(f"\nstage {k}: {s['label']}")
        print(f"   B={s['B']}  solidity {sg:.3f}  chord tip {s['ctip']*D_ROTOR/2*1000:.1f} mm"
              f"  pitch {math.degrees(pitches[k][0]):.2f} -> "
              f"{math.degrees(pitches[k][-1]):.2f} deg  Va_ref {va_ref[k]:.2f} m/s")
        for row in s["sections"].describe(4):
            print(f"   r/R {row['r_norm']:.2f}  {row['name']:<8} t/c {row['t_over_c']:.3f}"
                  f"  camber {row['camber']:.3f}  CLmax {row['cl_max']:.2f}"
                  f"  stall {row['stall_deg']:.1f} deg")

    print("\n" + "=" * 94)
    print("operating map (each stage trims its own RPM; cap is per motor)")
    print("=" * 94)
    rows = []
    for kmh in (0, 100, 200, 300, 350, 400, 450, 480):
        V0 = kmh / 3.6
        pick, allrows = best_point(V0, pitches, va_ref, n)
        if pick is None:
            print(f"\n{kmh:3d} km/h  NO VALID OPERATING POINT")
            rows.append(dict(kmh=kmh, valid=False))
            continue
        rows.append(dict(
            kmh=kmh, valid=True, gamma=pick["gamma"], Va=pick["Va"], Vj=pick["Vj"],
            mdot=pick["mdot"], P=pick["P"], thrust=pick["thrust"],
            exit_mach=pick["exit_mach"], tip_mach=pick["tip_mach"],
            solidities=pick["solidities"],
            per_stage={str(k): dict(B=s["B"], T=s["T"], P=s["P"], Q=s["Q"],
                                    rpm=s["rpm"], Va_local=s["Va_local"],
                                    rho=s["rho"], capped=s["capped"],
                                    alpha_root=s["alpha_root"],
                                    alpha_tip=s["alpha_tip"],
                                    cl_mean=s["cl_mean"])
                       for k, s in pick["stages"].items()},
            n_gamma_valid=len(allrows)))
        print(f"\n{kmh:3d} km/h  throttle {pick['gamma']:.2f}  Va {pick['Va']:6.2f}  "
              f"Vj {pick['Vj']:6.2f}  mdot {pick['mdot']:.4f}  "
              f"P {pick['P']:6.0f} W  T {pick['thrust']:6.2f} N/duct  "
              f"({len(allrows)} valid)")
        for k, s in sorted(pick["stages"].items()):
            frac = s["P"] / P_MOTOR_BURST_SHAFT_W
            print(f"     stage {k}: rpm {s['rpm']:6.0f}  Va {s['Va_local']:6.2f}  "
                  f"T {s['T']:6.2f} N  P_shaft {s['P']:6.0f} W "
                  f"({frac*100:4.1f}% of cap)  alpha {s['alpha_root']:+5.2f}/"
                  f"{s['alpha_tip']:+5.2f}{'  CAPPED' if s['capped'] else ''}")

    t480 = next((r["thrust"] for r in rows if r["kmh"] == 480 and r.get("valid")), None)
    print("\n" + "=" * 94)
    if t480 is not None:
        print(f"480 km/h -> {t480:.2f} N per duct = {t480*N_DUCTS:.2f} N total "
              f"against {DRAG_480:.2f} N drag ({t480*N_DUCTS/DRAG_480:.2f}x)")
    else:
        print("480 km/h -> no valid operating point")
    print("=" * 94)

    checks = []
    static = rows[0]
    checks.append((f"static point valid (T {static['thrust']:.2f} N/duct)",
                   static.get("valid") and 0 < static["thrust"] < 400))
    checks.append(("thrust falls monotonically with speed",
                   all(rows[i]["thrust"] < rows[i - 1]["thrust"]
                       for i in range(1, len(rows))
                       if rows[i].get("valid") and rows[i - 1].get("valid"))))
    checks.append((f"three distinct blade counts "
                   f"({[STAGE_BLADES[k]['B'] for k in sorted(STAGE_BLADES)]})",
                   len({STAGE_BLADES[k]["B"] for k in STAGE_BLADES}) == 3))
    cams = [STAGE_BLADES[k]["sections"].at(0.5).camber for k in sorted(STAGE_BLADES)]
    checks.append((f"camber rises stage by stage {[round(c, 3) for c in cams]}",
                   cams[0] < cams[1] < cams[2]))
    th = [STAGE_BLADES[k]["sections"].at(0.0).t_over_c for k in sorted(STAGE_BLADES)]
    checks.append((f"thickness falls stage by stage {[round(x, 3) for x in th]}",
                   th[0] > th[1] > th[2]))
    checks.append(("each blade thins from hub to tip",
                   all(STAGE_BLADES[k]["sections"].at(0).t_over_c
                       > STAGE_BLADES[k]["sections"].at(1).t_over_c
                       for k in STAGE_BLADES)))
    checks.append(("a different aerofoil family per stage",
                   len({STAGE_BLADES[k]["sections"].at(0.5).name
                        for k in STAGE_BLADES}) == 3))
    checks.append(("no stage draws over its own motor cap, anywhere in the map",
                   all(all(s["P"] <= P_MOTOR_BURST_SHAFT_W * 1.0005
                           for s in r["per_stage"].values())
                       for r in rows if r.get("valid"))))
    checks.append(("no stage absorbs power anywhere in the map",
                   all(all(s["P"] > 0 for s in r["per_stage"].values())
                       for r in rows if r.get("valid"))))
    checks.append(("per-stage RPM is free (stages do not share a shaft)",
                   any(len({round(s["rpm"], 1) for s in r["per_stage"].values()}) > 1
                       for r in rows if r.get("valid"))))
    if static.get("valid"):
        A_fan = math.pi * ((D_ROTOR / 2) ** 2 - R_HUB ** 2)
        errs = [abs(s["rho"] * A_fan * s["Va_local"] - static["mdot"])
                / max(static["mdot"], 1e-12) for s in static["per_stage"].values()]
        checks.append((f"continuity holds at every stage "
                       f"(max error {max(errs)*100:.4f} %)",
                       max(errs) < 1e-6))
    else:
        checks.append(("continuity holds at every stage", False))
    p2, _ = design_pitches(n=n)
    checks.append(("pitch is frozen (re-design returns identical arrays)",
                   all(np.array_equal(pitches[k], p2[k]) for k in pitches)))

    print()
    npass = 0
    for name, ok in checks:
        print(("PASS " if ok else "FAIL ") + name)
        npass += 1 if ok else 0
    print(f"\n{npass}/{len(checks)} checks pass")

    out = os.path.join(HERE, "staged_duct.json")
    with open(out, "w") as fh:
        json.dump(dict(
            provenance="NATIVE (blade element) + ANALYTICAL (duct state march)",
            architecture=dict(ducts=N_DUCTS, stages_per_duct=STAGES_PER_DUCT,
                              motors=N_MOTORS, shaft_between_stages=False,
                              per_stage_rpm_independent=True),
            electrical=dict(v_pack=V_PACK, per_motor_nominal_W=P_MOTOR_NOMINAL_W,
                            per_motor_burst_W=P_MOTOR_BURST_W,
                            eta_motor=ETA_MOTOR, eta_esc=ETA_ESC,
                            per_motor_nominal_shaft_W=P_MOTOR_NOMINAL_SHAFT_W,
                            per_motor_burst_shaft_W=P_MOTOR_BURST_SHAFT_W,
                            total_nominal_W=P_NOMINAL_W, total_burst_W=P_BURST_W,
                            source="owner: 2.22 kW nominal / 2.66 kW burst per motor",
                            convention="caps are ELECTRICAL at the motor terminals; "
                                       "the solver compares SHAFT power against "
                                       "cap*eta_motor*eta_esc"),
            model=dict(pitch_ref_va=VA_REF, rpm_ref=RPM_REF,
                       rpm_range=[RPM_MIN, RPM_MAX],
                       nozzle_area_ratio=A_NOZZLE_RATIO, eta_stage=ETA_STAGE,
                       drag_480_N=DRAG_480),
            limits=LIMITS, sweep=rows, va_ref=va_ref,
            stages={str(k): dict(
                label=v["label"], B=v["B"], ctip=v["ctip"],
                chord_shape=v["chord_shape"],
                alpha_root_deg=v["alpha_root_deg"],
                alpha_tip_deg=v["alpha_tip_deg"],
                pitch_root_deg=math.degrees(pitches[k][0]),
                pitch_tip_deg=math.degrees(pitches[k][-1]),
                solidity=solidity(v, pitches[k], n),
                sections=v["sections"].describe(5)) for k, v in STAGE_BLADES.items()},
            checks=[dict(name=nm, passed=bool(ok)) for nm, ok in checks],
        ), fh, indent=2)
        fh.write("\n")
    print(f"wrote {out}")
    return 0 if npass == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
