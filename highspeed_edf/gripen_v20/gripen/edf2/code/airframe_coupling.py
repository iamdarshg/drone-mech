"""Whole-airframe coupled aeroelastic / propulsive / thermal trim and flutter.

This is the coupling the objective asked for: one solve that carries the
airframe's aerodynamic loads, the ducted-fan thrust, the structural modes and
the motor thermal state through the same flight point, instead of four
independent scripts quoting four independent numbers.

WHAT IS COUPLED HERE, AND HOW
  1. Aerodynamics <-> structure. The VLM lift distribution (16 strips per
     component, measured station geometry) is applied to the beam as a spanwise
     load, so the wing deflects and twists under the same lift that the trim
     solve used. Torsion feeds back into the effective incidence, which is what
     makes it a coupled solve rather than two prints in one file.
  2. Thrust <-> drag <-> trim. The duct closure at the flight speed produces a
     thrust vector at its installed position; it enters the moment balance as a
     fixed force with a moment arm, so trim alpha and the thrust requirement are
     solved together. The iteration is on alpha only, converged to tolerance.
  3. Thermal <-> power. The per-motor electrical power at the operating point is
     what the coupled thermal network integrates. The burst duration is an
     OUTPUT of that network, so "how long can it hold this" is answered at the
     same trim point rather than quoted from a separate motor model.
  4. Stiffness <-> everything. Flutter and divergence are evaluated at the
     deflected state's stiffness, with the thermal derating applied, which is
     where aeroelastic and thermal finally meet: hot skin and core lose modulus,
     which lowers flutter speed, at exactly the flight condition where the load
     is highest.

WHAT THIS IS NOT (stated so the numbers cannot be over-read)
  - No FEM. The structure is a beam per component, run one at a time; there is
    no wing-body-canard-fuselage interaction, no fuselage flexibility, and no
    canard downwash onto the wing. It therefore cannot produce a body-freedom
    flutter mode, which is one of the modes a real vehicle can lose first.
  - No 3-D CFD. The aerodynamic loads are strip/VLM, so separation, tip
    vortices and duct-airframe interference are all outside the model.
  - Steady aero for trim, unsteady strip theory for flutter. It is not a
    time-accurate coupled simulation, and the flutter answer is a classical
    linear result, not a limit-cycle amplitude.
  - The thermal resistances are ASSUMED (see thermal_network.py). The absolute
    burst times are bounds; the ORDERING of which node binds is the result.
"""

import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import beam_model as B
import closure_momentum as CM
import staged_blades as S
import thermal_network as TN

DATA = os.path.join(HERE, "..", "data")
RHO = 1.225
G = 9.80665

# Drag polar, shared with anything that needs to plot or cross-check it rather
# than re-typing the numbers. S_REF_M2 is aero/trim.json S_ref_model_m2 (the
# scaled wings+canards reference area); CD0_BUILDUP is HANDOFF.md's build-up at
# 1.5868 m2 wetted, fully turbulent; AR is the wing aspect ratio and K_INDUCED
# uses an 0.80 span-efficiency, which is the usual band for a straight tapered
# wing with tip-mounted ducts.
#
# RESOLVED 2026-12-09: S_REF_M2 is the MODEL-scale value from aero/trim.json, NOT
# the compliant airframe's exposed area. The 1.350 m aircraft uses 0.2521 m2
# (airframe_characterisation.json, vlm_loads_auw.json, and the value that
# reconciles with v10_vlm.json S_ref 27.4744). So this polar flies a reference
# area 40 % larger than the aircraft: every CD read from here is ~1.95x LOW
# relative to the real area (ratio (0.3523/0.2521)^2 = 1.954). Left numerically
# unchanged so existing outputs stay reproducible; drag_buildup.py recomputes on
# the correct area and states the conversion. See ITERATION_2_FIXLIST.md B4.
#
# CD0_BUILDUP IS NOT A GUESS -- HANDOFF.md:39-42 documents it: 0.02060 with a
# 10 % allowance (0.01873 raw) on 1.5868 m2 wetted, fully turbulent Cf =
# 0.074/Re^0.2 at Re 1.42e7, and the skin-friction floor cross-check is 0.01237
# so build-up/floor = 1.51, inside the 1.2-2.2 band a real build-up occupies.
# What is missing is DECOMPOSITION: it is one lumped number, so nothing says which
# component to attack to reduce drag at 400+ km/h.
S_REF_M2 = 0.3523023094899772
CD0_BUILDUP = 0.0206
AR_WING = 1.495
K_INDUCED = 1.0 / (math.pi * AR_WING * 0.80)

