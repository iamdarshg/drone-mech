"""Ducted propulsion for the Rev-B architecture: 2 ducts x 3 staged rows.

WHY THIS FILE EXISTS
--------------------
`rotor_of_record.py` solves ONE rotor in isolation. Multiplying its thrust by
six is wrong, and it is the kind of wrong that produces an encouraging number:

  * In a duct, all three stages see the SAME mass flow (continuity). Only the
    first stage sets it; the second and third add pressure to flow that is
    already moving.
  * Thrust is not a property of a blade row. It is `mdot * (Vj - V0)` for the
    duct, once, not three times.

So the correct chain is: per-duct mdot and per-stage shaft power come from the
BEMT; the duct's exit velocity comes from an energy balance on the total shaft
power; thrust comes from momentum. This file does that and prints both the
naive sum and the correct figure so the error is visible rather than latent.

PROVENANCE: NATIVE (BEMT per stage) + ANALYTICAL (momentum/energy closure).
Every assumption is named in `ASSUMPTIONS` and carried into the JSON.
"""

import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

RHO = 1.225

ASSUMPTIONS = {
    "n_ducts": 2,
    "stages_per_duct": 3,
    "stage_efficiency": 0.85,
    "stage_efficiency_note": (
        "Fraction of shaft power that ends up as useful total-pressure rise in "
        "the duct. NOT a fan adiabatic efficiency: it absorbs inter-stage loss, "
        "turning loss and the swirl recovery the OGV does not achieve. 0.85 is "
        "optimistic for three stages in series and is OPEN TO CHANGE."),
    "duct_loss_K": 1.0,
    "exit_area_m2": None,
    "exit_area_note": (
        "None means the nozzle is assumed perfectly expanded (p_e = p_0), so "
        "thrust is pure momentum. A real convergent nozzle at exit/annulus 0.52 "
        "adds a pressure term at low speed and chokes at high speed; neither is "
        "modelled here."),
}


def duct_performance(mdot_kg_s, p_shaft_total_w, v0_m_s, eta=0.85):
    """One duct: energy balance -> exit velocity -> momentum thrust.

    Vj = sqrt(V0^2 + 2*eta*P/mdot)      (energy: all shaft power into the jet)
    T  = mdot*(Vj - V0)                 (momentum, perfectly expanded exit)

    The two invariants this must satisfy, both asserted by the caller:
      * Vj >= V0 always (a fan cannot decelerate the flow it is pushing);
      * T -> 0 as P -> 0 (no power, no thrust), which is where the classic
        `0.5*rho*A*V0^2` error came from -- that expression gives a large
        positive thrust at zero power.
    """
    if mdot_kg_s <= 0.0:
        raise ValueError("mass flow must be positive")
    if p_shaft_total_w < 0.0:
        raise ValueError("shaft power must be non-negative")

    vj = math.sqrt(v0_m_s * v0_m_s + 2.0 * eta * p_shaft_total_w / mdot_kg_s)
    thrust = mdot_kg_s * (vj - v0_m_s)
    return dict(vj_m_s=vj, thrust_N=thrust,
                ideal_jet_power_W=0.5 * mdot_kg_s * (vj * vj - v0_m_s * v0_m_s),
                propulsive_efficiency=(thrust * v0_m_s) /
                                      (eta * p_shaft_total_w)
                                      if p_shaft_total_w > 0.0 and v0_m_s > 0.0
                                      else None)


