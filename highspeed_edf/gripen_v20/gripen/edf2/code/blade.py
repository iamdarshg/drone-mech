"""Rotor design for the 0.85 m Gripen EDF.

Duty: 2.00 kg airframe, static thrust target >= 2.0 x weight (39.2 N) with
hand-launch margin, plus a cruise point taken from the thrust curve.

Both candidate diameters in the repo's scale table are evaluated:
    37.3 mm  (fan that fits the duct as drawn)
    78.1 mm  (fan after the owner-authorised inward expansion)

Design variables: blade count B, tip chord / R, tip pitch (from the zero-lift
line; geometric pitch adds the camber zero-lift offset), rpm.
Constraint: tip Mach < 0.75 at full power, no section beyond Cl_max.

Output: chosen geometry table (csv + markdown), and a CadQuery STL of the
B-blade rotor with hub (rotor.stl).

Run:  python blade.py --sweep
      python blade.py --design
"""
import argparse
import csv
import json
import math
import os

import numpy as np

import bemt
import edf_common as C

EVID = r"D:\ep-audit-evidence\gripen\edf"
T_W_REQ = 2.00          # hand-launch margin, x weight  (owner brief)
WEIGHT = C.MASS_AIRFRAME * C.G
T_REQ = T_W_REQ * WEIGHT
TIP_MACH_MAX = 0.75
CAMBER_M = 0.040        # 4 % circular-arc camber
ALPHA_L0_DEG = -2.0     # zero-lift angle of the cambered section
B_RANGE = (5, 6, 7, 8, 9)
CTIP_RANGE = (0.32, 0.38, 0.44, 0.50, 0.56, 0.62)
BTIP_RANGE = (18.0, 21.0, 24.0, 27.0, 30.0)
ROOT_TWIST_ADD = 27.0   # beta_root = beta_tip + this (fan-like twist)


def rpm_for_tip_mach(D, mach=TIP_MACH_MAX):
    return mach * C.A_SOUND * 60.0 / (math.pi * D)


def sweep(D, rpm, B_values=B_RANGE, ctip_values=CTIP_RANGE, btip_values=BTIP_RANGE,
          n=100, verbose=True):
    rows = []
    for B in B_values:
        for ct in ctip_values:
            for bt in btip_values:
                s = bemt.solve_rotor(D, B, rpm, 0.0, chord_tip_ratio=ct,
                                     beta_tip_deg=bt, beta_root_deg=bt + ROOT_TWIST_ADD,
                                     n=n)
                rows.append(dict(D_mm=D * 1000, rpm=rpm, B=B, ctip=ct, btip=bt,
                                 T=s["T"], P=s["P"], Q=s["Q"], FM=s["FM"],
                                 eta=s["FM"], alpha_root=s["alpha_root"],
                                 alpha_tip=s["alpha_tip"], cl_max=s["cl_max"],
                                 tip_mach=s["tip_mach"], Va=s["Va"],
                                 mdot=s["mdot"], cd_mean=s["cd_mean"]))
    rows.sort(key=lambda r: r["T"], reverse=True)
    if verbose:
        print(f"{'B':>2s} {'c/R':>5s} {'btip':>5s} {'T(N)':>7s} {'P(W)':>7s} "
              f"{'FM':>5s} {'aRoot':>6s} {'aTip':>6s} {'Clmax':>6s} {'Mt':>5s}")
        for r in rows[:18]:
            print(f"{r['B']:2d} {r['ctip']:5.2f} {r['btip']:5.1f} {r['T']:7.2f} "
                  f"{r['P']:7.0f} {r['FM']:5.3f} {r['alpha_root']:6.1f} "
                  f"{r['alpha_tip']:6.1f} {r['cl_max']:6.2f} {r['tip_mach']:5.3f}")
    return rows


def best_meeting(rows, target, stall_free=True):
    """Highest-FM candidate whose thrust is within 2 % of the target."""
    ok = [r for r in rows if abs(r["T"] / target - 1.0) <= 0.02
          and (not stall_free or r["cl_max"] <= C.CL_MAX + 1e-6)]
    if not ok:
        ok = [r for r in rows if r["T"] >= target
              and (not stall_free or r["cl_max"] <= C.CL_MAX + 1e-6)]
    if not ok:
        return None
    return max(ok, key=lambda r: r["FM"])