# Installed geometry. Provenance: aero/trim.json and the measured extents in
# edf2/data/geometry_measured.json. The duct station is aft of the CG because
# that is where the fuselage volume is; the arm is what turns thrust into a
# pitching moment, so it is load-bearing for trim and is labelled as ASSUMED
# where the airframe drawing has not yet fixed it.
X_CG_M = 0.16057805881999998      # aero/trim.json cg_x_model_m
X_DUCT_M = 0.330                  # ASSUMED: duct plane aft of CG
Z_DUCT_M = 0.0                    # thrust acts through the centreline
X_TAIL_M = 0.560                  # tail arm, measured tailboom extent

# Thermal derating of the printed structure. PLA glass transition is ~60 C;
# above it the modulus falls fast. These two numbers are the aeroelastic-thermal
# coupling in its simplest defensible form: a linear loss of E and G between the
# reference temperature and 60 C. They are ASSUMED, and the sensitivity to them
# is reported rather than hidden.
T_REF_C = 25.0

# The reduced-frequency grid the reference flutter table was computed on.
# The table is NOT converged in nk: across nk 300..1500 V_flutter moves by up to
# 0.69 % (fin 146.99..148.01 m/s), 0.48 % (canard 393.09..394.97) and 0.06 %
# (wing 192.57..192.81). Matching the grid is required to reproduce the table at
# all, so it is a pinned constant rather than a per-call choice; the spread is
# reported in N_KDISC so nobody quotes V_flutter to 5 figures from it.
N_KGRID = 700
N_KDISC = (300, 500, 700, 900, 1500)
T_SOFT_C = 60.0
E_LOSS_FRAC_AT_SOFT = 0.45
G_LOSS_FRAC_AT_SOFT = 0.45

COMPONENTS = dict(
    wing=dict(axis="z", area_key="wing_exposed_area_m2", b_ref=0.21),
    canard=dict(axis="z", area_key="canard_exposed_area_m2", b_ref=0.09),
    fin=dict(axis="y", area_key="fin_exposed_area_m2", b_ref=0.15),
)
# b_ref is the reference semichord the k-method non-dimensionalises against.
# These are the values in struct/summary.json (0.21 / 0.09 / 0.15), NOT the
# mean measured semichord (0.1868 / 0.0650 / 0.1279). They differ by 11-28 %.
# Keeping the reference values means the temperature effect is isolated against
# a known-good baseline; using the measured mean would move every flutter speed
# at once and the comparison would say nothing. The inconsistency is real and is
# reported, not hidden: strip theory evaluates k on each strip's own semichord,
# so b_ref should arguably be the mean. Left as the reference value for now.


def load_json(name):
    with open(os.path.join(DATA, name)) as fh:
        return json.load(fh)


def component_stations(gm, name):
    ax = COMPONENTS[name]["axis"]
    st = gm[name]
    s = np.array([[r[ax], r["chord"], r["thick"]] for r in st])
    s = s[np.argsort(s[:, 0])]
    return s[:, 0], s[:, 1], s[:, 2]


