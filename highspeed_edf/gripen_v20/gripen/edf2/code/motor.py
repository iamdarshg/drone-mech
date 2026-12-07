"""
motor.py -- EDF motor, ESC and battery sizing on the rotor from blade.py.

Everything here is computed from the rotor torque curve that bemt.py produces
and from a standard DC-motor model

    V_t = I*Rm + Ke*omega            (steady state, brushless 3-phase DC equiv.)
    Q   = Kt*(I - Io)                Kt = Ke  [SI]
    P_el = V_t*I ;  P_cu = I^2*Rm ;  P_0 = V_t*Io
    P_shaft = P_el - P_cu - P_0

Motor constants: the 80 mm / 6S unit is CALIBRATED to the one published
operating point I could obtain (FMS 80 mm 12-blade, 3270 2000 Kv: 25.0 V,
98 A). Rm and Io follow from requiring 45,800 rpm at that point (the rpm my
BEMT needs to make the published 3200 gf).  That is a calibration, not an
independent validation of the thrust -- stated as such in the report.
The 40 mm / 4S unit is an ASSUMPTION set (XFly 1413 5000 Kv, no Rm/Io
published); it is only used to close out the 37.3 mm option.

Run:  python motor.py
"""
import json
import math
import os

import numpy as np
from scipy.optimize import brentq

import bemt
import blade
import edf_common as C

EVID = r"D:\ep-audit-evidence\gripen\edf"

MOTORS = {
    "FMS3270-2000KV-80mm": dict(
        label="FMS 80 mm 12-blade / 3270 2000 Kv inrunner",
        Kv=2000.0, Rm=0.0214, Io=6.5, mass=0.300,
        provenance="calibrated to published 25.0 V / 98 A / 3200 gf",
        copper_mass=0.055, r_th=1.0),
    "XFly1413-5000KV-40mm": dict(
        label="XFly 40 mm 12-blade / 1413 5000 Kv outrunner",
        Kv=5000.0, Rm=0.0300, Io=1.2, mass=0.040,
        provenance="ASSUMED Rm/Io (not published); thrust 360 gf/3S, 500 gf/4S",
        copper_mass=0.008, r_th=4.0),
}

# Airframe drag reference.  This block used to say "my own estimate, NOT the
# aero engineer's report (absent at time of writing)" and carried S_PLAN 0.483
# with CD0 0.030.  The report now exists, so the placeholder is replaced by it.
#
# The polar is a BUILD-UP, not a solution (HANDOFF.md:39): 1.5868 m2 wetted,
# fully turbulent Cf = 0.074/Re^0.2 at Re 1.42e7 gives a skin-friction drag
# area of 0.004358 m2.  Against the scaled reference area from aero/trim.json
# (S_ref_full 27.46071 m2 x scale 0.1132666^2 = 0.352302 m2) that is a floor
# CD0 of 0.01237, and the build-up with a 10 % allowance is CD0 0.0206 at
# build-up/floor = 1.51, inside the 1.2-2.2 band a real build-up occupies.
# Consistency check: q(480 km/h) * 0.3523 * 0.0206 = 79.03 N, which is the
# DRAG_480 = 79.10 N the propulsion closure uses; the 0.07 N difference is the
# CD0 being rounded to four digits.  Two different drag models in this repo
# (0.483 m2 at CD0 0.030 = 115.1 N at 480 km/h) disagreed by a factor of 1.46
# and only the build-up one is traceable, so the placeholder is retired.
S_REF = 27.46071 * 0.1132666 ** 2      # m2, aero/trim.json S_ref_full x scale^2
S_PLAN = 0.4832         # m2 planform, kept for wing-loading and aspect ratio
CD0_AIRFRAME = 0.0206   # HANDOFF.md:39 build-up, 10 % allowance on 0.01873
AR = (0.85 ** 2) / S_PLAN
K_IND = 1.0 / (math.pi * AR * 0.80)


TOTAL_MASS = 3.0        # kg, used only as drag_n's last-resort default


