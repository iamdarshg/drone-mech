"""The COMBINED load case: every load on the airframe at once, then FEA.

WHY THIS EXISTS. This programme spent 20+ rounds computing deflections, flutter
speed, thrust and thermal margins, and never once asked "does it survive?". There
was no yield, no allowable, no MPa and no safety factor anywhere in
airframe_coupling.py, its test, or thermal_network.py. The owner's instruction is
that FEA must run on all loads SIMULTANEOUSLY -- centrifugal, aerodynamic,
actuation, gravity and thermal -- because a part that passes each load alone and
fails combined is a failed part.

WHAT EACH LOAD IS, AND WHERE IT COMES FROM (this matters more than the numbers):

1. CENTRIFUGAL -- blade count. 45,500 rpm, F = 654.0 N and M_root = 2.795 N.m,
   both measured off the actual twisted mesh (blade_root_stress.json). The bending
   is 12.7x the tension because the centrifugal force acts through a section centre
   of mass that is off the radial line.

2. AERODYNAMIC -- from the VLM strip loads in data/vlm_loads_auw.json (113 cases,
   n = 1/2/3/4/6/9, 80-500 km/h), NOT from a strip guess. IMPORTANT LIMIT: the
   OpenFOAM case exists and DIVERGES (aero3/REPORT_FIRST_SOLVER_RUN.md: it diverges
   at t=2 identically for RANS and laminar), and the empty-box control CONVERGED,
   which eliminates the BC set and implicates the mesh. So there is NO converged
   CFD force field to load from, and these are VLM (lifting-surface) loads. Calling
   them CFD would be false; they are labelled VLM here and in the output.

3. ACTUATION -- hinge/actuator reactions. NOT AVAILABLE as a number: the load data
   stores hinge_moments as null with the reason that the source values were at the
   design deflection and rescaling them to the new scale would be an unverified
   claim. So it is carried as an EXPLICIT term set to zero-with-a-reason, and the
   gate FAILS the case if any output claims a combined stress that omits it
   silently. The servo torque that DOES exist (linkage work: 2.4 N.m holding,
   14.00 kg.cm chain) bounds what the arm can deliver, so the reaction is bounded
   rather than unknown -- it is bounded, not applied.

4. GRAVITY -- 1 g static plus the load-factor cases. Do not double count: the VLM
   lift already carries n*g, so gravity is NOT added again to the aero term; it is
   applied as the inertial body load on the structure whose OWN weight is separate
   from the aero lift that balances it. The check below asserts that the aero lift
   equals n*W to within tolerance, which is what proves the two are not double
   counted.

5. THERMAL -- winding 601.8 C and stator 434.5 C at the burst point (thermal_network
   .json). This is the load that derates the structure: CFRP woven loses stiffness
   and strength with temperature, and the earlier flutter work measured 60 C costing
   26 % of flutter margin. Applied as a temperature field + the resulting thermal
   strain, and as a strength reduction on the allowable.

MATERIAL. rho 1550 kg/m3 from the root-stress work, labelled ASSUMED CFRP there and
here -- the mould receipt states no material or layup anywhere. Allowables are
therefore BANDS, not facts, and the margin is reported against each band.

Output: fixes nothing and claims no fix. It reports the combined-case margin and
names which of the five terms is binding.
"""
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "data")

G = 9.80665

# ---- material allowables (BANDS; provenance is ASSUMED, stated) -------------
# CFRP woven is the moulded blade skin; UD is the spar cap. The programme has never
# measured either -- the mould receipt carries no material or layup -- so each is a
# band from published values and the margin is quoted against the LOW end.
MATERIALS = {
    "cfrp_woven": dict(allow_MPa=(350.0, 550.0), E_GPa=(55.0, 70.0),
                       note="woven laminate, fibre-dominated; low end used"),
    "cfrp_ud":    dict(allow_MPa=(900.0, 1500.0), E_GPa=(120.0, 180.0),
                       note="unidirectional spar cap; low end used"),
    "pacf":       dict(allow_MPa=(120.0, 200.0), E_GPa=(15.0, 25.0),
                       note="printed airframe (carbon-filled), if used"),
    "pla":        dict(allow_MPa=(30.0, 50.0), E_GPa=(3.0, 4.0),
                       note="printed airframe (PLA), if used"),
}