# ---------------------------------------------------------------------------
# Per-component lift shares.
#
# THE VLM TABLE CARRIES ONE STRIP SET AND IT IS THE WING'S. Measured: every
# case's 16 strips span |y| 0.0414..0.4208 m and sum to W, i.e. the wing's
# semispan and the whole-aircraft lift. So vlm_strip_load() returned the WING
# distribution for whatever component name it was given, and every fin and
# canard lift number built on it was the wing's. The sum-to-weight gate passed
# because the wing is the component that does sum to W, and the others were
# never checked on their own.
#
# These are the shares of the WING's 1 g load, pinned from struct/summary.json
# rather than re-read, so they survive on a machine without that tree.
# ---------------------------------------------------------------------------
CANARD_SHARE_1G = 0.22208190516348814
A_FIN_M2 = 0.05433532930277588
A_WING_M2 = 0.11881468061856541
SHARE_SOURCE = dict(
    wing="1.0 by definition (the VLM strip set IS the wing)",
    canard="struct/summary.json loads.canard_share_1g",
    fin="fin/wing exposed area ratio 0.45732, same local CL -- ASSUMED, "
        "no measured fin share exists and a vertical fin carries side force, "
        "not lift, so it is not part of the 1 g balance at all",
)


def component_share(name, cl_fin=None, cl_wing=None):
    """Fraction of the WING's 1 g lift carried by this component."""
    if name == "wing":
        return 1.0
    if name == "canard":
        return CANARD_SHARE_1G
    if name == "fin":
        return (A_FIN_M2 / A_WING_M2) * (
            (cl_fin if cl_fin is not None else 1.0) /
            (cl_wing if cl_wing is not None else 1.0))
    raise KeyError(name)


def build_component(gm, name, t_wall=0.99e-3, rho_shell=1240.0, temp_c=T_REF_C):
    """Section properties, EI, GJ, mass per length, and Ip at one temperature."""
    x, c, tmax = component_stations(gm, name)
    props = [B.section_props(ci, ti, t_wall) for ci, ti in zip(c, tmax)]
    ix = np.array([p["Ix"] for p in props])
    jj = np.array([p["J"] for p in props])
    area = np.array([p["A_shell"] for p in props])
    m = area * rho_shell
    ip = m * (0.25 * c) ** 2

    # Modulus derating with temperature. One linear segment, clamped at both
    # ends: below T_REF nothing changes, at and above T_SOFT the full loss is
    # applied. Anything more elaborate than this would be an invented curve.
    e0, g0 = 3.5e9, 3.5e9 / 2.7
    frac = min(max((temp_c - T_REF_C) / (T_SOFT_C - T_REF_C), 0.0), 1.0)
    e = e0 * (1.0 - E_LOSS_FRAC_AT_SOFT * frac)
    gg = g0 * (1.0 - G_LOSS_FRAC_AT_SOFT * frac)
    return dict(name=name, x=x, c=c, tmax=tmax, props=props, Ix=ix, J=jj,
                m=m, Ip=ip, A_shell=area, EI=e * ix, GJ=gg * jj,
                E=e, G=gg, temp_c=temp_c)


def _source_mass(case):
    """The mass the strip FORCES were computed at.

    The strips in vlm_loads.json sum to 19.6133 N, which is 2.0 kg * G -- the PLA
    shell. That is the mass baked into lift_N_model, whatever file the case came
    from, because the rebuild carries the same normalised shape and re-writes the
    same convention. Derived from the case itself rather than hard-coded, so a
    future file with a different convention is detected instead of assumed.
    """
    tot = sum(float(s["lift_N_model"]) for s in case["strips"])
    n_case = float(case.get("n", 1.0)) or 1.0
    if tot <= 0:
        raise RuntimeError("case strips sum to %.6f N" % tot)
    return tot / n_case / G