CL_VALID_MAX = 1.3      # trimmed CL above which the polar's induced term is fiction


def drag_n(v, mass_kg=None):
    """Airframe drag at speed v [m/s]; induced term from the trimmed CL.

    Uses S_REF (the reference area the CD0 build-up was derived against), not
    S_PLAN.  Mixing the two was worth a factor of 1.37 at 480 km/h.

    TOTAL_MASS lives at module scope, not in the __main__ block: defined there
    it made this function work when run as a script and raise NameError for
    every importer.  A default that only exists during __main__ is not a
    default.

    Validity: below roughly 60 km/h at flying mass the trimmed CL exceeds
    CL_VALID_MAX and the returned induced term is not usable -- v = 8.33 m/s
    gives CL 5.24 and 109.6 N, which is a statement that this polar was never
    fitted down there, not a drag figure.  Callers below that speed must
    supply their own low-speed model.  The caller-visible signal is the
    returned cl, so check it.
    """
    q = 0.5 * C.RHO * v * v
    w = (mass_kg or TOTAL_MASS) * C.G
    cl = w / (q * S_REF)
    return q * S_REF * (CD0_AIRFRAME + K_IND * cl * cl), cl


def rotor_torque(rpm, design=None, n=90):
    """Shaft torque the rotor demands at this rpm (BEMT, static)."""
    d = design or blade.DESIGN
    s = bemt.solve_rotor(d["D"], d["B"], rpm, 0.0, chord_tip_ratio=d["ctip"],
                         beta_tip_deg=d["btip"],
                         beta_root_deg=d["btip"] + blade.ROOT_TWIST_ADD, n=n)
    return s["Q"], s["T"]


def op_point(motor, cells, design=None, r_cell=0.0035, r_wire=0.004,
             v_cell=4.20, label=""):
    """Solve the coupled motor/rotor operating point on a real pack."""
    m = MOTORS[motor]
    Kv, Rm, Io = m["Kv"], m["Rm"], m["Io"]
    Ke = 60.0 / (2.0 * math.pi * Kv)
    v_oc = cells * v_cell
    r_pack = cells * r_cell + r_wire

    def resid(rpm):
        om = 2.0 * math.pi * rpm / 60.0
        q_rot, _ = rotor_torque(rpm, design)
        f = lambda I: q_rot - Ke * (I - Io)
        # I from the electrical loop: V_oc - I*(r_pack+Rm) = Ke*om
        i_loop = (v_oc - Ke * om) / (r_pack + Rm)
        i_req = q_rot / Ke + Io
        return i_loop - i_req

    lo, hi = 1000.0, Kv * v_oc * 1.05
    while resid(hi) > 0:
        hi *= 0.995
    rpm = brentq(resid, lo, hi, xtol=0.5, maxiter=80)
    om = 2.0 * math.pi * rpm / 60.0
    q_rot, t_rot = rotor_torque(rpm, design)
    i = (v_oc - Ke * om) / (r_pack + Rm)
    v_t = v_oc - i * r_pack
    p_el = v_t * i
    p_cu = i * i * Rm
    p_0 = v_t * Io
    p_sh = q_rot * om
    s = bemt.solve_rotor((design or blade.DESIGN)["D"], (design or blade.DESIGN)["B"],
                         rpm, 0.0, chord_tip_ratio=(design or blade.DESIGN)["ctip"],
                         beta_tip_deg=(design or blade.DESIGN)["btip"],
                         beta_root_deg=(design or blade.DESIGN)["btip"]
                         + blade.ROOT_TWIST_ADD, n=90)
    return dict(label=label, cells=cells, motor=motor, rpm=rpm, v_oc=v_oc,
                v_term=v_t, I=i, P_el=p_el, P_cu=p_cu, P_0=p_0, P_shaft=p_sh,
                T=s["T"], FM=s["FM"], FM_ogv=s["FM_ogv"], Q=q_rot,
                tip_mach=s["tip_mach"], eta_motor=p_sh / p_el,
                eta_pack=p_el / (v_oc * i),
                esc_min=1.25 * i, thrust_per_kw=s["T"] / (p_el / 1000.0))