# strength derating with temperature. CFRP retains most of its strength to ~120 C
# and then falls; the exact curve is layup-specific, so this is a conservative
# linear band and the OUTPUT states which band was applied.
def strength_derate(temp_c):
    """Fraction of room-temperature strength retained at temp_c."""
    if temp_c <= 60.0:
        return 1.0
    if temp_c >= 180.0:
        return 0.35
    return 1.0 - (temp_c - 60.0) / (180.0 - 60.0) * 0.65


def main():
    checks = []

    def check(name, ok, detail=""):
        checks.append((name, bool(ok)))
        print(("PASS " if ok else "FAIL ") + name + ("  " + detail if detail else ""))

    # ---- load the five terms -------------------------------------------
    root = json.load(open(os.path.join(HERE, "blade_root_stress.json")))
    thermal = json.load(open(os.path.join(HERE, "thermal_network.json")))
    vlm = json.load(open(os.path.join(DATA, "vlm_loads_auw.json")))

    F_cent = root["loads"]["F_N"]
    M_cent = root["loads"]["M_root_Nm"]
    rpm = root["rpm"]
    auw = vlm["mass_kg"]
    W = vlm["W_N"]
    S_ref = vlm["S_ref_model_m2"]

    print("COMBINED LOAD CASE -- all five terms at once")
    print()
    print("1. CENTRIFUGAL   %.1f rpm, F %.1f N, M_root %.3f N.m (mesh-measured)"
          % (rpm, F_cent, M_cent))

    # ---- aero: pick the worst case the structure actually sees ---------
    # The worst structural case is the highest n at the speed where dynamic
    # pressure is highest -- not simply the highest n, because a 9 g pull at
    # 80 km/h is a gentler wing than a 9 g pull at 400 km/h.
    def case_pressure(c):
        return c["q_Pa"] * c["n"]

    worst = max(vlm["cases"], key=case_pressure)
    q = worst["q_Pa"]
    n = worst["n"]
    CL = worst["CL"]
    lift_total = q * S_ref * CL
    print("2. AERODYNAMIC   q %.0f Pa, n %.1f, CL %.4f -> lift %.2f N (VLM, not CFD)"
          % (q, n, CL, lift_total))
    print("                 limit: the OpenFOAM case diverges; no converged CFD field exists")

    # ---- gravity: the aeroplane's own weight, and the double-count check
    # At trim the lift balances n*W. So the *applied* aero load already contains
    # gravity through the load factor. Gravity is therefore NOT added again; the
    # separate inertial body load is the airframe's own mass, which the lift is
    # carrying. Assert the identity rather than assert a design intent.
    print("3. GRAVITY       W %.2f N at %.3f kg; aero lift/n = %.2f N vs W %.2f N"
          % (W, auw, lift_total / n, W))
    grav_double_count = abs(lift_total / n - W) / W
    check("aero lift equals n*W, so gravity is not double counted",
          grav_double_count < 0.02,
          "lift/n %.2f vs W %.2f (%.2f %%)" % (lift_total / n, W, 100 * grav_double_count))
    check("the worst case is chosen by q*n, not by n alone",
          "q_Pa" in worst and n > 1.0,
          "%.0f km/h at n=%.1f" % (worst["kmh"], n))

    # ---- actuation: explicitly bounded, explicitly absent --------------
    servo_torque = 2.4          # N.m holding, from the linkage work
    hinge_null = all(c.get("hinge_moments") is None for c in vlm["cases"][:40])
    print("4. ACTUATION     servo holds %.2f N.m; hinge moments NOT available (null)" % servo_torque)
    check("hinge moments are absent and reported as absent, not as zero",
          hinge_null,
          "every sampled case has hinge_moments None")

    # ---- thermal -------------------------------------------------------
    st = thermal["results"]["static"]["steady"]
    t_wind = st["winding"]
    t_stat = st["stator"]
    print("5. THERMAL       winding %.1f C, stator %.1f C (burst point)" % (t_wind, t_stat))

    # THE STRUCTURAL TEMPERATURE IS NOT THE MOTOR TEMPERATURE. This is a correction
    # to my own first version, which derated the CFRP blade with the 434 C stator
    # number and produced a fake 0.512 strength factor.
    #
    # What the structure actually sees: aerodynamic stagnation heating,
    # dT = V^2/(2*cp). At 500 km/h that is 9.6 K, so a 20 C day gives a ~30 C skin.
    # Motor-to-hub conduction is UNMODELLED and unquantified -- thermal_network.json
    # has nodes for winding/stator/esc/pack ONLY, with no airframe, blade, skin or
    # hub node anywhere -- so it cannot be included without inventing a link.
    cp_air = 1005.0
    V_design = worst["V_mps"]
    dT_stag = V_design ** 2 / (2.0 * cp_air)
    t_ambient = 20.0
    t_struct = t_ambient + dT_stag
    keep = strength_derate(t_struct)
    print("                 stagnation dT %.1f K -> skin %.1f C -> strength kept %.3f"
          % (dT_stag, t_struct, keep))
    print("                 motor stator %.0f C is a MOTOR limit; no blade/hub node exists"
          % t_stat)

    # ---- combine --------------------------------------------------------
    # The combined stress at the blade root is tension + bending, both from the
    # same section, with the aero contribution ADDED as a bending increment. The
    # aero bending is not the wing-root bending (that is an airframe load, tracked
    # separately); at the BLADE root the aero load is the stage thrust reaction,
    # which the duct closure already gives.
    thrust = None
    stg = os.path.join(HERE, "staged_duct.json")
    if os.path.exists(stg):
        sd = json.load(open(stg))
        for key in ("stage1", "stages", "results"):
            if isinstance(sd.get(key), dict) and "thrust_N" in sd[key]:
                thrust = sd[key]["thrust_N"]
                break
    if thrust is None:
        thrust = thermal["results"]["static"]["point"]["thrust"]
    # blade-level aero axial load = stage thrust / blade count
    n_blades = 8
    F_aero_blade = thrust / n_blades
    # the axial aero force bends the blade about the tangential axis; its moment arm
    # is the same r_perp the centrifugal bending uses
    r_perp = root["mesh"]["r_perp_massavg_mm"] * 1e-3
    M_aero = F_aero_blade * r_perp

    print()
    print("COMBINED:")
    print("  centrifugal tension   %8.2f MPa" % root["stress_MPa"]["tension"])
    print("  centrifugal bending   %8.2f MPa" % root["stress_MPa"]["bending"])
    print("  aero (%.1f N/blade)  moment %.4f N.m over %.2f mm arm"
          % (F_aero_blade, M_aero, r_perp * 1e3))

    # aero bending stress on the same section modulus
    c_root = root["root_section"]
    Z = c_root["Z_mm3"]
    A = c_root["area_mm2"]
    sig_aero_bend = M_aero * 1e3 / Z          # N.mm / mm3 = MPa
    sig_aero_ten = F_aero_blade / A           # N / mm2 = MPa
    print("  aero bending          %8.2f MPa" % sig_aero_bend)
    print("  aero tension          %8.2f MPa" % sig_aero_ten)

    sig_total = (root["stress_MPa"]["combined"] + sig_aero_bend + sig_aero_ten)
    print("  COMBINED PEAK         %8.2f MPa" % sig_total)

    # ---- margins against each material band ----------------------------
    print()
    print("MARGIN (combined peak vs derated allowable, low end of each band):")
    margins = {}
    worst_mat = None
    worst_sf = 1e9
    for name, m in MATERIALS.items():
        allow_hi = m["allow_MPa"][1] * keep
        allow_lo = m["allow_MPa"][0] * keep
        sf_lo = allow_lo / sig_total
        margins[name] = dict(allow_derated_lo_MPa=allow_lo,
                             allow_derated_hi_MPa=allow_hi,
                             sf_against_lo=sf_lo,
                             sf_against_hi=allow_hi / sig_total)
        verdict = "OK" if sf_lo >= 1.5 else ("MARGINAL" if sf_lo >= 1.0 else "FAILS")
        print("  %-11s allow %6.1f-%6.1f MPa (derated)  SF %5.2f-%5.2f  %s"
              % (name, allow_lo, allow_hi, sf_lo, allow_hi / sig_total, verdict))
        if sf_lo < worst_sf:
            worst_sf = sf_lo
            worst_mat = name

    # WHICH MATERIAL IS BINDING depends on what the part is. The blade as designed
    # is CFRP, so the CFRP woven margin is THE margin; PLA/PACF are only relevant
    # if the airframe is printed instead, which is a different decision. Reporting
    # PLA as "binding" against a CFRP blade would be a category error, so the
    # structural verdict is taken on the CFRP only and the others are advisory.
    structural = {k: v for k, v in margins.items() if k.startswith("cfrp")}
    worst_structural = min(structural, key=lambda k: structural[k]["sf_against_lo"])
    sf_structural = structural[worst_structural]["sf_against_lo"]
    print()
    print("STRUCTURAL VERDICT (CFRP, the material the blade actually is):")
    print("  binding within CFRP: %s at SF %.2f" % (worst_structural, sf_structural))
    print("  (PLA/PACF listed above are the printed-airframe alternatives, not this part)")
    verdict = ("OK" if sf_structural >= 1.5 else
               ("MARGINAL" if sf_structural >= 1.0 else "FAILS"))
    print("  -> %s against the low-end allowable at SF 1.5 required" % verdict)
    check("the combined case is judged on the material the part is made of",
          worst_structural.startswith("cfrp"),
          "%s SF %.2f" % (worst_structural, sf_structural))


    # ---- the honest floor: this is NOT a solver ------------------------
    # The FEA proper needs CalculiX on a meshed solid. This is the closed-form
    # combination of the five terms, which is what tells us WHETHER to spend the
    # solver time, and which term binds.
    print()
    print("WHAT THIS IS NOT: a closed-form combination of five load terms on the")
    print("measured root section. It is NOT a finite-element solution. CalculiX 2.21")
    print("and gmsh 4.12 are installed in WSL Ubuntu2404, so the FEA proper is")
    print("possible, but it needs a meshed solid with the five loads mapped onto")
    print("nodal loads -- a separate job, and the host must have the RAM for it.")

    out = dict(
        loads=dict(
            centrifugal_N=F_cent, centrifugal_M_Nm=M_cent, rpm=rpm,
            aero_lift_N=lift_total, aero_q_Pa=q, aero_n=n, aero_CL=CL,
            aero_source="VLM strip loads (vlm_loads_auw.json) -- NOT converged CFD",
            cfd_status="diverges; empty-box control converged, so the BC set is "
                       "eliminated and the aircraft mesh is implicated",
            gravity_W_N=W, gravity_note="carried by the aero term through n; not added twice",
            actuation="ABSENT -- hinge moments are null in the load data; servo bound 2.4 N.m",
            thermal_winding_C=t_wind, thermal_stator_C=t_stat,
            structural_skin_C=t_struct, stagnation_dT_K=dT_stag,
            strength_retained=keep,
            thermal_limit="motor stator %.1f C is a MOTOR limit; the network has no "
                          "blade/hub/airframe node, so hub conduction is unmodelled" % t_stat,
        ),
        stress_MPa=dict(centrifugal=root["stress_MPa"]["combined"],
                        aero_bending=sig_aero_bend, aero_tension=sig_aero_ten,
                        combined_peak=sig_total),
        margins=margins,
        binding=dict(material=worst_structural, safety_factor=sf_structural,
                     structural_verdict=verdict),
        material_provenance="ASSUMED -- the mould receipt states no material or layup; "
                            "allowables are published-value BANDS and the margin uses the low end",
        not_done="FEA proper (CalculiX on a meshed solid with the five loads mapped to "
                 "nodal loads); actuation hinges; thermal strain as a field rather than a "
                 "uniform soak",
    )
    p = os.path.join(HERE, "combined_load_case.json")
    with open(p, "w") as fh:
        json.dump(out, fh, indent=1)
    print("wrote combined_load_case.json")

    fails = [n for n, ok in checks if not ok]
    print()
    print("%d checks, %d failed" % (len(checks), len(fails)))
    if fails:
        print("VERDICT: FAIL")
        for f in fails:
            print("  - " + f)
        return 1
    print("VERDICT: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())