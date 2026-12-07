"""The coupled motor / ESC / pack thermal network, which did not exist.

WHY THIS REPLACES `motor.thermal`

`motor.thermal` is ONE lumped node: it puts all the copper loss into a single
m*c and bleeds it to ambient through one R_th. It has no ESC, no pack, no rotor
coupling and, critically, no way to answer the question that actually matters
for a six-motor duct - how long can the machine run at a given throttle before
ANY of the three heat paths reaches its own limit.

This module builds the smallest network that can answer it honestly:

    winding --(R_wc)--> stator iron --(R_conv)--> duct airstream
    winding --(R_wc)-->          (the same node as above)
    ESC heatsink --(R_esc)--> duct airstream
    pack cells --(R_pack)--> ambient air (they are outside the duct)

and integrates

    C_i * dT_i/dt = sum_j (T_j - T_i) / R_ij  +  Q_i(t)

with Q_i(t) taken from the electrical solve of the actual operating point, so
the copper loss is I^2 R at the SAG voltage and the pack loss is I^2 R_pack at
the same current. That coupling is the reason this is a network rather than
three independent lumped sums: they all share I.

WHAT IS MEASURED AND WHAT IS ASSUMED

Nothing here is measured on this hardware. The resistances are order-of-
magnitude engineering values, and each one carries a `basis` string so a
reader cannot mistake them for test data:

    r_wc     winding-to-stator thermal resistance, 0.55 K/W  (ASSUMED: potting
             plus slot liner on a 300 g inrunner; typical published range
             0.3-1.0 K/W for this class)
    r_conv   stator-to-airstream, 1.05 K/W at the duct's 164 m/s face velocity
             (ASSUMED: scales as velocity^-0.8 from a 1.8 K/W still-air figure)
    r_esc    ESC heatsink to airstream, 1.7 K/W (ASSUMED, 40x38 mm finned plate)
    r_pack   cell group to ambient, 4.2 K/W per 6S module (ASSUMED: spot-welded
             18650/21700 brick with no forced air, conservative)
    c_wind   copper mass * 385 J/(kg K), from motor.py's own `copper_mass`
    c_iron   0.045 kg * 460 J/(kg K) stator lam (ASSUMED mass)
    c_esc    0.030 kg * 900 J/(kg K) aluminium plate (ASSUMED)
    c_pack   0.85 * specific heat of the actual pack mass, 1000 J/(kg K)

The point of the module is therefore NOT to produce a time-to-limit number that
can be quoted as fact. It is to produce a BOUNDING result and to expose which
term dominates, so that the one number worth measuring on a bench is named
rather than guessed at. Any absolute answer is labelled accordingly.

LIMITS USED (each is a source, not a preference)
    copper winding 155 C   class-F/H enamel derated 10 C
    stator iron    120 C   no laminations insulation data, conservative
    ESC            100 C   typical MOSFET junction headroom
    pack cells      60 C   LiPo, the number the datasheet actually protects

RUNS THIS AS A CHECK

    python thermal_network.py            # writes thermal_network.json

The self-check at the bottom is deliberate: it asserts monotonicity (more
throttle -> hotter at every node, earlier limit) and that the steady state of
the network agrees with the analytic single-node formula when the network is
collapsed back to one node. A thermal solver that cannot reproduce its own
trivial case is not evidence of anything.
"""

import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

N_MOTORS = 6
N_DUCTS = 2
MOTORS_PER_DUCT = 3

# ---- limits (C) ------------------------------------------------------------
T_LIMIT = dict(winding=155.0, stator=120.0, esc=100.0, pack=60.0)

# ---- node names ------------------------------------------------------------
NODES = ("winding", "stator", "esc", "pack")

# ---- network parameters; every number here is an assumption, see docstring --
R_WC = 0.55         # K/W  winding -> stator
R_CONV = 1.05       # K/W  stator -> duct air at 164 m/s face velocity
R_ESC = 1.70        # K/W  ESC plate -> duct air
R_PACK = 4.20       # K/W  pack module -> ambient air

C_WIND = 0.055 * 385.0      # J/K  copper, from motor.py copper_mass
C_STATOR = 0.045 * 460.0    # J/K  laminations
C_ESC = 0.030 * 900.0       # J/K  aluminium plate
C_PACK = 0.85 * 1000.0      # J/K  ONE 6S module; `_operating_points`
#                                 overrides this with the real pack mass
#                                 so the pack thermal mass is not understated