def thermal(op, ambient=25.0, t_end=180.0):
    """Lumped winding node: m*c*dT/dt = I^2*Rm - (T - Tamb)/R_th."""
    m = MOTORS[op["motor"]]
    c_p = 385.0
    mc = m["copper_mass"] * c_p
    r_th = m["r_th"]
    q = op["I"] ** 2 * MOTORS[op["motor"]]["Rm"]
    t_ss = ambient + q * r_th
    t, dt, hist = ambient, 0.5, []
    t100 = None
    while t < t_end:
        t += (q - (t - ambient) / r_th) / mc * dt
        hist.append((t_end if False else len(hist) * dt, t))
        if t100 is None and t >= 100.0:
            t100 = len(hist) * dt
    i_cont = math.sqrt(60.0 / r_th / MOTORS[op["motor"]]["Rm"])     # dT = 60 K continuous
    return dict(q_cu=q, T_ss=t_ss, t_to_100C=t100, I_cont=i_cont,
                hist=hist, ambient=ambient)


def max_rpm(cells, r_cell=0.0035, r_wire=0.004, v_cell=4.20, design=None,
            Rm=0.0214, Io=6.5):
    """Highest rpm a given cell count can reach on this rotor (best Kv).

    The pack is limited by its resistive drop:
        V_oc - I*(R_pack+Rm) = Ke*omega,   Q = Ke*(I-Io)
    Eliminating Ke gives f(I) = V_oc - I*R_tot - Q*omega/(I-Io); the best
    current is I* = Io + sqrt(Q*omega/R_tot), and the pack can only drive the
    rotor while max f >= 0.  Solve max f = 0 for the rpm.
    """
    r_pack = cells * r_cell + r_wire
    r_tot = r_pack + Rm
    v_oc = cells * v_cell

    def fmax(rpm):
        q, t = rotor_torque(rpm, design)
        om = 2.0 * math.pi * rpm / 60.0
        s = math.sqrt(max(q * om / r_tot, 1e-12))
        return v_oc - (Io + s) * r_tot - q * om / s, s, q, t

    lo, hi = 3000.0, 200000.0
    for _ in range(70):
        mid = 0.5 * (lo + hi)
        if fmax(mid)[0] >= 0:
            lo = mid
        else:
            hi = mid
    rpm = lo
    fm, s, q, t = fmax(rpm)
    i = Io + s
    om = 2.0 * math.pi * rpm / 60.0
    ke = q / (i - Io)
    return dict(cells=cells, rpm=rpm, Kv=60.0 / (2.0 * math.pi * ke), I=i,
                P_el=v_oc * i, P_cu=i * i * Rm, T=t, Q=q, P_shaft=q * om)


