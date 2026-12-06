"""
duct.py -- the duct that the airframe does not have, plus the bypass vanes.

Measured starting point (D:\\ep-audit-evidence\\gripen\\airframe\\duct_probe.json,
sliced by E:\\engineering-portfolio-audit\\scripts\\gripen_duct_probe.py):
  * two inlet mouths at airframe x = -0.8 m (full scale), each 0.829 x 0.352 m
    -> 93.9 x 39.9 mm at model scale, centres y = -0.0777 m, z = +-0.0756 m
  * nothing at all between x = -0.4 ... +2.0 and x = 2.4 ... 6.2
  * one cavity at x = 6.4 m: 0.858 x 0.807 m -> 97.2 x 91.4 mm (the exhaust)
So there is no passage: this file designs one.  All lengths in metres, model
scale (s = 0.113277), airframe axes x = length (nose at -x), y = up, z = span.

Run:  python duct.py            (analysis)
      python duct.py --stl      (also write duct.stl)
"""
import json
import math
import os

import numpy as np

import bemt
import blade
import edf_common as C

EVID = r"D:\ep-audit-evidence\gripen\edf"
S = C.S_MODEL

# ---------------------------------------------------------------- measured --
MOUTH_H = C.INLET_MOUTH_H            # 0.0832 m full scale? -> see below
MOUTH_W = C.INLET_MOUTH_W
MOUTH_H_M = 0.829 * S                # 0.0939 m
MOUTH_W_M = 0.352 * S                # 0.0399 m
MOUTH_X = -0.80 * S                  # -0.0906
MOUTH_Y = -0.686 * S                 # centre of y[-1.018,-0.354]
MOUTH_Z = 0.667 * S                  # centre of z[0.497,0.837]
EXIT_X = 6.40 * S                    # 0.7250
EXIT_H = 0.858 * S                   # 0.0972
EXIT_W = 0.807 * S                   # 0.0914

# ------------------------------------------------------------------ design --
D_FAN = C.D_EXPANDED                 # 0.0781
R_FAN = D_FAN / 2
D_HUB = C.D_HUB                      # 0.026
A_FAN = math.pi / 4 * (D_FAN ** 2 - D_HUB ** 2)      # annulus, m2
A_MOUTH_AS_DRAWN = MOUTH_H_M * MOUTH_W_M             # per mouth, as drawn
A_MOUTHS = 2 * A_MOUTH_AS_DRAWN
FAN_X = 0.680                        # fan plane, model x
DIVERTER_GAP = 0.003                 # 3 mm step ahead of each mouth
LIP_R = 0.006                        # inlet lip radius (0.16 * D_h)
EXIT_RATIO = 0.85                    # exit area / fan face (85 % FSA)
VANE_N = 4
VANE_W = 0.030                       # spanwise, m
VANE_C = 0.013                       # chordwise, m
VANE_T = 0.0012                      # thickness
VANE_ANG_OPEN = 55.0
VANE_ANG_MID = 30.0
SERVO_TORQUE_NM = 1.8 * C.G / 100.0  # 1.8 kg.cm 9 g servo, 6 V


def dh(a, b):
    """Hydraulic diameter of a rectangular section."""
    return 2 * a * b / (a + b)


def area_schedule(open_vanes=False):
    """Station table along the duct, mm2 and A/A_fan.

    The mouths measure 1.76 A_fan as drawn; the throat insert brings the
    closed entry to 1.00 A_fan and the vanes add a further 0.30 A_fan when
    open.  Contraction from throat to fan face is gentle (2 % over 0.68 m).
    """
    vane_extra = VANE_N * VANE_W * VANE_C * math.sin(math.radians(VANE_ANG_OPEN)) \
        if open_vanes else 0.0
    a_throat_each = (A_FAN + vane_extra) / 2      # total entry = 1.00 or 1.30 Af
    rows = []
    def add(name, x, a, note=""):
        rows.append(dict(station=name, x_mm=x * 1000, area_mm2=a * 1e6,
                         ratio=a / A_FAN, note=note))
    add("1 mouth face as drawn (both)", MOUTH_X, 2 * A_MOUTH_AS_DRAWN, "2 x 93.9 x 39.9 mm")
    add("2 mouth throat (insert in)", MOUTH_X, 2 * a_throat_each,
        "2 x 93.9 x %.1f mm" % (a_throat_each / MOUTH_H_M * 1000))
    xs = [0.00, 0.12, 0.28, 0.44, 0.58, FAN_X]
    for x in xs[1:]:
        f = x / FAN_X
        a = 2 * a_throat_each * (1.0 - 0.02 * f)   # gentle contraction
        add(f"3 duct x={x:.2f} m", x, a)
    add("4 fan face (swept annulus)", FAN_X, A_FAN)
    add("5 shroud exit (diffuser end)", 0.745, A_FAN * 1.12, "behind the rotor")
    add("6 nozzle exit", 0.790, A_FAN * EXIT_RATIO, "85 % FSA")
    return rows, a_throat_each, vane_extra