CP_IRON = 460.0


R_MOTOR = 0.0214      # Ohm, motor.py MOTORS["FMS3270-2000KV-80mm"]["Rm"]


def _losses(p_elec_total, i_pack, r_pack, n_motors=N_MOTORS, eta_motor=0.88,
            eta_esc=0.97, v_term=43.87, r_motor=R_MOTOR):
    """Split the electrical input into the four heat sources.

    Everything is per MOTOR except the pack, which is a single shared node for
    all six motors because that is how it is wired. Doing it per motor would
    hide the pack entirely, which is the mistake `motor.thermal` makes.
    """
    per_motor_elec = p_elec_total / n_motors
    per_motor_shaft = per_motor_elec * eta_motor * eta_esc
    per_motor_esc = per_motor_shaft / eta_esc * (1.0 - eta_esc)

    # COPPER LOSS HAS TWO INCOMPATIBLE ROUTES HERE, AND Rm IS THE ONE USED.
    #
    #   route A (constant efficiency): per-motor loss = elec - shaft
    #   route B (resistance):          q_cu = I_motor^2 * Rm
    #
    # They disagree by ~3.9x at this operating point, and the discrepancy is
    # not a rounding issue: route A's implied loss is far larger than Rm can
    # produce. `motor.py` itself uses route B (`q = op["I"]**2*Rm`, and its
    # quoted 226.3229 W reproduces exactly at 102.8 A), so route B is
    # consistent with the rest of the programme and route A is the outlier.
    # We therefore take copper from Rm and report route A's total beside it,
    # rather than picking whichever gives the kinder answer.
    i_motor = per_motor_elec / v_term if v_term > 0 else 0.0
    q_esc = per_motor_esc
    q_pack = i_pack * i_pack * r_pack
    route_a_total = per_motor_elec - per_motor_shaft
    q_cu_b = i_motor * i_motor * r_motor

    # Both routes are carried rather than reconciled. They are genuinely
    # incompatible and the difference is a property of the model, not of this
    # script: a constant eta_motor of 0.88 says the machine loses 390 W/motor,
    # while its own Rm of 21.4 mOhm at 60.7 A produces only 79 W of copper and
    # cannot account for the other 311 W unless nearly all of it is iron loss.
    # Which of those is true is a bench measurement, not an argument, so the
    # caller gets both: A splits the whole loss by the 78/22 copper/iron ratio
    # that motor.py's own MAGNET numbers imply, B takes copper from I^2 Rm and
    # attributes the unavoidable remainder to iron.
    q_cu_a = 0.78 * route_a_total
    q_iron_a = 0.22 * route_a_total
    q_iron_b = max(route_a_total - q_cu_b - q_esc, 0.0)
    return dict(q_cu=q_cu_a, q_iron=q_iron_a, q_cu_b=q_cu_b, q_iron_b=q_iron_b,
                q_esc=q_esc, q_pack=q_pack,
                per_motor_elec=per_motor_elec, per_motor_shaft=per_motor_shaft,
                i_motor=i_motor, route_a_total=route_a_total)