def main():
    os.makedirs(EVID, exist_ok=True)
    design = blade.DESIGN
    out = {}
    print("=== rotor on the design rpm ===")
    q46, t46 = rotor_torque(design["rpm"], design)
    print(f"  {design['rpm']:.0f} rpm: T {t46:.2f} N, Q {q46:.4f} N.m, "
          f"P_shaft {q46*2*math.pi*design['rpm']/60:.0f} W")

    print("\n=== 3S / 4S / 6S on the 78.1 mm 9-blade rotor, 2000 Kv motor ===")
    print("  pack            V_oc  V_term     rpm      I     P_el  P_shaft   T     "
          "eta_m  eta_pk  tipM")
    rows = []
    for cells in (3, 4, 6):
        op = op_point("FMS3270-2000KV-80mm", cells, design)
        rows.append(op)
        print(f"  {cells}S ({cells*4.2:5.1f} V)  {op['v_oc']:5.1f} {op['v_term']:6.1f} "
              f"{op['rpm']:7.0f} {op['I']:6.1f} {op['P_el']:7.0f} {op['P_shaft']:7.0f} "
              f"{op['T']:6.2f} {op['eta_motor']:6.3f} {op['eta_pack']:6.3f} "
              f"{op['tip_mach']:5.3f}")
    out["ops_3_4_6"] = rows

    print("\n=== 37.3 mm option: XFly 5000 Kv on 3S / 4S ===")
    small = []
    d37 = dict(D=C.D_SHIPPED, B=5, rpm=50000.0, ctip=0.50, btip=30.0)
    for cells in (3, 4):
        op = op_point("XFly1413-5000KV-40mm", cells, d37)
        small.append(op)
        print(f"  {cells}S: {op['rpm']:6.0f} rpm, I {op['I']:5.1f} A, "
              f"P_el {op['P_el']:5.0f} W, T {op['T']:5.2f} N, "
              f"tip Mach {op['tip_mach']:.3f}")
    print(f"  published claims 360 gf (3S) / 500 gf (4S) = "
          f"{0.360*C.G:.2f} / {0.500*C.G:.2f} N -> my model gives "
          f"{small[0]['T']:.2f} / {small[1]['T']:.2f} N")
    print(f"  even taking the manufacturer's 500 gf at face value, the 37.3 mm "
          f"unit is {blade.T_REQ/(0.500*C.G):.1f}x short of the {blade.T_REQ:.1f} N target")
    out["ops_37mm"] = small

    print("\n=== voltage scaling: Kv chosen to hold ~design rpm, same rotor ===")
    print("  cells   Kv    V_oc   rpm       I     P_el   P_cu     T    eta_m  "
          "ESC>=A")
    req = []
    for cells, kv in ((6, 2000.0), (7, 1800.0), (8, 1600.0), (10, 1300.0), (12, 1200.0)):
        m2 = dict(MOTORS["FMS3270-2000KV-80mm"])
        m2["Kv"] = kv
        MOTORS["_tmp"] = m2
        op = op_point("_tmp", cells, design)
        req.append(op)
        print(f"  {cells:2d}S  {kv:5.0f} {op['v_oc']:5.1f} {op['rpm']:7.0f} "
              f"{op['I']:6.1f} {op['P_el']:7.0f} {op['P_cu']:7.0f} {op['T']:6.2f} "
              f"{op['eta_motor']:6.3f} {op['esc_min']:6.0f}")
    del MOTORS["_tmp"]
    out["voltage_scaling"] = req

    print("\n=== thermal: 6S full-throttle point ===")
    op6 = rows[-1]
    th = thermal(op6)
    print(f"  copper loss {th['q_cu']:.0f} W in {MOTORS[op6['motor']]['copper_mass']*1000:.0f} g "
          f"copper, R_th {MOTORS[op6['motor']]['r_th']:.1f} K/W")
    print(f"  steady state winding {th['T_ss']:.0f} C -> NOT continuous")
    print(f"  time to 100 C: {th['t_to_100C']:.1f} s (from 25 C, no airflow margin)")
    print(f"  continuous current for 60 K rise: {th['I_cont']:.1f} A "
          f"({th['I_cont']/op6['I']*100:.0f} % of the full-throttle current)")
    out["thermal_6s"] = {k: v for k, v in th.items() if k != "hist"}

    print("\n=== battery ===")
    packs = [
        ("6S 3300 mAh 45C", 6, 3.3, 45),
        ("6S 5000 mAh 30C", 6, 5.0, 30),
        ("6S 2200 mAh 60C", 6, 2.2, 60),
    ]
    print("  pack                 mass g  Wh   max A  full thr   cruise  C-rate ok")
    bat = []
    cruise_v = 30.0
    d_cruise, cl_c = drag_n(cruise_v)
    # cruise propulsive power: solve rpm where T(V0=30) = drag
    def t_at(rpm, v):
        s = bemt.solve_rotor(design["D"], design["B"], rpm, v,
                             chord_tip_ratio=design["ctip"],
                             beta_tip_deg=design["btip"],
                             beta_root_deg=design["btip"] + blade.ROOT_TWIST_ADD, n=70)
        return s["T"], s["Q"] * 2 * math.pi * rpm / 60
    lo, hi = 8000.0, 46000.0
    rpm_c = brentq(lambda x: t_at(x, cruise_v)[0] - d_cruise, lo, hi, xtol=5.0)
    t_c, p_sh_c = t_at(rpm_c, cruise_v)
    p_el_c = p_sh_c / 0.82
    print(f"  cruise {cruise_v:.0f} m/s: drag {d_cruise:.2f} N (Cl {cl_c:.3f}), "
          f"rotor {rpm_c:.0f} rpm, P_shaft {p_sh_c:.0f} W, P_el ~{p_el_c:.0f} W")
    for name, cells, mah, crate in packs:
        wh = cells * 3.7 * mah
        m_g = wh / 180.0 * 1000   # 180 Wh/kg pack-level specific energy
        max_a = mah * crate
        t_full = wh * 3600 / op6["P_el"] / 60.0
        t_cru = wh * 3600 / p_el_c / 60.0
        ok = "yes" if max_a > op6["I"] else "NO"
        bat.append(dict(name=name, cells=cells, mah=mah, crate=crate, wh=wh,
                        mass_g=m_g, max_a=max_a, t_full_min=t_full,
                        t_cruise_min=t_cru, c_rate_ok=ok))
        print(f"  {name:20s} {m_g:6.0f} {wh:5.1f} {max_a:6.0f}  {t_full:5.2f} min "
              f"{t_cru:5.1f} min   {ok}")
    out["battery"] = bat
    out["cruise"] = dict(v=cruise_v, drag=d_cruise, cl=cl_c, rpm=rpm_c,
                         P_shaft=p_sh_c, P_el=p_el_c)

    print("\n=== mass budget and T/W (fail closed) ===")
    items = [
        ("printed airframe shell", 2.000, "AGENT_BOARD:3981-3983 (0.99 mm wall)"),
        ("motor FMS 3270", 0.300, "manufacturer"),
        ("rotor (solid PLA)", 0.0226, "rotor_mass.json"),
        ("duct + OGVs (printed, 0.8 mm)", 0.055, "estimate, 320 cm2 x 0.8 mm"),
        ("ESC 120 A", 0.110, "typical 6S 120 A"),
        ("2x servo + linkage (bypass vanes)", 0.045, "9 g servo + horn"),
        ("receiver + wiring", 0.020, "typical"),
    ]
    for cells in (6,):
        pass
    pack_mass = 0.405   # 6S 3300 45C, computed below
    items.append(("battery 6S 3300 45C", 0.405, "0.405 kg typical"))
    tot = sum(i[1] for i in items)
    print(f"  {'item':34s} {'kg':>7s}  source")
    for n, m, src in items:
        print(f"  {n:34s} {m:7.3f}  {src}")
    print(f"  {'TOTAL':34s} {tot:7.3f}  (2.00 kg airframe excluded propulsion)")
    tw_avail = op6["T"] / (tot * C.G)
    tw_need = 2.00
    print(f"  thrust {op6['T']:.2f} N / weight {tot*C.G:.2f} N = T/W {tw_avail:.2f}")
    print(f"  target T/W {tw_need:.2f} needs {tw_need*tot*C.G:.2f} N -> "
          f"shortfall {tw_need*tot*C.G/op6['T']:.2f}x")
    out["mass"] = dict(items=items, total=tot, T=op6["T"],
                       T_W=tw_avail, T_W_needed=tw_need,
                       shortfall_x=tw_need * tot * C.G / op6["T"])
    out["esc"] = dict(i_max=max(r["I"] for r in rows), min_rating=op6["esc_min"])

    json.dump(out, open(os.path.join(EVID, "motor_results.json"), "w"), indent=1,
              default=float)
    print(f"\nwrote {os.path.join(EVID, 'motor_results.json')}")


if __name__ == "__main__":
    main()