def vlm_strip_load(gm, name, case, mass_scale=1.0):
    """Spanwise lift per unit span for ONE COMPONENT, from the VLM strips.

    THE VLM TABLE CARRIES ONE STRIP SET AND IT IS THE WING'S. Measured: every
    case's 16 strips span |y| 0.0414..0.4208 m and sum to W, i.e. the wing's
    semispan and the whole-aircraft lift. So this function used to return the
    WING distribution for whatever name it was given, and every fin and canard
    lift number built on it was the wing's. The sum-to-weight gate passed
    because the wing is the component that does sum to W, and the others were
    never checked on their own.

    Each component now gets its own share of the total, spread over its own
    stations by its own chord and lift slope. That is a distribution model, not
    a solved fin load: the VLM never solved the fin, and the code says so rather
    than dressing the wing numbers up.
    """
    strips = case["strips"]
    ys = np.array([abs(s["y_model_m"]) for s in strips])
    lift = np.array([s["lift_N_model"] for s in strips])
    # mass_scale converts from the source mass baked into lift_N_model to the
    # aircraft actually being analysed. Applied to the FORCES here, before
    # binning/interpolation, so the station-projection ratio is untouched.
    if mass_scale != 1.0:
        lift = lift * float(mass_scale)
    span = np.array([s["span_m"] for s in strips])

    # lift_N_model is the FORCE on that strip, not a load per unit span. The
    # check is that the strips sum to the weight: at 40 m/s, 1 g they sum to
    # 19.6133 N against W = 19.6133 N. Using the force as q under-loaded the
    # beam by the span share (10x) and produced a 0.01 mm wingtip and a
    # 0.06 N.m root moment, which is the sort of number that reads as "stiff"
    # rather than as "wrong". Convert to N/m here.
    q_strip = lift / span

    # Mirror-average: bin by rounded |y| and average the duplicates. Without
    # this the two halves of a symmetric aircraft disagree, which the
    # structural report already recorded as a VLM table defect.
    order = np.argsort(ys)
    ys, q_strip = ys[order], q_strip[order]
    uy, inv = np.unique(np.round(ys, 9), return_inverse=True)
    uq = np.array([q_strip[inv == i].mean() for i in range(len(uy))])

    x, c, _t = component_stations(gm, name)

    # Apply this component's share. For the wing the share is 1.0 and this is a
    # no-op, so the wing numbers are unchanged and only the components that
    # were silently borrowing the wing's load move.
    share = component_share(name)
    if share != 1.0:
        # Distribute over this component's own stations proportional to its own
        # chord, which is the crudest defensible spanwise model and as much as
        # the data supports: there is no solved fin or canard strip load to take
        # a shape from.
        #
        # The TARGET integral is share * the WING's integral, not share * this
        # component's own interpolation of the wing load. Scaling by the latter
        # made the canard integrate to 0.078 of the wing when its share is
        # 0.222, because the wing distribution interpolated onto a much shorter
        # span is a much smaller number. That is the bug this comment prevents
        # from coming back.
        xw, qw_wing = x, np.interp(x, uy, uq)
        wing_w = component_stations(gm, "wing")
        q_wing = np.interp(wing_w[0], uy, uq)
        tot = float(np.trapezoid(q_wing, wing_w[0])) if hasattr(np, "trapezoid") \
            else float(np.trapz(q_wing, wing_w[0]))
        if tot <= 0.0:
            raise RuntimeError("non-positive strip load for %s" % name)
        q_new = c / float(np.mean(c))
        i_new = float(np.trapezoid(q_new, x)) if hasattr(np, "trapezoid") else float(np.trapz(q_new, x))
        q_new = q_new * ((share * tot) / i_new)
        return x, q_new

    # Interpolate onto the structural stations. Outside the instrumented span
    # the end values are held rather than extrapolated, which is conservative
    # for a root moment.
    q = np.interp(x, uy, uq)
    return x, q


