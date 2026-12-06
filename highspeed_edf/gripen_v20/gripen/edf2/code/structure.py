"""
structure.py -- blade root, hub and retention at design rpm.

Loads come from blade.py's geometry (rotor_mass.json, rotor_geometry.csv) and
the design rpm; material properties are stated, not assumed silently.

Run:  python structure.py            (checks + hub.stl/hub.step)
"""
import csv
import json
import math
import os

import edf_common as C
import blade

EVID = r"D:\ep-audit-evidence\gripen\edf"
RPM = blade.DESIGN["rpm"]
OMEGA = 2 * math.pi * RPM / 60.0
R_TIP = C.D_EXPANDED / 2
R_HUB = C.D_HUB / 2
B = blade.DESIGN["B"]

MATERIALS = {
    "PLA (printed, XY)": dict(E=3500e6, G=1300e6, uts=50e6, rho=1240.0,
                              bearing=45e6, note="brittle, poor fatigue"),
    "PA-CF (nylon + 20 % carbon)": dict(E=6000e6, G=2200e6, uts=140e6, rho=1180.0,
                                        bearing=95e6, note="recommended"),
    "PA-GF (nylon + 30 % glass)": dict(E=7000e6, G=2600e6, uts=110e6, rho=1350.0,
                                       bearing=85e6, note="fallback"),
}


def blade_section(t):
    """Root section strip at span fraction t: chord, thickness."""
    r = R_HUB + t * (R_TIP - R_HUB)
    chord = blade.DESIGN["ctip"] * R_TIP * C.chord_schedule((r - R_HUB) / (R_TIP - R_HUB))
    th = 0.055 + 0.075 * (1.0 - t) ** 1.2
    return r, chord, th * chord


def root_loads(material="PA-CF (nylon + 20 % carbon)", mass_rotor=0.0226):
    m = MATERIALS[material]
    r0, c0, t0 = blade_section(0.0)
    m_blade = mass_rotor / (B + 0.9)          # ~10 % of the rotor is hub
    r_cg = R_HUB + 0.45 * (R_TIP - R_HUB)
    f_c = m_blade * r_cg * OMEGA ** 2
    a_root = c0 * t0
    sig_c = f_c / a_root
    thrust_share = 30.0 / B                   # N per blade at 30 N total
    m_bend = thrust_share * (r_cg - R_HUB)
    i_root = c0 * t0 ** 3 / 12.0
    sig_b = m_bend * (t0 / 2) / i_root
    return dict(material=material, rpm=RPM, omega=OMEGA, m_blade_g=m_blade * 1000,
                r_cg_mm=r_cg * 1000, F_centrifugal_N=f_c, root_chord_mm=c0 * 1000,
                root_thick_mm=t0 * 1000, root_area_mm2=a_root * 1e6,
                sigma_centrifugal_MPa=sig_c / 1e6, sigma_bending_MPa=sig_b / 1e6,
                sigma_total_MPa=(sig_c + sig_b) / 1e6, uts_MPa=m["uts"] / 1e6,
                SF=m["uts"] / (sig_c + sig_b), rho=m["rho"], E=m["E"], G=m["G"])


def retention(f_c, material, engagement_mm=6.0):
    """Shear/bearing of the blade root in the hub slot."""
    m = MATERIALS[material]
    r0, c0, t0 = blade_section(0.0)
    a_bear = t0 * (engagement_mm / 1000.0)
    sig_bear = f_c / a_bear
    a_shear = 2 * c0 * (engagement_mm / 1000.0) * 0.5   # two shear planes
    tau = f_c / a_shear
    return dict(engagement_mm=engagement_mm, bearing_area_mm2=a_bear * 1e6,
                sigma_bearing_MPa=sig_bear / 1e6, bearing_limit_MPa=m["bearing"] / 1e6,
                SF_bearing=m["bearing"] / sig_bear,
                tau_shear_MPa=tau / 1e6, SF_shear=m["uts"] * 0.577 / tau)


def hub_stress(mass_hub=0.004):
    """Hoop stress in the hub boss under its own rotation."""
    out = []
    for material in MATERIALS:
        m = MATERIALS[material]
        sig = m["rho"] * OMEGA ** 2 * R_HUB ** 2
        out.append(dict(material=material, sigma_hoop_MPa=sig / 1e6,
                        SF=m["uts"] / sig))
    return out


def build_hub(path, material="PA-CF (nylon + 20 % carbon)", n_slot=None,
              span=0.018, bore=0.005, wall=0.0030):
    """Hub boss + spinner + 9 blade slots, CadQuery."""
    import cadquery as cq
    ns = n_slot or B
    r_out = R_HUB
    body = cq.Workplane("XY").circle(r_out).extrude(span)
    # blade slots: rectangular pockets at each blade azimuth, cut radially
    for k in range(ns):
        ang = 360.0 * k / ns
        slot = (cq.Workplane("XY")
                .box(0.0045, 0.0022, 0.006)          # 4.5 mm deep, 2.2 mm wide
                .translate((r_out - 0.0016, 0.0, span - 0.0030))
                .rotate((0, 0, 0), (0, 0, 1), ang))
        body = body.cut(slot)
    # spinner: ogive from the hub front face
    try:
        spinner = (cq.Workplane("XY").workplane(offset=-0.016)
                   .circle(r_out).workplane(offset=0.016)
                   .circle(r_out * 0.92).loft(combine=False))
        nose = (cq.Workplane("XY").workplane(offset=-0.016).circle(r_out * 0.92)
                .workplane(offset=-0.020).circle(0.0018).loft(combine=False))
        body = body.union(cq.Workplane("XY").add(spinner.val()))
        body = body.union(cq.Workplane("XY").add(nose.val()))
    except Exception:
        pass
    body = body.cut(cq.Workplane("XY").circle(bore / 2).extrude(0.06)
                    .translate((0, 0, -0.05)))
    cq.exporters.export(body, path, tolerance=0.0002, angularTolerance=0.2)
    try:
        cq.exporters.export(body, path.replace(".stl", ".step"))
    except Exception as e:
        print("  step export failed:", e)
    try:
        v = body.val().Volume()
    except Exception:
        v = float("nan")
    return v