def sbend():
    """Curvature check of the two legs from the mouths to the fan face."""
    dx = FAN_X - MOUTH_X
    off_z = MOUTH_Z
    off_y = abs(MOUTH_Y)
    r_z = dx * dx / (8 * off_z)
    r_y = dx * dx / (8 * off_y)
    d_h = dh(MOUTH_H_M, MOUTH_W_M)
    return dict(dx=dx, off_z=off_z, off_y=off_y, R_z=r_z, R_y=r_y, d_h=d_h,
                Rz_over_dh=r_z / d_h, Ry_over_dh=r_y / d_h,
                limit=1.5, note="R/D_h > 1.5 avoids bend separation (common "
                                "ducting rule of thumb; the bend here is gentle)")


def blast_layer():
    """Boundary-layer thickness of the airframe skin at the mouth station."""
    x = abs(MOUTH_X)
    v = 40.0
    re = v * x / C.NU
    delta_lam = 5.0 * math.sqrt(C.NU * x / v)
    return dict(x=x, re=re, delta_laminar=delta_lam, delta_turbulent=0.37 * x / re ** 0.2,
                diverter_gap=DIVERTER_GAP,
                verdict="diverter gap >= 3x laminar BL" if DIVERTER_GAP > 3 * delta_lam
                        else "gap marginal")


def blockage():
    """What sits in the flow at the fan face / diffuser."""
    a_motor = math.pi / 4 * 0.028 ** 2
    a_struts = 3 * 0.003 * 0.012
    a_cone = 0.00012
    a_diff = A_FAN * 1.12
    b = a_motor + a_struts + a_cone
    return dict(motor_mm2=a_motor * 1e6, struts_mm2=a_struts * 1e6,
                cone_mm2=a_cone * 1e6, total_mm2=b * 1e6,
                frac_of_diffuser=b / a_diff, frac_of_fan_face=b / A_FAN,
                exit_area_needed_mm2=(A_FAN * EXIT_RATIO + b) * 1e6)


def vane_loads(v_max=40.0, static_vel=55.0):
    """Hinge moment of one bypass vane in the two worst cases."""
    c = VANE_C
    a = VANE_W * VANE_C
    out = {}
    for name, v, ang in (("static, open 55 deg", static_vel, VANE_ANG_OPEN),
                         ("in flight, actuating 30 deg", v_max, VANE_ANG_MID),
                         ("in flight, closed (duct suction)", v_max, 0.0)):
        q = 0.5 * C.RHO * v * v
        cn = 1.2 * math.sin(2 * math.radians(ang)) if ang > 0 else 0.0
        if ang == 0.0:
            # flush vane: the actuator must hold it against the duct suction
            cp_duct = 0.35                 # fraction of freestream q inside the duct
            dp = cp_duct * q
            n = dp * a
            arm = c * 0.15                 # pressure centroid near the hinge line
        else:
            n = q * a * cn
            arm = c * 0.43                # flat-plate pressure centroid behind the hinge
        m = n * arm
        out[name] = dict(v=v, q=q, cn=cn, normal_N=n, arm_mm=arm * 1000,
                         moment_Nm=m, moment_kgcm=m / C.G * 100)
    worst = max(out.values(), key=lambda d: d["moment_Nm"])
    out["servo"] = dict(available_Nm=SERVO_TORQUE_NM,
                        available_kgcm=SERVO_TORQUE_NM / C.G * 100,
                        worst_Nm=worst["moment_Nm"],
                        margin=1.0 * SERVO_TORQUE_NM / worst["moment_Nm"],
                        verdict=("adequate" if SERVO_TORQUE_NM > 3 * worst["moment_Nm"]
                                 else "marginal - needs a bigger servo"))
    return out