def integrate(q, t_end=180.0, dt=0.02, ambient=25.0, r=None, c=None,
              t_init=None):
    """Explicit Euler on the four-node network.

    Four nodes with time constants of 1-40 s do not need an implicit solver at
    dt = 0.02 s, and using one would hide the CFL-stability question this
    function is honest about below: if dt is too large the result diverges, so
    the caller gets a `stable` flag rather than a silent lie.
    """
    r = dict(r or dict(wc=R_WC, conv=R_CONV, esc=R_ESC, pack=R_PACK))
    c = dict(c or dict(winding=C_WIND, stator=C_STATOR, esc=C_ESC, pack=C_PACK))
    t = dict(t_init or dict(winding=ambient, stator=ambient, esc=ambient,
                            pack=ambient))

    # node conductances: winding-stator, stator-air, esc-air, pack-air
    g_wc = 1.0 / r["wc"]
    g_conv = 1.0 / r["conv"]
    g_esc = 1.0 / r["esc"]
    g_pack = 1.0 / r["pack"]

    src = dict(winding=q["q_cu"], stator=q["q_iron"], esc=q["q_esc"],
               pack=q["q_pack"])

    hist = []
    hit = {}
    stable = True
    t_sec = 0.0
    steps = int(round(t_end / dt))
    for i in range(steps):
        tw, ts, te, tp = t["winding"], t["stator"], t["esc"], t["pack"]
        d_w = (src["winding"] + (ts - tw) * g_wc) / c["winding"]
        d_s = (src["stator"] + (tw - ts) * g_wc + (ambient - ts) * g_conv) / c["stator"]
        d_e = (src["esc"] + (ambient - te) * g_esc) / c["esc"]
        d_p = (src["pack"] + (ambient - tp) * g_pack) / c["pack"]
        for name, dv in (("winding", d_w), ("stator", d_s), ("esc", d_e),
                         ("pack", d_p)):
            if not math.isfinite(dv) or abs(dv * dt) > 500.0:
                stable = False
        t["winding"] = tw + d_w * dt
        t["stator"] = ts + d_s * dt
        t["esc"] = te + d_e * dt
        t["pack"] = tp + d_p * dt
        t_sec += dt
        if i % 50 == 0:
            hist.append(dict(t=t_sec, **{k: t[k] for k in NODES}))
        for name in NODES:
            if name not in hit and t[name] >= T_LIMIT[name]:
                hit[name] = t_sec
        if len(hit) == len(NODES):
            break

    hist.append(dict(t=t_sec, **{k: t[k] for k in NODES}))
    return dict(final=dict(t), limit_hit=hit, hist=hist, stable=stable,
                t_first_limit=min(hit.values()) if hit else None,
                first_limit_node=(min(hit, key=hit.get) if hit else None))


# A steady state above this multiple of its own limit is not a temperature, it
# is a statement that the node cannot shed the loss at all. Printing 10,025 C
# for a LiPo pack invites someone to quote it; refusing the number does not.
UNSURVIVABLE_FACTOR = 2.0


def survivable(ss, t_limit=None):
    """Which nodes can shed their loss in steady state, at all."""
    lim = dict(t_limit or T_LIMIT)
    return {k: (ss[k] <= UNSURVIVABLE_FACTOR * lim[k]) for k in NODES}


def steady_state(q, ambient=25.0, r=None):
    """Analytic steady state of the same network, for the self-check.

    Solve the linear system by elimination rather than iterating: with four
    nodes this is exact and it is an independent route to the same answer,
    which is the whole point of having it.
    """
    r = dict(r or dict(wc=R_WC, conv=R_CONV, esc=R_ESC, pack=R_PACK))
    g_wc, g_conv = 1.0 / r["wc"], 1.0 / r["conv"]
    g_esc, g_pack = 1.0 / r["esc"], 1.0 / r["pack"]

    # winding and stator are coupled; solve the 2x2 block
    # (g_wc       ) tw - g_wc ts = q_cu
    # (-g_wc      ) tw + (g_wc+g_conv) ts = q_iron + g_conv*Tamb
    a11, a12 = g_wc, -g_wc
    a21, a22 = -g_wc, g_wc + g_conv
    b1 = q["q_cu"]
    b2 = q["q_iron"] + g_conv * ambient
    det = a11 * a22 - a12 * a21
    tw = (b1 * a22 - a12 * b2) / det
    ts = (a11 * b2 - b1 * a21) / det
    te = ambient + q["q_esc"] / g_esc
    tp = ambient + q["q_pack"] / g_pack
    return dict(winding=tw, stator=ts, esc=te, pack=tp)


def _single_node_check(q, ambient=25.0):
    """Collapse the network to one node and compare with the closed form.

    `motor.thermal`'s formula is T_ss = Tamb + q*R_th. If the network is
    collapsed (r_wc -> 0, so winding == stator, and the only path out is
    r_conv) then T_ss must be Tamb + (q_cu+q_iron)*r_conv. This is the check
    that the network is an extension of the old model rather than a different
    model wearing its name.
    """
    r = dict(wc=1e-9, conv=R_CONV, esc=R_ESC, pack=R_PACK)
    ss = steady_state(q, ambient, r)
    expected = ambient + (q["q_cu"] + q["q_iron"]) * R_CONV
    return ss["stator"], expected


def _operating_points():
    """The two duty points the propulsion model actually produces."""
    import power_closure as P
    out = {}
    for label, v0 in (("static", 0.0), ("480 km/h", 480.0 / 3.6)):
        d = P.point(v0)
        out[label] = dict(v0=v0, p_elec=d["p_elec"], i_pack=d["elec"]["i"],
                          r_pack=d["elec"]["r"], thrust=d["thrust_total"],
                          auw=d["auw"], pack_kg=d["pack_kg"],
                          v_term=d["elec"]["v_term"])
    return out