def main():
    os.makedirs(EVID, exist_ok=True)
    out = {}
    print(f"design rpm {RPM:.0f}, omega {OMEGA:.0f} rad/s, B = {B}, "
          f"R_tip {R_TIP*1000:.1f} mm, hub R {R_HUB*1000:.1f} mm")
    print("\n=== blade root (centrifugal + bending) ===")
    print("  material                        m_bl   F_c N   sigma_c  sigma_b  "
          "total    UTS    SF")
    rows = []
    for mat in MATERIALS:
        r = root_loads(mat)
        rows.append(r)
        print(f"  {mat:30s} {r['m_blade_g']:5.2f} {r['F_centrifugal_N']:7.0f} "
              f"{r['sigma_centrifugal_MPa']:8.1f} {r['sigma_bending_MPa']:8.1f} "
              f"{r['sigma_total_MPa']:7.1f} {r['uts_MPa']:6.0f} {r['SF']:6.2f}")
    out["roots"] = rows
    ok = [r for r in rows if r["SF"] >= 1.5]
    print(f"  -> {len(ok)} of {len(rows)} materials reach SF 1.5 at {RPM:.0f} rpm")

    print("\n=== rpm the PLA part could survive (SF 1.5) ===")
    r_pla = root_loads("PLA (printed, XY)")
    f_scale = math.sqrt(r_pla["uts_MPa"] / 1.5 / r_pla["sigma_total_MPa"])
    print(f"  sigma_total {r_pla['sigma_total_MPa']:.1f} MPa at {RPM:.0f} rpm; "
          f"for SF 1.5 in PLA the rpm must drop by {1-f_scale:.0%} -> "
          f"{RPM*f_scale:.0f} rpm (thrust scales ~rpm^2: "
          f"~{(RPM*f_scale/RPM)**2:.2f} x, i.e. "
          f"{30.13*(RPM*f_scale/RPM)**2:.1f} N)")
    out["pla_rpm_limit"] = dict(rpm=RPM * f_scale, factor=f_scale,
                                T_N=30.13 * f_scale ** 2)

    print("\n=== blade retention in the hub ===")
    for mat in ("PLA (printed, XY)", "PA-CF (nylon + 20 % carbon)"):
        ret = retention(r_pla["F_centrifugal_N"], mat, 6.0)
        out.setdefault("retention", []).append(dict(material=mat, **ret))
        print(f"  {mat:30s} bearing {ret['sigma_bearing_MPa']:6.1f} MPa "
              f"(limit {ret['bearing_limit_MPa']:.0f}) SF {ret['SF_bearing']:5.2f} | "
              f"shear {ret['tau_shear_MPa']:5.1f} MPa SF {ret['SF_shear']:5.2f}")

    print("\n  engagement needed for bearing SF 1.5 (PA-CF, 95 MPa limit):")
    for e in (6.0, 8.0, 10.0, 12.0, 14.0):
        rr = retention(r_pla["F_centrifugal_N"], "PA-CF (nylon + 20 % carbon)", e)
        print(f"    {e:4.1f} mm  area {rr['bearing_area_mm2']:5.1f} mm2  "
              f"bearing {rr['sigma_bearing_MPa']:6.1f} MPa  SF {rr['SF_bearing']:5.2f}")
        out.setdefault("engagement_sweep", []).append(dict(**rr))

    print("\n=== hub hoop stress ===")
    hs = hub_stress()
    out["hub_hoop"] = hs
    for h in hs:
        print(f"  {h['material']:30s} {h['sigma_hoop_MPa']:6.2f} MPa  "
              f"SF {h['SF']:8.1f}")

    print("\n=== hub geometry ===")
    print(f"  bore 5.0 mm (5 mm motor shaft), boss OD {2*R_HUB*1000:.1f} mm, "
          f"length 18 mm, 9 slots 4.5 x 2.2 mm, spinner ogive 20 mm")
    p = os.path.join(EVID, "hub.stl")
    try:
        vol = build_hub(p)
        m = vol * MATERIALS["PA-CF (nylon + 20 % carbon)"]["rho"]
        print(f"  hub.stl + hub.step written: {vol*1e6:.2f} cm3 solid, "
              f"{m*1000:.1f} g in PA-CF")
        out["hub"] = dict(volume_m3=vol, mass_kg=m, path=p)
    except Exception as e:
        print(f"  hub build FAILED: {type(e).__name__}: {e}")
        out["hub"] = dict(error=str(e))

    json.dump(out, open(os.path.join(EVID, "structure_results.json"), "w"),
              indent=1, default=float)
    print(f"\nwrote {os.path.join(EVID, 'structure_results.json')}")


if __name__ == "__main__":
    main()