def static_gain(cruise_v=40.0):
    """1-D estimate of what the open vanes buy at static, via inlet loss.

    Inlet loss is charged as K * 0.5*rho*Va^2 acting on the fan face (the
    `duct_K` hook in bemt.py).  K falls as the inlet area grows: a mouth at
    A/A_f = 1.0 needs to accelerate the flow from rest and behaves like a
    sharp-edged entry (K ~ 1.0); at 1.37 the same mouth is closer to a
    bellmouth (K ~ 0.55).  Those two coefficients are ESTIMATES from standard
    inlet-loss practice, not measured here -- the sensitivity is printed.
    """
    rows = []
    for label, k, ratio in (("vanes closed", 1.00, 1.00), ("vanes open", 0.55, 1.37)):
        s = bemt.solve_rotor(D_FAN, blade.DESIGN["B"], blade.DESIGN["rpm"], 0.0,
                             chord_tip_ratio=blade.DESIGN["ctip"],
                             beta_tip_deg=blade.DESIGN["btip"],
                             beta_root_deg=blade.DESIGN["btip"] + blade.ROOT_TWIST_ADD,
                             n=100, duct_K=k)
        rows.append(dict(label=label, K=k, ratio=ratio, T=s["T"], T_inst=s["T_inst"],
                         Va=s["Va"], dP_inlet=0.5 * C.RHO * s["Va"] ** 2 * k))
    gain = rows[1]["T_inst"] - rows[0]["T_inst"]
    # cruise drag of the open vanes, flat plates at 55 deg in the freestream
    q = 0.5 * C.RHO * cruise_v ** 2
    a_tot = VANE_N * VANE_W * VANE_C
    d_open = q * a_tot * 1.1 * math.sin(math.radians(VANE_ANG_OPEN)) ** 2
    return dict(rows=rows, gain_N=gain,
                gain_pct=100 * gain / rows[0]["T_inst"],
                drag_open_N=d_open, drag_open_pct_of_mouth=None,
                cruise_v=cruise_v)


def area_check():
    """Fan-face blockage and the area ratios that matter."""
    return dict(A_fan_mm2=A_FAN * 1e6, A_mouths_as_drawn_mm2=A_MOUTHS * 1e6,
                mouths_over_fan=A_MOUTHS / A_FAN,
                exit_cavity_mm2=EXIT_H * EXIT_W * 1e6,
                exit_cavity_over_fan=EXIT_H * EXIT_W / A_FAN,
                exit_design_mm2=A_FAN * EXIT_RATIO * 1e6,
                exit_design_d_mm=2 * math.sqrt(A_FAN * EXIT_RATIO / math.pi) * 1000)


# ---------------------------------------------------------------------- STL --
def _leg_section(t, sign):
    """One S-duct leg section at parameter t, as a 24-point polygon (y,z)."""
    n = 24
    th = np.linspace(0, 2 * math.pi, n, endpoint=False)
    # start: rounded rectangle at the mouth; end: half annulus at the fan face
    a0, b0 = MOUTH_H_M / 2, 0.0227 / 2          # closed-vane throat
    y0, z0 = MOUTH_Y, sign * MOUTH_Z
    # end section sits on the fan face, offset from the axis by the hub
    a1, b1 = (R_FAN - D_HUB / 2) / 2, R_FAN * 0.9
    y1, z1 = -0.020, sign * (D_HUB / 2 + (R_FAN - D_HUB / 2) / 2)
    f = t
    a = a0 + (a1 - a0) * f
    b = b0 + (b1 - b0) * f
    y = y0 + (y1 - y0) * f
    z = z0 + (z1 - z0) * f + sign * 0.004 * math.sin(math.pi * f)   # S-bend bulge
    # superellipse: n=6 at the mouth (nearly rectangular) -> 2 at the fan (oval)
    p = 6.0 + (2.0 - 6.0) * f
    pts = []
    for ang in th:
        cy, cz = math.cos(ang), math.sin(ang)
        pts.append((y + a * math.copysign(abs(cy) ** (2.0 / p), cy),
                    z + b * math.copysign(abs(cz) ** (2.0 / p), cz)))
    return pts


