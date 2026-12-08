"""Root mechanical check for the staged EDF blades: stress, and the joint's shape.

WHY THIS FILE EXISTS

`ITERATION_2_FIXLIST.md` A1/A3. The owner looked at the rotor and said the blades
"will rip off the hubs and explode". Twenty rounds of numeric checking had never
asked whether a part survives, so this module asks it from the geometry rather
than from an assumption.

WHAT IT FOUND, and it is not what I first guessed

I first estimated the root load as centrifugal TENSION on a 43 mm2 section and got
18.2 MPa against a 600 MPa allowable -- a 33x margin, which reads as "fine". That
estimate is wrong in an important way. On a pitched blade the centrifugal force
acts through the section's centre of mass, which does NOT lie on the radial line.
That offset produces a BENDING moment at the root, and the bending stress is an
order of magnitude larger than the tension:

    tension  14.8 MPa   (F = 654 N from the mesh mass)
    bending 188.6 MPa   (M = 2795 N.mm from the mesh moment about the root)

Overturning a 33x "margin" into 2.95x against CFRP quasi-iso. And that is still
only the AVERAGE: the joint as modelled is a blade surface meeting a cylinder
surface at a SHARP RE-ENTRANT CORNER, whose stress field is genuinely SINGULAR
(sigma ~ r^-lambda). A singular corner cannot be signed off at any mesh density,
which is why A1 must be a geometry change and not a mesh refinement.

WHAT IS MEASURED AND WHAT IS ASSUMED -- stated because this is a screening
calculation, not a certification

MEASURED from the STL: mass, centre of mass, and the centrifugal bending moment,
by signed-tetrahedron integration over the real twisted geometry. Measured blade
mass 1.0371 g and COM at (27.78, 1.185, 2.290) mm.

ASSUMED, and each could move the answer:
  * material density 1550 kg/m3 (CFRP). The mould receipt does NOT state a
    material or a layup anywhere -- a real gap, flagged as A5.
  * a rectangular root section, chord 21.9 x t 2.01 mm, giving Z = c*t^2/6. This
    is the weakest reasonable section; a real root platform would be stronger,
    which is exactly the fix A1 proposes.
  * allowables are handbook values, not measured coupons.
  * Kt uses the Inglis/Neuber form 1 + 2*sqrt(t/r) for a shoulder fillet. This is
    a bracketing estimate, NOT a design value; the real number needs the FEA in A3.

The hand model I wrote first OVER-predicted by 4.3x (2.13x on mass from assuming a
uniform chord, 2.0x on the offset from assuming a flat plate's offset is
c/2*sin(beta)). It is kept in the output as `hand_model_overprediction` because a
discarded wrong model is evidence about the method, and deleting it would hide how
easy this number is to get wrong.

Exit 0 if the checks pass, 1 if any fails, 2 if the geometry cannot be read.
"""
import json
import math
import os
import struct
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
GEOM = os.path.join(ROOT, "geometry")

RPM = 45500.0
OMEGA = 2.0 * math.pi * RPM / 60.0
RHO_CFRP = 1550.0          # ASSUMED: the mould receipt states no material
RHO_PACF = 1180.0          # comparison only
R_HUB = 0.013
R_TIP = 0.0438

# root section at the hub, from the design at stage 1 (chord 21.9 mm, t/c 0.092)
C_ROOT = 0.0219
T_ROOT = 0.092 * C_ROOT

# handbook allowables (NOT coupon data)
UTS_CFRP_UD = 1500.0e6
UTS_CFRP_WOVEN = 600.0e6
UTS_PACF = 60.0e6
UTS_PLA = 35.0e6
SF_REQUIRED = 1.5


def load_stl(path):
    with open(path, "rb") as fh:
        head = fh.read(84)
        n = struct.unpack("<I", head[80:84])[0]
        tris = []
        for _ in range(n):
            d = fh.read(50)
            if len(d) < 50:
                break
            tris.append([struct.unpack("<3f", d[12 + k * 12:24 + k * 12])
                         for k in range(3)])
    if not tris:
        raise ValueError("no facets read from %s" % path)
    return np.array(tris, dtype=float)


def mesh_properties(tris_mm, rho):
    """Volume, mass, COM and the centrifugal moment, from the mesh itself.

    Signed tetrahedra from the origin. The moment is integrated element by
    element as dM = rho*dV*omega^2*x*r_perp, which is the bending that the
    centrifugal field applies about the root -- the quantity that decides this
    part and the one a tension-only estimate misses entirely.
    """
    mm = 1e-3
    a = tris_mm[:, 0, :] * mm
    b = tris_mm[:, 1, :] * mm
    c = tris_mm[:, 2, :] * mm
    vol = np.einsum("ij,ij->i", a, np.cross(b, c)) / 6.0
    v_tot = float(vol.sum())
    if v_tot <= 0.0:
        raise ValueError("non-positive volume %.6e m3" % v_tot)
    cen = (a + b + c) / 4.0
    m = rho * vol
    m_tot = float(m.sum())
    com = (m[:, None] * cen).sum(0) / m_tot
    r_perp = np.hypot(cen[:, 1], cen[:, 2])
    M = float((m * OMEGA ** 2 * cen[:, 0] * r_perp).sum())
    return dict(volume_m3=v_tot, mass_kg=m_tot, com_m=com,
                M_root_Nm=M, r_perp_massavg_m=float((m * r_perp).sum() / m_tot))