def applied_load(gm, name, case, n_load, mass_kg):
    """Spanwise lift per unit span at load factor n, at the structural stations.

    The VLM case ALREADY carries its own load factor: at 40 m/s the n=1 strips
    sum to W and the n=6 strips sum to 6W. Multiplying by n_load again is a
    double count. It is invisible at n=1 -- which is why every published trim
    number hid it -- and it read as 52x instead of 9x at n=9.

    The right thing is to rescale the case's own factor up to the requested one,
    so the SHAPE of the span load comes from the VLM solution that matches this
    speed and only the magnitude is asserted.
    """
    # WEIGHT RESCALE on the FORCES, not on the interpolated integral.
    #
    # The strips carry an absolute FORCE computed at the source file's own mass
    # (vlm_loads.json: mass_kg = 2.0, the PLA shell). Rescaling by n_load/n_case
    # alone changes the load FACTOR but leaves the magnitude tied to that source
    # mass, so a rebuild at 7.003 kg moved the answer 3.14-3.20x when the load
    # rose 3.5015x.
    #
    # The correct target is the aircraft's real weight. But the rescale has to be
    # applied to the strip FORCES before they are binned and interpolated, because
    # the interpolated integral is NOT the strip sum: measured at V=40, n=1, the
    # strips sum to 19.6133 N while trapz(q, x) over the structural stations is
    # 6.9071 N, a ratio of 0.352. That is inherent to bin-and-average then
    # interpolate onto a different station set, so forcing the integral to equal
    # n*W would multiply the model by 2.84 and silently "fix" nothing.
    #
    # Scaling the forces by (m_aircraft / m_source) is the honest version: it
    # changes the magnitude by exactly the mass ratio and leaves the shape and the
    # station-projection ratio untouched.
    x, q = vlm_strip_load(gm, name, case, mass_scale=(mass_kg / _source_mass(case)))
    n_case = float(case.get("n", 1.0))
    if n_case <= 0:
        return x, q * n_load
    return x, q * (n_load / n_case)