def build_duct_stl(path, n_sec=10, n_pt=24):
    import cadquery as cq
    ts = np.linspace(0.0, 1.0, n_sec)
    xs = MOUTH_X + (FAN_X - MOUTH_X) * (0.15 * ts + 0.85 * ts ** 1.4)
    legs = []
    for sign in (+1, -1):
        wires = []
        for t, x in zip(ts, xs):
            pts = _leg_section(t, sign)
            wires.append(cq.Wire.makePolygon([cq.Vector(x, y, z) for (y, z) in pts],
                                             close=True))
        legs.append(cq.Solid.makeLoft(wires, ruled=False))
    # axisymmetric shell: shroud, diffuser, nozzle
    prof = [(R_FAN + 0.0015, 0.0), (R_FAN + 0.004, 0.0), (R_FAN + 0.010, 0.045),
            (R_FAN + 0.012, 0.065), (R_FAN * EXIT_RATIO ** 0.5 + 0.002, 0.110),
            (R_FAN + 0.006, 0.075)]
    shroud = cq.Workplane("YZ").moveTo(prof[0][0], prof[0][1]).lineTo(*prof[1])
    shroud = shroud.lineTo(*prof[2]).lineTo(*prof[3]).lineTo(*prof[4])
    shroud = shroud.threePointArc((R_FAN + 0.004, 0.100), prof[5]).close()
    shroud = shroud.revolve(360, (0, 0, 0), (1, 0, 0)).translate((FAN_X, 0, 0))
    body = shroud
    for leg in legs:
        body = body.union(cq.Workplane("XY").add(leg))
    cq.exporters.export(body, path, tolerance=0.0003, angularTolerance=0.2)
    try:
        vol = body.val().Volume()
    except Exception:
        vol = float("nan")
    return vol