def small_fan_case():
    """Prove the 37.3 mm fan cannot make the target, with numbers."""
    D = C.D_SHIPPED
    rpm_max = 74000.0                     # 5000 Kv x 4S x 90 % (XFly 1413)
    out = []
    for rpm in (50000.0, 62000.0, rpm_max):
        s = bemt.solve_rotor(D, 5, rpm, 0.0, r_hub_ratio=0.30, chord_tip_ratio=0.45,
                             beta_tip_deg=28.0, beta_root_deg=52.0, n=100)
        out.append(dict(rpm=rpm, T=s["T"], P=s["P"], FM=s["FM"],
                        tip_mach=s["tip_mach"], Va=s["Va"]))
    # ideal (momentum) ceiling at the same tip speed and 40 % axial/tip ratio
    tip = math.pi * D * rpm_max / 60.0
    vi = 0.40 * tip
    A = C.area(D) * (1 - 0.30 ** 2)
    t_ideal = 2 * C.RHO * A * vi * vi
    return dict(cases=out, rpm_max=rpm_max, tip_speed=tip, vi_ideal=vi,
                T_ideal_ceiling=t_ideal, A=A)


def build_rotor_stl(design, path, n_sec=14, n_pt=26):
    """Loft the B blades + hub + spinner into one STL (CadQuery/OCC)."""
    import cadquery as cq

    R = design["D"] / 2.0
    r_hub = C.D_HUB / 2.0
    B = design["B"]
    om = 0.0
    beta_tip = math.radians(design["btip"])
    beta_root = math.radians(design["btip"] + ROOT_TWIST_ADD)
    rn = np.linspace(0.0, 1.0, n_sec)
    rr = r_hub + (R - r_hub) * (0.35 * rn + 0.65 * rn ** 1.6)   # denser at the tip
    wires = []
    for r in rr:
        t = (r - r_hub) / (R - r_hub)
        chord = design["ctip"] * R * C.chord_schedule(t)
        beta = beta_root + (beta_tip - beta_root) * t ** 0.72
        th = 0.055 + 0.075 * (1.0 - t) ** 1.2
        pts = []
        for xc in np.linspace(1.0, 0.0, n_pt // 2):
            yc = C.camber_line(xc, CAMBER_M, 0.4)[0] if False else C.camber_line(xc)[0]
            yt = C.naca_thickness(xc, th)
            pts.append((xc - 0.30, yc + yt))        # leading edge at x=+0.70c
        for xc in np.linspace(0.0, 1.0, n_pt // 2):
            yc = C.camber_line(xc)[0]
            yt = C.naca_thickness(xc, th)
            pts.append((xc - 0.30, yc - yt))
        wire_pts = []
        for (cx, cy) in pts:
            c_mm = cx * chord
            t_mm = cy * chord
            # chord in the (tangential y, axial z) plane at pitch beta
            y = c_mm * math.cos(beta) - t_mm * math.sin(beta)
            z = c_mm * math.sin(beta) + t_mm * math.cos(beta)
            wire_pts.append(cq.Vector(r, y, z))
        wires.append(cq.Wire.makePolygon(wire_pts, close=True))
    blade = cq.Solid.makeLoft(wires, ruled=False)
    shape = blade
    for k in range(1, B):
        shape = shape.fuse(blade.rotate((0, 0, 0), (0, 0, 1), 360.0 * k / B))
    hub = cq.Workplane("XY").circle(r_hub).extrude(design.get("hub_len", 0.018))
    spinner = (cq.Workplane("XY").workplane(offset=design.get("hub_len", 0.018))
               .circle(r_hub).workplane(offset=0.016)
               .circle(0.0015).loft(combine=True))
    body = hub.union(spinner).union(cq.Workplane("XY").add(shape))
    bore = cq.Workplane("XY").circle(design.get("bore_r", 0.0025)).extrude(0.06)
    body = body.cut(bore)
    cq.exporters.export(body, path, tolerance=0.0002, angularTolerance=0.15)
    return body.val().Volume()


def design_report(design, sweep_rows):
    s = bemt.solve_rotor(design["D"], design["B"], design["rpm"], 0.0,
                         chord_tip_ratio=design["ctip"],
                         beta_tip_deg=design["btip"],
                         beta_root_deg=design["btip"] + ROOT_TWIST_ADD,
                         n=140)
    s2, table = write_geometry_table(design, os.path.join(EVID, "rotor_geometry.csv"))
    print("\nCHOSEN ROTOR")
    for k in ("D", "B", "rpm", "T", "P", "Q", "FM", "Va", "mdot", "tip_mach",
              "tip_speed", "cl_max", "alpha_root", "alpha_tip", "r_hub"):
        v = s[k]
        print(f"  {k:12s} {v:10.4f}" if isinstance(v, float) else f"  {k:12s} {v}")
    print(f"  {'disk load':12s} {s['T']/s['A_d']:10.1f} Pa")
    print(f"  {'P/A':12s} {s['P']/s['A_d']/1e3:10.2f} kW/m2")
    return s, table


def write_geometry_table(design, path):
    s = bemt.solve_rotor(design["D"], design["B"], design["rpm"], 0.0,
                         chord_tip_ratio=design["ctip"],
                         beta_tip_deg=design["btip"],
                         beta_root_deg=design["btip"] + ROOT_TWIST_ADD,
                         n=140, return_annuli=True)
    a = s["annuli"]
    R = design["D"] / 2.0
    rows = []
    for i in range(len(a["r"])):
        r = a["r"][i]
        rn = (r - s["r_hub"]) / (R - s["r_hub"])
        rows.append(dict(
            r_mm=r * 1000, rn=rn, chord_mm=a["chord"][i] * 1000,
            solidity=design["B"] * a["chord"][i] / (2 * math.pi * r),
            beta_deg=a["beta"][i], phi_deg=a["phi"][i], alpha_deg=a["beta"][i] - a["phi"][i],
            cl=a["cl"][i], cd=a["cd"][i], W_ms=math.hypot(a["vi"][i],
              math.pi * design["rpm"] / 30.0 * r * (1 - a["ap"][i])),
            mach=math.hypot(a["vi"][i], math.pi * design["rpm"] / 30.0 * r *
                            (1 - a["ap"][i])) / C.A_SOUND,
            vi_ms=a["vi"][i], dT_N=a["dT"][i],
            camber_mm=CAMBER_M * a["chord"][i] * 1000,
            thick_mm=0.06 * a["chord"][i] * 1000))
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        for r in rows:
            w.writerow({k: (round(v, 5) if isinstance(v, float) else v)
                        for k, v in r.items()})
    return s, rows


DESIGN = dict(D=C.D_EXPANDED, B=9, rpm=46000.0, ctip=0.56, btip=34.0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sweep", action="store_true")
    ap.add_argument("--design", action="store_true")
    ap.add_argument("--stl", action="store_true")
    ap.add_argument("--rpm", type=float, default=46000.0)
    a = ap.parse_args()
    os.makedirs(EVID, exist_ok=True)
    print(f"target: T/W {T_W_REQ:.2f} x {WEIGHT:.2f} N = {T_REQ:.2f} N at 2.00 kg\n")

    print("=== 37.3 mm fan (fits the duct as drawn) ===")
    sm = small_fan_case()
    for c in sm["cases"]:
        print(f"  rpm {c['rpm']:6.0f}: T {c['T']:5.2f} N  P {c['P']:6.0f} W  "
              f"FM {c['FM']:.3f}  tip Mach {c['tip_mach']:.3f}")
    print(f"  motor limit 5000 Kv x 4S x 0.90 -> {sm['rpm_max']:.0f} rpm, "
          f"tip {sm['tip_speed']:.1f} m/s")
    print(f"  ideal momentum ceiling at that tip speed (vi=0.40 U): "
          f"{sm['T_ideal_ceiling']:.2f} N  -> shortfall {T_REQ/sm['T_ideal_ceiling']:.2f}x\n")

    if a.sweep:
        print("=== 78.1 mm sweep at %.0f rpm ===" % a.rpm)
        rows = sweep(C.D_EXPANDED, a.rpm, n=100)
        json.dump(rows, open(os.path.join(EVID, "blade_sweep.json"), "w"), indent=1)
        best = best_meeting(rows, T_REQ)
        print("\nbest meeting target (stall-free):", best)
        top = max(rows, key=lambda r: r["T"])
        print("highest thrust in sweep: %.2f N at %.0f rpm, P %.0f W (B=%d c/R=%.2f btip=%.1f)"
              % (top["T"], top["rpm"], top["P"], top["B"], top["ctip"], top["btip"]))

    if a.design or a.stl:
        design = dict(DESIGN)
        design["rpm"] = a.rpm
        json.dump(design, open(os.path.join(EVID, "rotor_design.json"), "w"), indent=1)
        s, table = design_report(design, None)
        print(f"  {'FM_ogv':12s} {s['FM_ogv']:10.4f}")
        print(f"  {'P_eff W':12s} {s['P_eff']:10.1f}")
        print(f"  {'swirl frac':12s} {s['swirl_frac']:10.3f}")
        print(f"  {'T/mdot':12s} {s['T']/s['mdot']:10.2f} N.s/kg")
        print(f"  {'T/A_d':12s} {s['T']/s['A_d']:10.1f} Pa")
        print(f"  table rows: {len(table)} -> rotor_geometry.csv")
        if a.stl:
            path = os.path.join(EVID, "rotor.stl")
            vol = build_rotor_stl(design, path)
            m = vol * C.DENSITY_PLA
            print(f"  rotor.stl written, solid volume {vol*1e6:.1f} cm3, "
                  f"PLA mass {m*1000:.2f} g")
            json.dump(dict(volume_m3=vol, mass_kg=m), open(
                os.path.join(EVID, "rotor_mass.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