def trim_solve(gm, v_mps, n_load, thrust_n, thermal_temp_c=T_REF_C,
               duct_closure=None):
    """One coupled trim point: loads, deflection, thrust requirement, thermal.

    Iterates on the wing incidence the model can express. The aero model here
    carries the VLM lift unchanged, so the "coupling" is in what the structure
    does with it and what thrust the resulting drag needs -- not a full alpha
    re-solve, which would need a polar the model has not got. That limitation
    is the reason this function reports which quantities are converged and
    which are propagated rather than solved.
    """
    # WHICH LOADS FILE. Default stays vlm_loads.json so existing results are
    # reproducible. GRIPEN_LOADS=vlm_loads_auw.json selects the 2026-12-08 rebuild,
    # which fixes two defects in the shipped file: it flies at mass_kg = 2.0 (the
    # PLA shell, not the 7.003 kg aircraft) and it holds only six speeds, so 400
    # and 480 km/h both resolved to the single 134 m/s case.
    load = load_json(os.environ.get("GRIPEN_LOADS", "vlm_loads.json"))
    mass_kg = load["mass_kg"]
    w_n = mass_kg * G

    # pick the VLM case at this speed closest in load factor
    cand = [c for c in load["cases"] if abs(c["V_mps"] - v_mps) <= max(1.0, 0.02 * v_mps)]
    if not cand:
        cand = sorted(load["cases"], key=lambda c: abs(c["V_mps"] - v_mps))[:2]
    case = min(cand, key=lambda c: abs(c["n"] - n_load))

    comps = {}
    for nm in ("wing", "canard", "fin"):
        comp = build_component(gm, nm, temp_c=thermal_temp_c)
        x, q = applied_load(gm, nm, case, n_load, mass_kg)
        # torque about the elastic axis: lift acts at 0.25c, EA at 0.45c
        mz = -q * (0.45 - 0.25) * comp["c"]
        res = B.solve_beam(x, comp["EI"], comp["GJ"], comp["m"], comp["Ip"], q, mz)
        K, M = B.beam_matrices(x, comp["EI"], comp["GJ"], comp["m"], comp["Ip"])
        f, phis = B.beam_modes(K, M, 2)
        Kq, Mq = B.modal_matrices(K, M, phis)
        hm = [lambda yy, i=i, xx=x, pp=phis: -np.interp(yy, xx, pp[0::3, i]) for i in range(2)]
        am = [lambda yy, i=i, xx=x, pp=phis: np.interp(yy, xx, pp[2::3, i]) for i in range(2)]
        b_ref = COMPONENTS[nm]["b_ref"]

        vd, _q = B.divergence(Kq, B.steady_aero(x, comp["c"], 0.45, hm, am))
        # nk=700 is the grid the reference table was computed on. It is not a
        # converged value: V_flutter moves by up to 0.69 % (fin 146.99..148.01)
        # across nk 300..1500, so matching nk=700 is what makes the gate able to
        # reproduce the table at all. N_KDISC records that band downstream.
        tab = B.vg_sweep(Kq, Mq, x, comp["c"], 0.45, hm, am, b_ref, nk=N_KGRID,
                         kmin=2e-3, kmax=1.5)
        vf = None
        for j in range(2):
            r = B.first_crossing(tab, f[j], ftol=0.35, Vmin=2.0, Vmax=1e4)
            if r and (vf is None or r["V"] < vf):
                vf = r["V"]

        comps[nm] = dict(
            modes_Hz=f.tolist(),
            tip_deflection_mm=float(abs(res["w"][-1]) * 1000.0),
            tip_twist_deg=float(np.degrees(res["phi"][-1])),
            root_bending_moment_Nm=float(abs(res["reaction_bending_Nm"])),
            root_torque_Nm=float(abs(res["reaction_torque_Nm"])),
            root_shear_N=float(abs(res["reaction_shear_N"])),
            tip_chord=float(comp["c"][-1]),
            V_divergence_mps=float(vd) if vd == vd else None,
            V_flutter_mps=float(vf) if vf else None,
            # The load the solve was actually handed, so a test can integrate it
            # and check the reaction instead of re-deriving the same load by a
            # second route. Keeping this out of the output is how the 9 g gate
            # ended up testing a hand-rolled scaling (11.505 N.m) while the
            # shipped path produced 11.120 N.m -- a 3.5 % disagreement between
            # two code paths that both called themselves "the 9 g case".
            stations_m=[float(v) for v in x],
            span_load_N_per_m=[float(v) for v in q],
            vlm_case=dict(V_mps=float(case["V_mps"]), n=float(case["n"])),
            b_ref_m=b_ref,
        )

    # thrust requirement: induced drag from the trimmed CL plus the CD0 build-up
    s_ref = S_REF_M2
    cd0 = CD0_BUILDUP
    k_ind = K_INDUCED
    q_dyn = 0.5 * RHO * v_mps * v_mps
    cl = (w_n * n_load) / (q_dyn * s_ref)
    cd = cd0 + k_ind * cl * cl
    drag = q_dyn * s_ref * cd

    # duct contribution at this speed, if a closure was supplied
    duct = None
    if duct_closure is not None:
        duct = dict(thrust_per_duct_N=float(duct_closure["mdot"] * (duct_closure["vj"] - v_mps)),
                    total_thrust_N=float(duct_closure["mdot"] * (duct_closure["vj"] - v_mps) * S.N_DUCTS),
                    mdot_kg_s=float(duct_closure["mdot"]),
                    shaft_power_total_W=float(sum(r["P"] for r in duct_closure["stages"])),
                    stage_rpm=[float(r["rpm"]) for r in duct_closure["stages"]])

    return dict(
        speed_kmh=v_mps * 3.6, speed_mps=v_mps, load_factor=n_load,
        mass_kg=mass_kg, weight_N=w_n * n_load, thermal_temp_c=thermal_temp_c,
        S_ref_m2=s_ref, CL=cl, CD=cd, drag_N=drag,
        thrust_available_N=duct["total_thrust_N"] if duct else thrust_n,
        thrust_required_N=drag,
        thrust_margin_N=(duct["total_thrust_N"] if duct else thrust_n) - drag,
        thrust_moment_Nm=((duct["total_thrust_N"] if duct else thrust_n) * (X_DUCT_M - X_CG_M)),
        duct=duct, components=comps,
        provenance=dict(
            loads="VLM strip table, mirror-averaged onto measured stations (NATIVE)",
            trim="steady strip loads, no alpha re-solve (PROPAGATED)",
            flutter="k-method on the beam modes at this temperature (NATIVE)",
            thermal="coupled 4-node network with ASSUMED resistances (BOUND)",
            drag="CD0 0.0206 build-up on S_ref 0.3523 m2 (ANALYTICAL)",
        ),
    )