def main(with_stl=False):
    os.makedirs(EVID, exist_ok=True)
    out = {}
    print("=== what exists (measured, duct_probe.json) ===")
    print(f"  two inlet mouths, each {MOUTH_H_M*1000:.1f} x {MOUTH_W_M*1000:.1f} mm "
          f"= {A_MOUTH_AS_DRAWN*1e6:.0f} mm2 each, {A_MOUTHS*1e6:.0f} mm2 total")
    print(f"  fan face (annulus, D {D_FAN*1000:.1f} / hub {D_HUB*1000:.0f}) "
          f"= {A_FAN*1e6:.0f} mm2")
    print(f"  mouths / fan face = {A_MOUTHS/A_FAN:.2f}  (wanted 0.9-1.1)")
    print(f"  exhaust cavity {EXIT_H*1000:.1f} x {EXIT_W*1000:.1f} = "
          f"{EXIT_H*EXIT_W*1e6:.0f} mm2 = {EXIT_H*EXIT_W/A_FAN:.2f} x fan face")
    print("  x = -0.4 ... +2.0 and +2.4 ... +6.2 m: NO passage at all")

    print("\n=== area schedule (mm2) ===")
    for open_v in (False, True):
        rows, throat_each, extra = area_schedule(open_v)
        key = "area_open" if open_v else "area_closed"
        out[key] = rows
        if open_v:
            out["vane_extra_mm2"] = extra * 1e6
            print(f"\n  --- vanes OPEN (+{extra*1e6:.0f} mm2 entry area) ---")
            for r in rows[:3]:
                print(f"  {r['station']:34s} x {r['x_mm']:7.1f} mm  "
                      f"{r['area_mm2']:7.0f} mm2  {r['ratio']:.3f} A_fan")
            print(f"  total entry open = {rows[1]['ratio']:.3f} A_fan (closed was 1.000)")
        else:
            print("  --- vanes CLOSED ---")
            for r in rows:
                print(f"  {r['station']:34s} x {r['x_mm']:7.1f} mm  "
                      f"{r['area_mm2']:7.0f} mm2  {r['ratio']:.3f} A_fan")

    print("\n=== S-bend ===")
    b = sbend(); out["sbend"] = b
    for k, v in b.items():
        print(f"  {k:12s} {v}")

    print("\n=== boundary-layer diverter ===")
    bl = blast_layer(); out["bl"] = bl
    print(f"  mouth at x = {bl['x']*1000:.1f} mm, Re {bl['re']:.2e}, laminar delta "
          f"{bl['delta_laminar']*1000:.2f} mm, turbulent {bl['delta_turbulent']*1000:.2f} mm")
    print(f"  diverter step {bl['diverter_gap']*1000:.1f} mm -> {bl['verdict']}")

    print("\n=== blockage ===")
    bk = blockage(); out["blockage"] = bk
    print(f"  motor {bk['motor_mm2']:.0f} + struts {bk['struts_mm2']:.0f} + cone "
          f"{bk['cone_mm2']:.0f} = {bk['total_mm2']:.0f} mm2 = "
          f"{bk['frac_of_diffuser']*100:.1f} % of the diffuser, "
          f"{bk['frac_of_fan_face']*100:.1f} % of the fan face")
    print(f"  exit area to keep 0.85 FSA with that blockage: "
          f"{bk['exit_area_needed_mm2']:.0f} mm2")

    print("\n=== bypass vane hinge moments ===")
    vl = vane_loads(); out["vanes"] = vl
    for k in ("static, open 55 deg", "in flight, actuating 30 deg",
              "in flight, closed (duct suction)"):
        d = vl[k]
        print(f"  {k:35s} v {d['v']:4.0f} m/s  q {d['q']:5.0f} Pa  CN {d['cn']:.2f}  "
              f"N {d['normal_N']:5.2f} N  arm {d['arm_mm']:4.1f} mm  "
              f"M {d['moment_Nm']*1000:6.2f} mN.m ({d['moment_kgcm']:.2f} kg.cm)")
    s = vl["servo"]
    print(f"  servo: {s['available_Nm']:.3f} N.m ({s['available_kgcm']:.2f} kg.cm) vs "
          f"worst {s['worst_Nm']:.4f} N.m -> margin {s['margin']:.1f}x  ({s['verdict']})")

    print("\n=== what the open vanes buy ===")
    g = static_gain(); out["static_gain"] = g
    for r in g["rows"]:
        print(f"  {r['label']:12s} K {r['K']:.2f}  Va {r['Va']:5.1f} m/s  "
              f"dP_inlet {r['dP_inlet']:6.0f} Pa  T {r['T']:5.2f} N  "
              f"T_inst {r['T_inst']:5.2f} N")
    print(f"  static thrust gain {g['gain_N']:+.2f} N ({g['gain_pct']:+.0f} %)")
    print(f"  cruise drag penalty with vanes open at {g['cruise_v']:.0f} m/s: "
          f"{g['drag_open_N']:.2f} N")

    print("\n=== area summary ===")
    ac = area_check(); out["area"] = ac
    for k, v in ac.items():
        print(f"  {k:26s} {v:.1f}")

    out["design"] = dict(mouth_x=MOUTH_X, mouth_y=MOUTH_Y, mouth_z=MOUTH_Z,
                         fan_x=FAN_X, D_fan=D_FAN, D_hub=D_HUB, lip_r=LIP_R,
                         diverter_gap=DIVERTER_GAP, exit_ratio=EXIT_RATIO,
                         vane_n=VANE_N, vane_w=VANE_W, vane_c=VANE_C,
                         vane_t=VANE_T, vane_open_deg=VANE_ANG_OPEN,
                         vane_mid_deg=VANE_ANG_MID)
    if with_stl:
        p = os.path.join(EVID, "duct.stl")
        try:
            vol = build_duct_stl(p)
            print(f"\nduct.stl written, volume {vol*1e6:.1f} cm3, "
                  f"PLA mass {vol*C.DENSITY_PLA*1000:.1f} g solid "
                  f"(a printed shell at 0.8 mm is ~{vol*C.DENSITY_PLA*1000*0.25:.0f} g)")
            out["stl"] = dict(volume_m3=vol)
        except Exception as e:
            print(f"\nduct.stl FAILED: {type(e).__name__}: {e}")
            out["stl"] = dict(error=str(e))

    json.dump(out, open(os.path.join(EVID, "duct_results.json"), "w"), indent=1,
              default=float)
    print(f"wrote {os.path.join(EVID, 'duct_results.json')}")


if __name__ == "__main__":
    import sys
    main("--stl" in sys.argv)

