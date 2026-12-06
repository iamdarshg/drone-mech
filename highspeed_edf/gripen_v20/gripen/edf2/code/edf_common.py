"""Shared constants, section polar and helpers for the Gripen 0.85 m EDF study.

Every number that enters the physics lives here with its provenance, so the
individual scripts stay short and the assumptions are auditable in one place.

Coordinate convention (airframe, from the repo):
    x = length, nose at -x      y = up      z = span
Model scale s = 0.113277 (0.85 m span / 7.5037 m full scale).
"""
import math

# ---------------------------------------------------------------- atmosphere
RHO = 1.225          # kg/m3, ISA sea level (SCALE.md:9)
MU = 1.81e-5         # Pa.s, air at 15 C
A_SOUND = 340.3      # m/s at 15 C (the report also quotes 343; 340.3 is used)
NU = MU / RHO        # 1.478e-5 m2/s

# ---------------------------------------------------------------- geometry
S_MODEL = 0.113277   # scale factor, span 0.8499 m (scale.json rows[1])
D_SHIPPED = 0.0373   # m, fan that fits the as-drawn duct  (SCALE.md:22)
D_EXPANDED = 0.0781  # m, fan after inward expansion       (SCALE.md:22)
D_HUB = 0.0260       # m, hub diameter chosen for a 5 mm shaft + 8 mm boss
DUCT_EXIT_W = 0.858 * S_MODEL   # 97.2 mm, measured exhaust cavity (duct_probe.json x=6.4)
DUCT_EXIT_H = 0.807 * S_MODEL   # 91.4 mm
INLET_MOUTH_W = 0.352 * S_MODEL  # 39.9 mm each side  (duct_probe.json x=-0.8)
INLET_MOUTH_H = 0.829 * S_MODEL  # 93.9 mm each side
MASS_AIRFRAME = 2.00  # kg, printed shell at 0.99 mm wall (AGENT_BOARD.md:3982)
G = 9.80665


def area(d):
    return math.pi * d * d / 4.0


A_SHIPPED = area(D_SHIPPED)
A_EXPANDED = area(D_EXPANDED)

# ---------------------------------------------------------------- section polar
# Low-Re compressor/propeller section model.  NOT measured: it is a smooth
# analytic fit to the shape of a NACA 65-series / Clark-Y low-Re polar, with
# Prandtl-Glauert lift slope and a drag-divergence term.  Calibrated (see
# bemt.py --validate) so that the 78.1 mm 7-blade rotor reproduces a real
# 80 mm EDF's published static point.  Uncertainty on absolute thrust +/-15 %.
CL0 = 0.35           # camber zero-lift offset, deg-equivalent (4 % camber arc)
CL_ALPHA_2D = 2 * math.pi
ALPHA_STALL = 11.0   # deg, low-Re
CL_MAX = 1.15
CD0 = 0.020          # at Re ~ 6e4, smooth moulded blade
K_INDUCED = 0.0085   # Cd = CD0 + K*Cl^2


def section_polar(alpha_deg, mach):
    """Return (Cl, Cd) for incidence alpha (deg) at local Mach.

    Attached flow: linear lift with Prandtl-Glauert, quadratic drag.
    Separated flow (|alpha| > ALPHA_STALL): a *bounded* flat-plate extension --
    Cl held near CL_MAX out to ~45 deg and then decaying as sin(2*alpha), Cd
    rising monotonically to 1.20 at 90 deg.  This replaces an earlier quadratic
    stall penalty that reached Cd = 26 at 47 deg, where the axial force
    cancelled to zero and produced a spurious zero-flow root in the BEMT.
    """
    m = min(max(mach, 0.0), 0.92)
    pg = 1.0 / math.sqrt(max(1.0 - m * m, 0.02))     # Prandtl-Glauert
    cla = min(CL_ALPHA_2D * pg, 9.0)                 # rad^-1, capped
    a = math.radians(alpha_deg)
    aa = abs(a)
    a_s = math.radians(ALPHA_STALL)
    if aa <= a_s:
        cl = cla * a
        cd = CD0 + K_INDUCED * cl * cl
    else:
        # bounded post-stall branch (labelled: flat-plate-like, not measured)
        ratio = math.sin(2.0 * aa) / math.sin(2.0 * a_s)
        cl_mag = CL_MAX * min(1.0, max(0.0, ratio))
        cl = math.copysign(cl_mag, a)
        cd_s = CD0 + K_INDUCED * CL_MAX ** 2
        tt = min(1.0, (aa - a_s) / (math.pi / 2 - a_s))
        cd = cd_s + (1.20 - cd_s) * tt ** 1.3
    # drag divergence above M 0.75 (empirical, labelled)
    if m > 0.75:
        cd += 1.2 * (m - 0.75) ** 2
    return cl, cd


def prandtl(B, r, R, r_hub, phi):
    """Prandtl tip + hub loss factor.  phi in rad."""
    s = math.sin(max(abs(phi), 1e-4))
    f_tip = (B / 2.0) * (R - r) / max(r * s, 1e-9)
    f_hub = (B / 2.0) * (r - r_hub) / max(r_hub * s, 1e-9)
    ft = 1.0 if f_tip > 30 else (2.0 / math.pi) * math.acos(min(1.0, math.exp(-f_tip)))
    fh = 1.0 if f_hub > 30 else (2.0 / math.pi) * math.acos(min(1.0, math.exp(-f_hub)))
    return max(ft * fh, 0.01)


def naca_thickness(xc, t=0.06):
    """Half-thickness of a NACA 4-digit thickness line, xc in [0,1]."""
    return 5 * t * (0.2969 * math.sqrt(max(xc, 0)) - 0.1260 * xc
                    - 0.3516 * xc ** 2 + 0.2843 * xc ** 3 - 0.1015 * xc ** 4)


def camber_line(xc, m=0.04, p=0.4):
    """Circular-arc-ish camber, returns (y, slope)."""
    if xc < p:
        y = m / (p * p) * (2 * p * xc - xc * xc)
        dy = 2 * m / (p * p) * (p - xc)
    else:
        y = m / ((1 - p) ** 2) * ((1 - 2 * p) + 2 * p * xc - xc * xc)
        dy = 2 * m / ((1 - p) ** 2) * (p - xc)
    return y, dy


def chord_schedule(r_norm):
    """Chord/c_tip distribution: near-constant with a rounded root."""
    return 0.62 + 0.38 * min(1.0, (r_norm / 0.22) ** 0.6)


def twist_schedule(r_norm, beta_tip_deg, beta_root_deg):
    """Twist from root to tip, slightly convex (high loading inboard)."""
    t = min(max(r_norm, 0.0), 1.0)
    return beta_root_deg + (beta_tip_deg - beta_root_deg) * (t ** 0.72)
# Printed-PLA solid density (g/cm3 nominal 1.24) - used for mass estimates only.
DENSITY_PLA = 1240.0  # kg/m3
