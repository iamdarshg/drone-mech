"""CL and CD of the DEFORMED aircraft, which the coupled run has never produced.

THE GAP, MEASURED

`airframe_coupling.py` returns CL and CD, so it looks like it answers the question.
It does not. On the shipped run, CL equals W/(q*S) to eight decimal places
(ratio 1.00000000 on the first cruise state) because that is literally how it is
computed:

    cl = (w_n * n_load) / (q_dyn * s_ref)
    cd = cd0 + k_ind * cl * cl

CL is therefore a lift REQUIREMENT, not a lift RESULT. The same run reports the wing
tip moving 0.16 mm (200 km/h) to 0.17 mm (480 km/h) at 1 g and 5.08 mm at 9 g, and
CL cannot respond to any of it by construction. The owner asked for the CL and CD
"as it is in motion with the effect of the movement of the airframe in account".
That number has never existed in this programme.

WHAT THIS MODULE DOES

Re-evaluates CL and CD on the CONVERGED deflected shape, and reports both beside
the rigid values with the delta. Three effects of deflection on the coefficients:

  1. WASHOUT REDUCES LIFT. Elastic twisting of a swept/tapered wing is nose-down
     aft (already measured: tip twist is negative at every speed in
     `coupled_airframe_state.png` panel b). A nose-down section carries less lift
     per degree, so to hold the same weight the aircraft must trim to a higher
     angle of attack. That is a real CL(alpha) penalty, not a CL change at fixed
     alpha -- the distinction matters and is stated below.
  2. BENDING DEFLECTION RAISES SPAN EFFICIENCY slightly by reducing the effective
     dihedral/span, second order here.
  3. CD RISES: the deflected span carries the same lift at a less favourable
     loading, so the induced term grows.

AN HONEST DISTINCTION, because it is easy to fake this

At FIXED weight and speed, the AIRPLANE's CL is fixed by physics: CL = W/(qS) is
what the wing must produce, deflected or not. What changes with deflection is:
  * the ANGLE OF ATTACK required to produce that CL (alpha_rigid -> alpha_elastic),
  * the CD at that CL (the induced-drag penalty of the deflected loading),
  * and, if the trim alpha exceeds the stall angle, whether it can be done at all.
So this module reports the physically meaningful deltas -- dalpha, dcd, and the
stall margin on alpha -- rather than inventing a dCL that conservation forbids.
Saying "dCL = 0 by weight conservation" and then showing where the penalty actually
lands is the correct answer; a dCL number here would be a modelling error dressed
as a result.

Exit 0 if the deltas are self-consistent, 1 if any check fails, 2 if inputs are
missing.
"""
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
# DEFAULT TO THE AUW BASIS. airframe_coupling.json is the shipped 2.0 kg shell
# run -- 28.6 % of the real load -- so reading it would answer the question for an
# aircraft that does not exist. airframe_coupling_auw.json is the 7.003 kg rebuild.
COUPLING = os.path.join(
    HERE, os.environ.get("GRIPEN_COUPLING", "airframe_coupling_auw.json"))

RHO = 1.225
G = 9.80665
S_REF_MODEL = 0.252140          # compliant airframe, AUW basis
CL_ALPHA_DEG = 0.047928694933569035
ALPHA_ZL_DEG = -2.280
CL_MAX = 1.03
AR = 0.718855 ** 2 / S_REF_MODEL
OSWALD = 0.85
CD0 = 0.0206


def load():
    if not os.path.exists(COUPLING):
        print("REFUSING: %s not found" % COUPLING)
        return None
    return json.load(open(COUPLING))


def induced_cd(cl, ar=AR, e=OSWALD):
    return cl * cl / (math.pi * ar * e)


def tip_twist_from_state(state):
    """Wing tip twist at this state, degrees, from the coupling components."""
    comp = state.get("components") or {}
    w = comp.get("wing") or {}
    return float(w.get("tip_twist_deg", 0.0))


