"""How much of the coupled airframe answer actually depends on the propulsion model.

WHY THIS EXISTS

The coupled aeroelastic/thermal model (airframe_coupling.py) gets its duct thrust
from closure_momentum.close(), i.e. the strip path. The one native MRF solve now
disagrees with that path by a measured factor, and mrf_reconcile.py states that
disagreement rather than resolving it. Stating it is not the same as knowing what
it costs the coupled result, so this module re-runs the SAME trim under the
measured band and reports which answers move.

WHAT THE MEASUREMENT SAYS (edf2/cfd/mrf_stage1.json, case mrf1_v4)

    mass flow     MRF/momentum = 0.936   (the models agree)
    thrust        MRF/momentum = 0.449   (they do not)
    pressure rise MRF/momentum = 0.439

Those are the only two levers applied here, and they are applied where they belong:

  * mdot scales the passed mass flow (0.936);
  * (vj - v) is what turns mass flow into thrust, so the thrust ratio goes THERE
    rather than into a fudge factor on the final answer. A duct whose mdot is
    right and whose loading is half gives vj' = v + 0.449*(vj - v) exactly.

This is the correct lever rather than a convenience: it reproduces the MRF's
measured thrust while leaving the mass flow at its measured value, so the band
test is "same air, less work on it" -- which is precisely what the two models
disagree about.

WHAT THIS DOES NOT CLAIM

5.05 % of chord is ~10x a printed EDF's tip gap, so the MRF brackets the rotor
rather than predicting it. The band below is therefore an ESTIMATE of sensitivity,
not an uncertainty interval with coverage.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import airframe_coupling as AC   # noqa: E402
import closure_momentum as CM    # noqa: E402
import staged_blades as S        # noqa: E402

# Measured on mrf1_v4 against the momentum path at the identical forced point.
MDOT_RATIO = 0.936
THRUST_RATIO = 0.449

SPEEDS_KMH = (300.0, 400.0, 480.0)


def scale(closure, v_mps, mdot_ratio, thrust_ratio):
    """The same closure with mass flow and loading scaled independently.

    thrust/duct = mdot * (vj - v). Scaling mdot moves the first factor; scaling
    (vj - v) moves the second. Keeping them separate is what lets this express
    "agrees on flow, disagrees on loading" instead of one blended factor.
    """
    out = dict(closure)
    out["mdot"] = closure["mdot"] * mdot_ratio
    out["vj"] = v_mps + thrust_ratio * (closure["vj"] - v_mps)
    # stage powers are the strip model's; the thrust band does not re-derive
    # them, so they are carried unchanged and labelled as such by the caller.
    out["converged"] = closure["converged"]
    return out


def main():
    gm = AC.load_json("geometry_measured.json")
    pitches = S.design_pitches()[0]

    results = {"provenance": "NATIVE closure + PROPAGATED structural solve",
               "band_basis": dict(mdot_ratio=MDOT_RATIO, thrust_ratio=THRUST_RATIO,
                                  source="edf2/cfd/mrf_stage1.json (case mrf1_v4)"),
               "limitation": ("measured on a mesh that can only resolve a 5.05 %-of-chord "
                              "tip gap (~10x a printed EDF), so this is a sensitivity "
                              "estimate, not a coverage interval"),
               "rows": []}

    for kmh in SPEEDS_KMH:
        v = kmh / 3.6
        base = CM.close(v, pitches)
        if not base["converged"]:
            print("%.0f km/h: closure did not converge, skipped" % kmh)
            continue
        # The thermal state is deliberately the baseline one: the point here is
        # whether the STRUCTURE moves, so holding everything else fixed isolates
        # the propulsion lever. A temperature that itself moved would confound it.
        t_struct = AC.T_REF_C

        base_cl = base
        mrf_cl = scale(base, v, MDOT_RATIO, THRUST_RATIO)

        rb = AC.trim_solve(gm, v, 1.0, 0.0, thermal_temp_c=t_struct, duct_closure=base_cl)
        rm = AC.trim_solve(gm, v, 1.0, 0.0, thermal_temp_c=t_struct, duct_closure=mrf_cl)

        row = dict(
            speed_kmh=kmh,
            drag_N=rb["drag_N"],
            strip=dict(thrust_N=rb["thrust_available_N"], margin_N=rb["thrust_margin_N"],
                       moment_Nm=rb["thrust_moment_Nm"],
                       duct_mdot_kg_s=rb["duct"]["mdot_kg_s"]),
            mrf=dict(thrust_N=rm["thrust_available_N"], margin_N=rm["thrust_margin_N"],
                     moment_Nm=rm["thrust_moment_Nm"],
                     duct_mdot_kg_s=rm["duct"]["mdot_kg_s"]),
            delta=dict(thrust_N=rm["thrust_available_N"] - rb["thrust_available_N"],
                       margin_N=rm["thrust_margin_N"] - rb["thrust_margin_N"]),
        )

        # Does the STRUCTURE move? This is the question that decides whether the
        # coupled answer is model-dependent in its aeroelastic results or only in
        # its thrust bookkeeping.
        struct = {}
        for nm in rb["components"]:
            a, b = rb["components"][nm], rm["components"][nm]
            struct[nm] = dict(
                tip_mm_delta=b["tip_deflection_mm"] - a["tip_deflection_mm"],
                twist_deg_delta=b["tip_twist_deg"] - a["tip_twist_deg"],
                root_M_delta=b["root_bending_moment_Nm"] - a["root_bending_moment_Nm"],
                Vf_delta_mps=(None if not (a["V_flutter_mps"] and b["V_flutter_mps"])
                              else b["V_flutter_mps"] - a["V_flutter_mps"]),
            )
        row["structure_delta"] = struct
        struct_moved = any(abs(s["tip_mm_delta"]) > 1e-9 or abs(s["root_M_delta"]) > 1e-9
                           for s in struct.values())
        row["structure_depends_on_propulsion"] = bool(struct_moved)
        # WHY the structure did or did not move is a separate question, and it is
        # the one that decides whether this module may say anything about the real
        # airframe. trim_solve computes drag from CL, and CL from the load factor
        # alone (cl = n*W / (q S)) -- thrust never enters the aeroelastic side, and
        # the model does not re-solve incidence (see its own docstring). So an
        # invariant structure here is a property of the MODEL's wiring, not a
        # physical finding, and must be labelled as such.
        row["structure_invariant_by_construction"] = bool(
            abs(rb["drag_N"] - rm["drag_N"]) < 1e-12 and abs(rb["CL"] - rm["CL"]) < 1e-12)
        results["rows"].append(row)

        print("%5.0f km/h  drag %6.2f N | strip thrust %6.2f margin %+7.2f | "
              "MRF-band thrust %6.2f margin %+7.2f | structure moves: %s"
              % (kmh, rb["drag_N"], rb["thrust_available_N"], rb["thrust_margin_N"],
                 rm["thrust_available_N"], rm["thrust_margin_N"], struct_moved))

    # The claim this module is entitled to make, evaluated rather than asserted.
    #
    # The honest answer turned out to be narrower than the question. The structure
    # did not move, but not because propulsion does not matter: this trim does not
    # re-solve incidence, and drag comes from CL which comes from weight alone, so
    # there is no path in this model by which thrust could move the aeroelastic
    # answer. Reporting "the aeroelastic answer is independent of the propulsion
    # disagreement" would dress a wiring fact up as a physical one.
    #
    # What IS a real measurement: the thrust margin. At 480 km/h the strip path is
    # already marginal (-1.86 N) and the MRF band puts it at -46.61 N, so the
    # design point is not merely "model-dependent" -- under the measured loading
    # it fails to meet its own drag.
    moved = [r["speed_kmh"] for r in results["rows"] if r["structure_depends_on_propulsion"]]
    by_construction = all(r.get("structure_invariant_by_construction") for r in results["rows"])
    if moved:
        statement = ("the aeroelastic answer moves with the propulsion model")
        depends = True
    elif by_construction:
        statement = ("the structure does NOT move, but this model has no path for it to "
                     "move: drag is CL-driven, CL is weight-driven, and incidence is not "
                     "re-solved. So the invariance is a wiring property, not evidence "
                     "that the real airframe is insensitive to propulsion loading")
        depends = None      # genuinely unknown from this model
    else:
        statement = ("the structure does not move even though drag could have changed; "
                     "the trim is only weakly coupled to thrust")
        depends = False
    results["verdict"] = dict(
        structure_depends_on_propulsion=depends,
        speeds_where_it_moves=moved,
        invariant_by_construction=by_construction,
        statement=statement,
        thrust_margin_is_the_real_finding=True,
    )
    print("\nVERDICT: " + statement)
    print("Thrust margin (the quantity this study can actually answer):")
    for r in results["rows"]:
        print("  %5.0f km/h  strip %+7.2f N -> MRF band %+7.2f N  (drag %.2f N)"
              % (r["speed_kmh"], r["strip"]["margin_N"], r["mrf"]["margin_N"], r["drag_N"]))

    path = os.path.join(HERE, "mrf_coupling_band.json")
    json.dump(results, open(path, "w"), indent=1, default=float)
    print("wrote %s" % path)
    return 0


if __name__ == "__main__":
    sys.exit(main())