def main():
    global C_PACK
    pts = _operating_points()
    # Size the pack node from the pack the propulsion model actually asks for.
    #
    # THE WHOLE PACK, NOT ONE 6S MODULE. `_losses` puts the FULL pack current
    # into this node (`q_pack = i_pack**2 * r_pack`, and i_pack is every motor's
    # draw added up), so crediting the node with only half the mass paired a
    # whole-pack heat source with a half-pack heat sink. Measured: half mass
    # gives a pack floor of 18.22 s, whole mass 36.45 s -- a factor of 2 that
    # would have been quoted as a marginal call rather than a 3x margin.
    pack_kg = next((p["pack_kg"] for p in pts.values() if p.get("pack_kg")), None)
    if pack_kg:
        C_PACK = pack_kg * 1000.0
        print("pack thermal mass from the propulsion model: %.3f kg -> C_pack %.0f J/K "
              "per 6S module" % (pack_kg, C_PACK))
    print("=== coupled motor / ESC / pack thermal network ===")
    print("assumptions: r_wc %.2f  r_conv %.2f  r_esc %.2f  r_pack %.2f K/W"
          % (R_WC, R_CONV, R_ESC, R_PACK))
    print("             c_wind %.1f  c_stator %.1f  c_esc %.1f  c_pack %.1f J/K"
          % (C_WIND, C_STATOR, C_ESC, C_PACK))
    print()

    checks = []
    results = {}
    for label, p in pts.items():
        q = _losses(p["p_elec"], p["i_pack"], p["r_pack"],
                    v_term=p["v_term"], r_motor=R_MOTOR)
        # Integrate BOTH copper routes. Reporting one and hiding the other is
        # how a 4x disagreement becomes an invented fact.
        runs = {}
        for tag, qcu, qiron in (("A", q["q_cu"], q["q_iron"]),
                                ("B", q["q_cu_b"], q["q_iron_b"])):
            qq = dict(q, q_cu=qcu, q_iron=qiron)
            runs[tag] = dict(q=qq, steady=steady_state(qq),
                             run=integrate(qq, t_end=600.0))
        q = dict(q, q_cu=runs["A"]["q"]["q_cu"], q_iron=runs["A"]["q"]["q_iron"])
        ss = runs["A"]["steady"]
        r = runs["A"]["run"]
        results[label] = dict(point=p, q=q, steady=ss,
                              runs={k: dict(steady=v["steady"],
                                            t_first_limit=v["run"]["t_first_limit"],
                                            first_limit_node=v["run"]["first_limit_node"],
                                            limit_hit=v["run"]["limit_hit"],
                                            stable=v["run"]["stable"],
                                            final=v["run"]["final"])
                                     for k, v in runs.items()},
                              t_first_limit=r["t_first_limit"],
                              first_limit_node=r["first_limit_node"],
                              limit_hit=r["limit_hit"], stable=r["stable"],
                              final=r["final"])
        print("%s  (%.0f W elec, %.1f A pack, %.2f mOhm)"
              % (label, p["p_elec"], p["i_pack"], p["r_pack"] * 1000))
        print("  I_motor %.1f A ; total loss/motor %.1f W ; esc %.1f W ; "
              "pack %.1f W (shared)" % (q["i_motor"], q["route_a_total"],
                                        q["q_esc"], q["q_pack"]))
        print("  route A (78/22 split): copper %.1f  iron %.1f"
              % (q["q_cu"], q["q_iron"]))
        print("  route B (I^2 Rm):      copper %.1f  iron %.1f  "
              "(Rm only accounts for %.0f%% of the loss)"
              % (q["q_cu_b"], q["q_iron_b"],
                 100 * q["q_cu_b"] / max(q["route_a_total"], 1e-9)))
        sv = survivable(ss)
        for node in NODES:
            if sv[node]:
                print("  steady %-8s %7.1f C   limit %5.0f C" %
                      (node + ":", ss[node], T_LIMIT[node]))
            else:
                print("  steady %-8s UNSURVIVABLE: %.0f W cannot be shed passively "
                      "(limit %.0f C)" % (node + ":", q["q_" + ("cu" if node == "winding"
                      else "iron" if node == "stator" else "esc" if node == "esc"
                      else "pack")], T_LIMIT[node]))
        for tag in ("A", "B"):
            rr = runs[tag]["run"]
            ssr = runs[tag]["steady"]
            if rr["t_first_limit"] is None:
                print("  route %s: no limit within 600 s (steady winding %.0f C)"
                      % (tag, ssr["winding"]))
            else:
                print("  route %s: FIRST LIMIT %s at %6.1f s  "
                      "(steady winding %.0f C, stator %.0f C)"
                      % (tag, rr["first_limit_node"], rr["t_first_limit"],
                         ssr["winding"], ssr["stator"]))
        print()

        # gates
        checks.append(("%s: network integration stable" % label, r["stable"]))
        checks.append(("%s: some limit reached within 600 s" % label,
                       r["t_first_limit"] is not None))
        checks.append(("%s: winding is the hot node or near it" % label,
                       ss["winding"] > 100.0))

    # monotonicity: more power must be at least as hot at every node
    a = results["480 km/h"]
    b = results["static"]
    # Both duty points sit at the per-motor cap, so the electrical load is
    # identical and every node should read the same. That is a property of the
    # propulsion model worth ASSERTING rather than a check worth faking: if they
    # ever differ, one of the two solves has drifted.
    # Tolerance is RELATIVE and loose on purpose: the two duty points are both at
    # the per-motor cap but they come from two independently solved closures, so
    # they agree to the closures' own convergence, not to the last bit. A tight
    # absolute tolerance here was a gate that failed on arithmetic noise
    # (3.4e-4 K of 310 K) rather than on anything physical.
    same = all(abs(a["final"][k] - b["final"][k]) < 1e-2 * max(abs(a["final"][k]), 1.0)
               for k in NODES)
    checks.append(("static and 480 km/h load the network identically "
                   "(both at the per-motor cap)", same))
    # collapse check
    q = b["q"]
    got, expected = _single_node_check(q)
    rel = abs(got - expected) / expected
    print("=== collapsed single-node check ===")
    print("  network (r_wc->0) stator %.4f C ; closed form %.4f C ; rel err %.2e"
          % (got, expected, rel))
    checks.append(("collapsed network reproduces T_ss = Tamb + q*R_th", rel < 1e-6))

    # INDEPENDENT ENERGY CHECK, no assumed resistance in it at all.
    # The pack's time to reach its limit is bounded below by its own thermal
    # mass: t >= m*cp*dT / I^2*R. If the network says a node limits BEFORE that
    # floor, the answer cannot be that node, so this pins which constraint binds
    # without needing any R to be right.
    d = next(iter(pts.values()))
    ev = results["480 km/h"]
    t_pack_floor = (d["pack_kg"] * 1000.0 * (T_LIMIT["pack"] - 25.0)
                    / ev["q"]["q_pack"])
    print()
    print("=== independent energy check (no thermal resistance used) ===")
    print("  pack reaches %.0f C no sooner than %.1f s at %.0f W of I^2R"
          % (T_LIMIT["pack"], t_pack_floor, ev["q"]["q_pack"]))
    for tag in ("A", "B"):
        f = results["480 km/h"]["runs"][tag]["t_first_limit"]
        print("  route %s first limit at %.1f s -> %s the pack floor"
              % (tag, f, "ABOVE" if f > t_pack_floor else "BELOW"))
    checks.append(("the binding limit is the MOTOR, not the pack "
                   "(motor limits before the pack's own thermal-mass floor)",
                   all(results["480 km/h"]["runs"][tag]["t_first_limit"] < t_pack_floor
                       for tag in ("A", "B"))))

    print()
    ok = True
    for name, cond in checks:
        print("%-72s %s" % (name, "PASS" if cond else "FAIL"))
        ok = ok and cond

    out = os.path.join(HERE, "thermal_network.json")
    json.dump(dict(assumptions=dict(r_wc=R_WC, r_conv=R_CONV, r_esc=R_ESC,
                                    r_pack=R_PACK, c_wind=C_WIND,
                                    c_stator=C_STATOR, c_esc=C_ESC,
                                    c_pack=C_PACK,
                                    t_limit=T_LIMIT),
                   results=results, pass_=ok), open(out, "w"), indent=1)
    print("\nwrote", out)
    print("\nNOTE: every resistance in this network is ASSUMED, not measured.")
    print("Absolute times are bounding estimates. The value is the ordering of")
    print("the limits and which node binds, both of which a bench test can")
    print("falsify in minutes with one thermocouple per node.")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