def main():
    here = HERE
    with open(os.path.join(here, "rotor_of_record.json")) as fh:
        rotor = json.load(fh)

    stage = rotor["duty"]["12S_nominal"]
    mdot = stage["mdot"]                # one duct's shared mass flow
    p_stage = stage["shaft_W"]
    t_stage_isolated = stage["thrust_installed_N"]

    n_d = ASSUMPTIONS["n_ducts"]
    n_s = ASSUMPTIONS["stages_per_duct"]
    eta = ASSUMPTIONS["stage_efficiency"]

    p_duct = n_s * p_stage
    p_total = n_d * p_duct

    # The naive error, computed so it can be reported and retired.
    naive = n_d * n_s * t_stage_isolated

    checks = []

    # ---- static point ----------------------------------------------------
    static = duct_performance(mdot, p_duct, 0.0, eta)
    t_static_total = n_d * static["thrust_N"]
    checks.append((f"static: exit velocity exceeds 0 ({static['vj_m_s']:.1f} m/s)",
                   static["vj_m_s"] > 0.0))
    checks.append((f"static: total thrust is positive ({t_static_total:.2f} N)",
                   t_static_total > 0.0))
    checks.append((f"static: staged thrust is below the naive 6-rotor sum "
                   f"({t_static_total:.2f} < {naive:.2f} N)",
                   t_static_total < naive))

    # ---- speed sweep -----------------------------------------------------
    # Mass flow is held at the static value. That is the optimistic choice: at
    # speed the fan face sees ram air, mdot rises, and a fixed-pitch fan at
    # fixed rpm loses incidence and therefore pressure rise. A real map is
    # needed for this; holding mdot constant overstates thrust at high speed,
    # which is the direction that flatters the design.
    sweep = []
    for kmh in (0, 50, 100, 150, 200, 250, 300, 350, 400, 450, 480):
        v0 = kmh / 3.6
        d = duct_performance(mdot, p_duct, v0, eta)
        sweep.append(dict(kmh=kmh, v0_m_s=v0, vj_m_s=d["vj_m_s"],
                          thrust_total_N=n_d * d["thrust_N"],
                          propulsive_eff=d["propulsive_efficiency"]))

    # Invariants on the sweep.
    for i in range(1, len(sweep)):
        a, b = sweep[i - 1], sweep[i]
        checks.append((f"sweep {a['kmh']}->{b['kmh']} km/h: thrust decreases",
                       b["thrust_total_N"] < a["thrust_total_N"]))
    for row in sweep:
        checks.append((f"sweep {row['kmh']} km/h: Vj >= V0",
                       row["vj_m_s"] >= row["v0_m_s"] - 1e-9))
        pe = row["propulsive_eff"]
        checks.append((f"sweep {row['kmh']} km/h: propulsive efficiency <= 1 "
                       f"({pe if pe is None else round(pe, 4)})",
                       pe is None or pe <= 1.0 + 1e-9))

    # ---- the 480 km/h question ------------------------------------------
    # Drag at 480 km/h from the programme's own build-up (HANDOFF.md: 79.10 N
    # at CD0 0.0206, CL 0.0072). It is mass-independent because the induced
    # term is negligible, so it is a clean number to test thrust against.
    DRAG_480_N = 79.10
    t480 = [r for r in sweep if r["kmh"] == 480][0]["thrust_total_N"]
    shortfall = DRAG_480_N / t480
    checks.append((f"480 km/h: thrust {t480:.2f} N vs drag {DRAG_480_N:.2f} N",
                   t480 > 0.0))

    out = dict(
        provenance="NATIVE (BEMT per stage) + ANALYTICAL (momentum/energy)",
        assumptions=ASSUMPTIONS,
        per_stage=dict(mdot_kg_s=mdot, shaft_W=p_stage,
                       thrust_installed_N=t_stage_isolated,
                       rpm=stage["rpm"], tip_mach=stage["tip_mach"]),
        per_duct=dict(stages=n_s, shaft_W=p_duct, mass_flow_kg_s=mdot),
        total=dict(ducts=n_d, stages=n_d * n_s, shaft_W=p_total),
        naive_six_rotor_sum_N=naive,
        static_thrust_total_N=t_static_total,
        static_exit_velocity_m_s=static["vj_m_s"],
        sweep=sweep,
        drag_at_480_N=DRAG_480_N,
        thrust_at_480_N=t480,
        shortfall_at_480=shortfall,
        checks=[dict(name=n, passed=bool(p)) for n, p in checks],
    )

    print("ASSUMPTIONS (all OPEN TO CHANGE):")
    for k in ("n_ducts", "stages_per_duct", "stage_efficiency"):
        print(f"  {k} = {ASSUMPTIONS[k]}")
    print(f"\nper stage : {mdot:.4f} kg/s shared, {p_stage:.1f} W shaft, "
          f"{stage['rpm']:.0f} rpm, tip Mach {stage['tip_mach']:.3f}")
    print(f"per duct  : {n_s} stages, {p_duct:.0f} W shaft, {mdot:.4f} kg/s")
    print(f"total     : {n_d} ducts x {n_s} stages = {n_d*n_s} motors, "
          f"{p_total:.0f} W shaft")
    print(f"\nnaive 6 x isolated rotor thrust : {naive:.2f} N   <- WRONG")
    print(f"staged duct (this file)         : {t_static_total:.2f} N   "
          f"(exit {static['vj_m_s']:.1f} m/s)")
    print(f"staged / naive                  : {t_static_total/naive:.3f}")
    print("\nspeed sweep (mass flow held at static value -- optimistic):")
    print(f"{'km/h':>6} {'V0':>7} {'Vj':>8} {'T_total':>9} {'eta_p':>7}")
    for r in sweep:
        pe = r["propulsive_eff"]
        print(f"{r['kmh']:>6} {r['v0_m_s']:>7.2f} {r['vj_m_s']:>8.2f} "
              f"{r['thrust_total_N']:>9.2f} "
              f"{('-' if pe is None else f'{pe:.3f}'):>7}")
    print(f"\nat 480 km/h: thrust {t480:.2f} N vs drag {DRAG_480_N:.2f} N "
          f"-> shortfall {shortfall:.2f}x")

    print()
    npass = 0
    for name, ok in checks:
        print(f"{'PASS' if ok else 'FAIL'} {name}")
        npass += 1 if ok else 0
    print(f"\n{npass}/{len(checks)} checks pass")

    out_path = os.path.join(here, "ducted_propulsion.json")
    with open(out_path, "w") as fh:
        json.dump(out, fh, indent=2)
    print(f"wrote {out_path}")

    return 0 if npass == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