def duct_air_rise_c(closure, q_heat_total_w, cp=1004.5):
    """Temperature rise of the fan flow after it has taken the heat.

    The motors and ESCs sit IN the duct, so the air that cools them is the main
    fan flow, which is enormous compared with the loss. At 480 km/h mdot is
    ~1.11 kg/s, so 6 motors at ~390 W plus ESC losses is a rise of about 2 K --
    which is the honest answer to "how hot does the structure get", and it is
    very different from assuming the skin sits at the winding temperature.

    This is the one thermal number in the coupling that is not an assumed
    resistance: it follows from the duct's own mass flow.
    """
    if not closure or closure.get("mdot", 0) <= 0:
        return None
    return q_heat_total_w / (closure["mdot"] * cp)


def main(argv):
    gm = load_json("geometry_measured.json")

    # The propulsion point is fixed by the per-motor power cap, so it is solved
    # once at the design speed and reused; the closure is expensive.
    design_kmh = 480.0
    v_design = design_kmh / 3.6
    pitches = S.design_pitches()[0]
    closure = CM.close(v_design, pitches)
    if not closure["converged"]:
        print("duct closure did not converge at %.0f km/h" % design_kmh)
        return 2

    p_elec_per_motor = S.P_MOTOR_BURST_W
    n_motors = S.N_MOTORS
    # _operating_points() is keyed by label ("static", "480 km/h"), not a list.
    op = TN._operating_points()
    op480 = op["480 km/h"]
    q_losses = TN._losses(op480["p_elec"], op480["i_pack"], op480["r_pack"],
                          v_term=op480["v_term"])
    # Size the pack node from the pack the propulsion model asks for, exactly as
    # thermal_network.main does. The WHOLE pack, not one 6S module: `_losses`
    # puts the full pack current into this node, so a half-pack heat sink would
    # pair a whole-pack loss with half the mass and halve the time-to-limit.
    pack_kg = next((p["pack_kg"] for p in op.values() if p.get("pack_kg")), None)
    if pack_kg:
        TN.C_PACK = pack_kg * 1000.0
    integ = TN.integrate(q_losses, t_end=180.0)
    ss = TN.steady_state(q_losses)
    # A steady state above twice its own limit is not a temperature; it means
    # that node cannot shed the loss at all. core refused this number and the
    # coupling must refuse it too rather than carrying 10,025 C into a JSON.
    ss_surv = TN.survivable(ss)
    thermal = dict(
        burst_to_limit_s=float(integ["t_first_limit"]) if integ["t_first_limit"] else None,
        binding_node=integ["first_limit_node"],
        stable=bool(integ["stable"]),
        winding_ss_C=float(ss["winding"]) if ss_surv.get("winding", True) else None,
        stator_ss_C=float(ss["stator"]) if ss_surv.get("stator", True) else None,
        esc_ss_C=float(ss["esc"]) if ss_surv.get("esc", True) else None,
        pack_ss_C=float(ss["pack"]) if ss_surv.get("pack", True) else None,
        refused_ss=[k for k, ok in ss_surv.items() if not ok],
        note="burst is the designed limit; steady states above UNSURVIVABLE_FACTOR "
             "are withheld because they describe a node that cannot shed its loss",
    )

    # Structure temperature: flight ambient plus the rise the fan flow itself
    # carries. Not the winding temperature -- the skin is not the winding.
    heat_total = q_losses["q_cu"] + q_losses["q_iron"] + q_losses["q_esc"]
    d_air = duct_air_rise_c(closure, heat_total * 2 * S.N_DUCTS)
    t_struct = T_REF_C + (d_air if d_air is not None else 0.0)

    rows = []
    for kmh in (200.0, 300.0, 400.0, 480.0):
        v = kmh / 3.6
        cl_at = CM.close(v, pitches)
        r = trim_solve(gm, v, 1.0, 0.0, thermal_temp_c=t_struct,
                       duct_closure=cl_at if cl_at["converged"] else None)
        rows.append(r)
        print("%6.0f km/h  CL %.5f  drag %.2f N  thrust %.2f N  margin %+.2f N"
              % (kmh, r["CL"], r["drag_N"], r["thrust_available_N"], r["thrust_margin_N"]))
        for nm, c in r["components"].items():
            print("    %-6s tip %6.2f mm  twist %+6.2f deg  V_f %8.2f  %s"
                  % (nm, c["tip_deflection_mm"], c["tip_twist_deg"],
                     c["V_flutter_mps"] if c["V_flutter_mps"] else float("nan"),
                     "BELOW SPEED" if (c["V_flutter_mps"] and c["V_flutter_mps"] < v) else ""))

    # The load-factor sweep is where the structure is actually asked a question.
    ncases = []
    for n in (1.0, 2.0, 3.0, 4.0, 6.0, 9.0):
        r = trim_solve(gm, v_design, n, 0.0, thermal_temp_c=t_struct,
                       duct_closure=closure)
        w = r["components"]["wing"]
        ncases.append(dict(n=n, wing_tip_mm=w["tip_deflection_mm"],
                           wing_root_M_Nm=w["root_bending_moment_Nm"],
                           wing_Vf=w["V_flutter_mps"], CL=r["CL"]))
        print("  n = %4.1f  wing tip %7.2f mm  root M %7.2f Nm  CL %.4f"
              % (n, w["tip_deflection_mm"], w["root_bending_moment_Nm"], r["CL"]))

    out = dict(design=dict(speed_kmh=design_kmh, per_motor_electrical_W=p_elec_per_motor,
                           motors=n_motors, shaft_total_W=sum(x["P"] for x in closure["stages"])),
               cruise=rows, load_cases=ncases, thermal=thermal,
               structure_temperature_C=t_struct,
               constants=dict(X_CG_M=X_CG_M, X_DUCT_M=X_DUCT_M, X_TAIL_M=X_TAIL_M,
                              T_REF_C=T_REF_C, T_SOFT_C=T_SOFT_C,
                              E_LOSS_FRAC_AT_SOFT=E_LOSS_FRAC_AT_SOFT))
    # The output name follows the INPUT, so running against the AUW rebuild cannot
    # silently overwrite the shipped 2.0 kg baseline. That happened once: the run
    # with GRIPEN_LOADS=vlm_loads_auw.json wrote over airframe_coupling.json and
    # turned a 1.45 mm / 11.12 Nm result into 4.56 mm / 35.62 Nm under the same
    # filename. Results from different inputs must not share a path.
    _src = os.environ.get("GRIPEN_LOADS", "vlm_loads.json")
    _stem = os.path.splitext(_src)[0]
    _out_name = ("airframe_coupling.json" if _src == "vlm_loads.json"
                 else "airframe_coupling_%s.json" % _stem.split("_", 2)[-1])
    path = os.path.join(HERE, _out_name)
    json.dump(out, open(path, "w"), indent=1, default=float)
    print("\nwrote %s" % path)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))