def main():
    checks = []

    def check(name, ok, detail=""):
        checks.append((name, bool(ok)))
        print(("PASS " if ok else "FAIL ") + name + ("  " + detail if detail else ""))

    path = os.path.join(GEOM, "stage1_blade.stl")
    if not os.path.exists(path):
        print("REFUSING: %s not found" % path)
        return 2
    tris = load_stl(path)
    p = mesh_properties(tris, RHO_CFRP)

    F = p["mass_kg"] * OMEGA ** 2 * p["com_m"][0]
    A = C_ROOT * T_ROOT
    Z = C_ROOT * T_ROOT ** 2 / 6.0
    sig_t = F / A
    sig_b = p["M_root_Nm"] / Z
    sig_comb = sig_t + sig_b

    print("STAGE-1 BLADE ROOT, %0.0f rpm (omega %.1f rad/s)" % (RPM, OMEGA))
    print("  mesh volume   %.3f mm3" % (p["volume_m3"] * 1e9))
    print("  mass          %.4f g  (rho %.0f kg/m3 ASSUMED)" % (p["mass_kg"] * 1e3, RHO_CFRP))
    print("  COM           x %.2f  y %.2f  z %.2f mm"
          % tuple(p["com_m"] * 1e3))
    print("  root section  %.2f x %.2f mm -> A %.2f mm2, Z %.3f mm3"
          % (C_ROOT * 1e3, T_ROOT * 1e3, A * 1e6, Z * 1e9))
    print()
    print("  centrifugal force  F = %.1f N    -> tension  %.2f MPa" % (F, sig_t / 1e6))
    print("  centrifugal moment M = %.1f N.mm -> bending  %.2f MPa"
          % (p["M_root_Nm"] * 1e3, sig_b / 1e6))
    print("  COMBINED peak fibre            = %.2f MPa" % (sig_comb / 1e6))
    print()
    print("  bending is %.1fx the tension. A tension-only estimate is not a"
          % (sig_b / sig_t))
    print("  screening check for this part; it was the wrong question.")
    print()

    # --- checks ---------------------------------------------------------
    check("blade mesh is a closed positive-volume solid", p["volume_m3"] > 0,
          "%.3f mm3" % (p["volume_m3"] * 1e9))
    check("blade mass is plausible for the mould cavity",
          0.5e-3 < p["mass_kg"] < 3.0e-3,
          "%.4f g vs cavity 802.09 mm3 x 1550 = %.4f g"
          % (p["mass_kg"] * 1e3,
             (802.09e-9 * RHO_CFRP) * 1e3))
    check("bending dominates tension at the root, so it must be the design driver",
          sig_b > sig_t,
          "bending %.1f MPa vs tension %.1f MPa (%.1fx)"
          % (sig_b / 1e6, sig_t / 1e6, sig_b / sig_t))

    for name, uts in (("CFRP UD", UTS_CFRP_UD), ("CFRP woven", UTS_CFRP_WOVEN),
                      ("PA-CF", UTS_PACF), ("PLA", UTS_PLA)):
        ms = uts / sig_comb
        check("combined stress vs %s allowable with SF %.1f" % (name, SF_REQUIRED),
              ms >= SF_REQUIRED,
              "%.2fx %s" % (ms, "OK" if ms >= SF_REQUIRED else "BELOW SF"))

    # the fillet turns a singularity into a finite Kt; the part cannot be signed
    # off at any mesh without one
    print()
    print("  ROOT FILLET (Inglis/Neuber Kt = 1 + 2*sqrt(t/r), bracketing only):")
    print("  %-8s %-10s %-12s %s" % ("r_f mm", "Kt", "peak MPa", "vs CFRP woven"))
    fillet_ok = None
    for rf_mm in (0.3, 0.5, 1.0, 1.5, 2.0, 3.0):
        rf = rf_mm / 1000.0
        kt = 1.0 + 2.0 * math.sqrt(T_ROOT / rf)
        peak = sig_comb * kt
        ms = UTS_CFRP_WOVEN / peak
        print("  %-8.1f %-10.2f %-12.1f %.2fx %s"
              % (rf_mm, kt, peak / 1e6, ms, "OK" if ms >= SF_REQUIRED else "below"))
        if fillet_ok is None and ms >= SF_REQUIRED:
            fillet_ok = rf_mm
    print()
    check("a root fillet exists that brings the peak above SF",
          fillet_ok is not None,
          ("minimum %.1f mm fillet" % fillet_ok) if fillet_ok
          else "NO fillet radius in 0.3-3.0 mm clears SF -- redesign the joint")

    # --- the actual fix: thicken the ROOT SECTION, not the fillet ---------
    #
    # A fillet alone cannot do it (above). What works is a root platform that
    # increases the section thickness, because Z = c*t^2/6 is quadratic in t.
    # Solve for the thickness that clears SF at a manufacturable fillet.
    print()
    print("  THE FIX -- root section thickness required (Z = c*t^2/6):")
    print("  %-9s %-10s %-9s %-10s %-11s %s"
          % ("r_f mm", "Kt", "t req mm", "t/t0", "peak MPa", "woven SF"))
    plat = {}
    t0_mm = T_ROOT * 1e3
    c_mm = C_ROOT * 1e3
    for rf_mm in (1.0, 1.5, 2.0):
        kt = 1.0 + 2.0 * math.sqrt(t0_mm / rf_mm)
        need = None
        for i in range(10, 61):
            mult = i * 0.1
            t_mm = t0_mm * mult
            Z_mm3 = c_mm * t_mm * t_mm / 6.0
            peak = (p["M_root_Nm"] * 1e3 / Z_mm3 + F / (c_mm * t_mm)) * kt
            if UTS_CFRP_WOVEN / (peak * 1e6) >= SF_REQUIRED:
                need = (t_mm, mult, peak)
                break
        if need:
            print("  %-9.1f %-10.2f %-9.2f %-10.2f %-11.0f %.2fx"
                  % (rf_mm, kt, need[0], need[1], need[2],
                     UTS_CFRP_WOVEN / (need[2] * 1e6)))
            plat[rf_mm] = dict(t_req_mm=need[0], thickness_ratio=need[1],
                               peak_MPa=need[2])
        else:
            print("  %-9.1f %-10.2f  no t up to 6x clears SF" % (rf_mm, kt))
    check("a root platform thickness exists that clears SF at a 1.0 mm fillet",
          bool(plat),
          ("t >= %.2f mm (%.2fx the current %.2f mm) at r_f 1.0 mm"
           % (plat[1.0]["t_req_mm"], plat[1.0]["thickness_ratio"], t0_mm))
          if 1.0 in plat else "no platform thickness clears SF -- change material")

    out = dict(
        rpm=RPM, omega_rad_s=OMEGA,
        material=dict(rho_kg_m3=RHO_CFRP,
                      provenance="ASSUMED CFRP 1550; the mould receipt states no "
                                 "material or layup anywhere -- see A5"),
        geometry_file=os.path.basename(path),
        mesh=dict(volume_mm3=p["volume_m3"] * 1e9,
                  mass_g=p["mass_kg"] * 1e3,
                  com_mm=[float(v * 1e3) for v in p["com_m"]],
                  r_perp_massavg_mm=p["r_perp_massavg_m"] * 1e3),
        root_section=dict(chord_mm=C_ROOT * 1e3, thickness_mm=T_ROOT * 1e3,
                          area_mm2=A * 1e6, Z_mm3=Z * 1e9),
        loads=dict(F_N=F, M_root_Nm=p["M_root_Nm"]),
        stress_MPa=dict(tension=sig_t / 1e6, bending=sig_b / 1e6,
                        combined=sig_comb / 1e6,
                        bending_over_tension=sig_b / sig_t),
        margins=dict(cfrp_ud=UTS_CFRP_UD / sig_comb,
                     cfrp_woven=UTS_CFRP_WOVEN / sig_comb,
                     pacf=UTS_PACF / sig_comb, pla=UTS_PLA / sig_comb),
        min_fillet_mm_for_sf=fillet_ok,
        platform_option=plat,
        joint_as_modelled="blade surface meets the hub cylinder at a sharp "
                          "re-entrant corner: a SINGULAR stress field (sigma ~ "
                          "r^-lambda). No mesh can sign this off; A1 must change "
                          "the geometry, not refine the mesh.",
        hand_model_overprediction="my first hand model gave 617-963 MPa, 4.3x high: "
                                  "2.13x from assuming a uniform chord, 2.0x from "
                                  "assuming the flat-plate offset is c/2*sin(beta).",
        assumed=["rectangular weakest-case root section", "handbook allowables, "
                 "not coupons", "Inglis/Neuber Kt as a bracket, not a design value"],
        not_done="FEA (A3 proper): the converged fillet stress, blade modes and the "
                 "Campbell diagram are still outstanding",
    )
    with open(os.path.join(HERE, "blade_root_stress.json"), "w") as fh:
        json.dump(out, fh, indent=1)
    print("wrote blade_root_stress.json")

    fails = [n for n, ok in checks if not ok]
    print()
    print("%d checks, %d failed" % (len(checks), len(fails)))
    if fails:
        print("VERDICT: FAIL")
        for n in fails:
            print("  - " + n)
        return 1
    print("VERDICT: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())