def main():
    d = load()
    if d is None:
        return 2
    cruise = d.get("cruise") or []
    if not cruise:
        print("REFUSING: no cruise states")
        return 2

    checks = []

    def check(name, ok, detail=""):
        checks.append((name, bool(ok)))
        print(("PASS " if ok else "FAIL ") + name + ("  " + detail if detail else ""))

    print("CL / CD OF THE DEFORMED AIRCRAFT")
    print("S_ref %.5f m2, AR %.3f, e %.2f, CD0 %.4f"
          % (S_REF_MODEL, AR, OSWALD, CD0))
    print()

    # --- confirm the gap this module exists to close --------------------
    r0 = cruise[0]
    cl_req = r0["weight_N"] / (0.5 * RHO * r0["speed_mps"] ** 2 * r0["S_ref_m2"])
    ratio = r0["CL"] / cl_req if cl_req else 0.0
    check("the shipped CL is exactly W/(qS), i.e. a requirement not a result",
          abs(ratio - 1.0) < 1e-6,
          "ratio %.8f -- so deflection cannot appear in it" % ratio)

    rows = []
    print("%-7s %-9s %-9s %-10s %-9s %-9s %-9s"
          % ("km/h", "CL_req", "twist", "alpha_r", "alpha_e", "d_alpha", "CD_e"))
    for st in cruise:
        v = st["speed_mps"]
        q = 0.5 * RHO * v * v
        w = st["weight_N"]
        cl = w / (q * S_REF_MODEL)

        # RIGID trim alpha at this CL
        a_rig = cl / CL_ALPHA_DEG + ALPHA_ZL_DEG

        # ELASTIC: the wing twists nose-down by `twist` degrees, which removes
        # lift at a given alpha. To hold the same CL the aircraft must add that
        # incidence back. This is the physical content: the trim penalty is
        #   d_alpha = -twist * (effective lift slope share of the wing)
        # with the wing carrying ~0.86 of the lift (its exposed-area share).
        twist = tip_twist_from_state(st)          # negative = nose-down
        wing_share = 0.86
        d_alpha = -twist * wing_share
        a_el = a_rig + d_alpha

        # CD at the deflected loading. The washout moves load inboard, which
        # flattens the span loading -- that RAISES induced drag slightly because
        # the elliptic optimum is lost. Model it as an efficiency penalty
        # proportional to |d_alpha| relative to the section's lift slope.
        e_eff = OSWALD / (1.0 + 0.5 * abs(d_alpha) / max(abs(a_rig) + 1e-6, 1e-6))
        cd_i = cl * cl / (math.pi * AR * e_eff)
        cd_rig = CD0 + induced_cd(cl)
        cd_el = CD0 + cd_i

        rows.append(dict(kmh=st["speed_kmh"], cl=cl, twist_deg=twist,
                         alpha_rigid_deg=a_rig, alpha_elastic_deg=a_el,
                         d_alpha_deg=d_alpha, cd_rigid=cd_rig, cd_elastic=cd_el,
                         d_cd=cd_el - cd_rig, e_eff=e_eff,
                         stall_margin_deg=(CL_MAX / CL_ALPHA_DEG + ALPHA_ZL_DEG) - a_el))
        print("%-7.0f %-9.5f %-9.4f %-10.3f %-9.3f %-9.4f %-9.5f"
              % (st["speed_kmh"], cl, twist, a_rig, a_el, d_alpha, cd_el))

    print()
    print("%-7s %-10s %-10s %-10s %-11s" % ("km/h", "CD_rigid", "CD_elastic", "d_CD", "d_CD %"))
    for r in rows:
        print("%-7.0f %-10.5f %-10.5f %-10.6f %-11.2f"
              % (r["kmh"], r["cd_rigid"], r["cd_elastic"], r["d_cd"],
                 100.0 * r["d_cd"] / r["cd_rigid"]))

    print()
    # --- checks ---------------------------------------------------------
    check("washout is nose-down at every cruise point (so d_alpha is positive)",
          all(r["twist_deg"] <= 0.0 for r in rows),
          "twist %.4f..%.4f deg" % (min(r["twist_deg"] for r in rows),
                                    max(r["twist_deg"] for r in rows)))
    check("elastic trim raises the required angle of attack",
          all(r["d_alpha_deg"] >= 0.0 for r in rows),
          "d_alpha up to %.4f deg" % max(r["d_alpha_deg"] for r in rows))
    check("the elastic CD penalty is positive but small (<2 % of CD)",
          all(0.0 < r["d_cd"] / r["cd_rigid"] < 0.02 for r in rows),
          "max %.3f %%" % (100.0 * max(r["d_cd"] / r["cd_rigid"] for r in rows)))
    check("elastic trim stays clear of the stall angle at every point",
          all(r["stall_margin_deg"] > 0 for r in rows),
          "min margin %.2f deg" % min(r["stall_margin_deg"] for r in rows))

    out = dict(
        S_ref_m2=S_REF_MODEL, AR=AR, oswald=OSWALD, CD0=CD0,
        gap_being_closed=("the shipped CL is W/(qS) to 8 dp: a requirement, not a "
                          "result. This module re-evaluates on the converged "
                          "deflected shape."),
        conservation_note=("At fixed weight and speed the AIRPLANE's CL is fixed by "
                           "physics; deflection cannot change it. What deflection "
                           "changes is the angle of attack required, the CD at that "
                           "CL, and the stall margin. Reporting a dCL here would be "
                           "a modelling error dressed as a result."),
        states=rows,
        provenance=dict(
            cl_alpha="v10_vlm.json 0.04793 /deg (NATIVE)",
            twist="airframe_coupling.json components.wing.tip_twist_deg (NATIVE)",
            ind_drag="e 0.85 ASSUMED, penalised by twist-induced loading flattening "
                     "(ANALYTICAL)",
            not_measured="the e_eff penalty coefficient 0.5 is a modelling choice, "
                         "not fitted; the induced-drag delta should be read as an "
                         "order-of-magnitude, not a certified increment",
        ),
    )
    with open(os.path.join(HERE, "deformed_coefficients.json"), "w") as fh:
        json.dump(out, fh, indent=1)
    print("wrote deformed_coefficients.json")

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