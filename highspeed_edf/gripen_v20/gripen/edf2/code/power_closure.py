"""Electrical side: what the six 2,664 W stages actually cost in pack mass,
and what that does to T/W.

The blade model gives SHAFT power per stage. Turning that into a pack is not a
division by a number: the pack has to supply the CURRENT, the current depends on
the terminal voltage, the terminal voltage droops with the current through the
pack's own resistance, and that resistance depends on how big the pack is. So
the closure is simultaneous, and it is solved by fixed-point iteration here
instead of assumed away.

What the model found the hard way: with a single guessed R_CELL, 420 A through
46 mOhm is 10.7 kW of available power against a 18.7 kW requirement, which has
no solution at all - the numbers printed a terminal voltage of 2.59 V/cell
because nothing in the code noticed the quadratic had no real root. A pack
whose resistance cannot pass the power it is sized for is not a pack.

Run: python power_closure.py
Writes power_closure.json
"""
import json
import math
import sys

import numpy as np

import staged_blades as S

G = 9.80665

# --- drive assumptions
CELLS = 12
V_CELL_NOM = 3.70
V_CELL_FULL = 4.20
SPECIFIC_ENERGY = 145.0      # Wh/kg, MASTER 7.4
C_RATING = 45.0              # continuous rating of the packs in MASTER 7.3
ETA_MOTOR = 0.88             # shaft/electrical at this size and RPM
ETA_ESC = 0.97

# Cell internal resistance does NOT scale with how much you pull; it scales
# roughly inversely with cell CAPACITY. Anchored on the measured 6S 5000 pack
# class (2.0 mOhm/cell at 5.0 Ah), so a bigger pack is genuinely stiffer.
R_CELL_REF = 0.0020
AH_REF = 5.0
R_WIRE = 0.002               # pack leads, connector, XT90-class

# --- mass items that are NOT the pack (kg), from MASTER 7.2
M_STRUCT = 2.000
M_MOTORS = 6 * 0.300
M_ROTORS = 6 * 0.0226
M_DUCTS = 2 * 0.055
M_ESC = 6 * 0.110
M_SERVO = 0.366
M_AVIONICS = 0.020
M_FIXED = (M_STRUCT + M_MOTORS + M_ROTORS + M_DUCTS + M_ESC + M_SERVO
           + M_AVIONICS)


def r_cell(ah):
    return R_CELL_REF * (AH_REF / max(ah, 1e-3)) ** 0.85


def r_pack(ah):
    return CELLS * r_cell(ah) + R_WIRE


def ah_for_power(p_elec, ah_hint=5.0, iters=60):
    """Smallest pack that can pass p_elec, solved self-consistently.

    For a pack of capacity Q: R(Q) = 12*r_cell(Q) + R_wire, and the operating
    point satisfies V*I = p_elec with V = 12*V_cell_full - I*R. Eliminating I:
        R*I^2 - V_oc*I + p_elec = 0
    which has a real solution only when V_oc^2 >= 4*R*p_elec. That inequality
    is the actual constraint, and it is checked rather than hoped for.
    """
    q = ah_hint
    for _ in range(iters):
        r = r_pack(q)
        v_oc = CELLS * V_CELL_FULL
        disc = v_oc * v_oc - 4.0 * r * p_elec
        if disc < 0:
            # the pack cannot pass this power at all: it must get bigger
            q *= 1.25
            continue
        i = (v_oc - math.sqrt(disc)) / (2.0 * r)      # the low-current root
        q_new = i / C_RATING
        if abs(q_new - q) < 1e-4 * max(q, 1.0):
            return dict(ah=q_new, i=i, r=r, v_term=v_oc - i * r,
                        v_oc=v_oc, feasible=True)
        q = 0.5 * q + 0.5 * q_new
    r = r_pack(q)
    v_oc = CELLS * V_CELL_FULL
    disc = v_oc * v_oc - 4.0 * r * p_elec
    if disc < 0:
        return dict(ah=q, i=float("nan"), r=r, v_term=float("nan"),
                    v_oc=v_oc, feasible=False)
    i = (v_oc - math.sqrt(disc)) / (2.0 * r)
    return dict(ah=i / C_RATING, i=i, r=r, v_term=v_oc - i * r,
                v_oc=v_oc, feasible=True)


def point(v0, gamma=1.02):
    pitches, va_ref = S.design_pitches()
    p = S.duct_point(gamma, v0, pitches, va_ref)
    p_shaft_duct = sum(s["P"] for s in p["stages"].values())
    p_shaft_total = S.N_DUCTS * p_shaft_duct
    p_elec = p_shaft_total / (ETA_MOTOR * ETA_ESC)
    e = ah_for_power(p_elec)
    mass = M_FIXED + (e["ah"] * CELLS * V_CELL_NOM) / SPECIFIC_ENERGY
    thrust = S.N_DUCTS * p["thrust"]
    return dict(v0=v0, gamma=gamma, p=p, thrust_total=thrust,
                p_shaft_duct=p_shaft_duct, p_shaft_total=p_shaft_total,
                p_elec=p_elec, elec=e, auw=mass,
                tw=thrust / (mass * G),
                pack_wh=e["ah"] * CELLS * V_CELL_NOM,
                pack_kg=(e["ah"] * CELLS * V_CELL_NOM) / SPECIFIC_ENERGY,
                rpm={k: s["rpm"] for k, s in p["stages"].items()})


def main():
    print("=== pack closure, solved simultaneously ===\n")
    rows = {}
    for label, v0 in (("static", 0.0), ("480 km/h", 480.0 / 3.6)):
        d = point(v0)
        e = d["elec"]
        rows[label] = d
        print(f"{label:>8}: T {d['thrust_total']:7.2f} N   "
              f"shaft {d['p_shaft_total']:6.0f} W   elec {d['p_elec']:7.0f} W")
        if not e["feasible"]:
            print(f"{'':>8}  INFEASIBLE: pack cannot pass this power")
        else:
            print(f"{'':>8}  I {e['i']:6.1f} A   V_term {e['v_term']:5.2f} "
                  f"({e['v_term'] / CELLS:.2f} V/cell)   "
                  f"R_pack {e['r'] * 1000:.2f} mOhm")
            print(f"{'':>8}  pack {e['ah']:.2f} Ah / {d['pack_wh']:.0f} Wh / "
                  f"{d['pack_kg']:.3f} kg   AUW {d['auw']:.3f} kg   "
                  f"T/W {d['tw']:.2f}")
        if d["p"]["validity"]:
            print(f"{'':>8}  validity: {', '.join(d['p']['validity'][:3])}")
        print()

    # --- required Kv: the sagged voltage still has to spin the rotor
    print("=== required motor Kv at the sagged terminal voltage ===\n")
    for label in ("static", "480 km/h"):
        d, e = rows[label], rows[label]["elec"]
        print(f"{label}:")
        for k, rpm in sorted(d["rpm"].items()):
            kv = rpm / e["v_term"] if e["feasible"] else float("nan")
            print(f"  stage {k}: {rpm:7.0f} rpm needs Kv >= {kv:6.1f} "
                  f"at {e['v_term']:.2f} V")
    print()

    # --- the trade the user flagged: power up, T/W down
    print("=== T/W against burst power per stage (drag 480 fixed) ===\n")
    print(f"{'cap W':>7} {'T_static':>9} {'P_elec':>8} {'I':>6} {'Ah':>6} "
          f"{'kg':>6} {'AUW':>6} {'T/W':>6} {'T480':>7}")
    table = []
    pitches, va_ref = S.design_pitches()
    for cap in (2220.0, 2442.0, 2664.0, 2886.0, 3108.0):
        # `cap` is ELECTRICAL at the motor terminals, which is the owner's
        # specification. `duct_point` caps SHAFT power, so the value handed over
        # must be converted. Passing the electrical number straight through let
        # this table run each motor at 3,120 W electrical (2,664/0.8536) while
        # the row label said 2,664 -- and it disagreed with the headline 480 km/h
        # figure computed through the converted cap.
        shaft_cap = cap * ETA_MOTOR * ETA_ESC
        p_st = S.duct_point(1.02, 0.0, pitches, va_ref, power_cap=shaft_cap)
        p_48 = S.duct_point(1.02, 480.0 / 3.6, pitches, va_ref,
                            power_cap=shaft_cap)
        ps = S.N_DUCTS * sum(s["P"] for s in p_st["stages"].values())
        pe = ps / (ETA_MOTOR * ETA_ESC)
        e = ah_for_power(pe)
        mass = M_FIXED + (e["ah"] * CELLS * V_CELL_NOM) / SPECIFIC_ENERGY
        t_s = S.N_DUCTS * p_st["thrust"]
        tw = t_s / (mass * G)
        print(f"{cap:>7.0f} {t_s:>9.2f} {pe:>8.0f} {e['i']:>6.0f} "
              f"{e['ah']:>6.2f} {mass - M_FIXED:>6.3f} {mass:>6.3f} "
              f"{tw:>6.2f} {S.N_DUCTS * p_48['thrust']:>7.2f}")
        table.append(dict(cap_electrical=cap, cap_shaft=shaft_cap,
                          thrust_static=t_s, p_elec=pe, i=e["i"],
                          ah=e["ah"], pack_kg=mass - M_FIXED, auw=mass, tw=tw,
                          thrust_480=S.N_DUCTS * p_48["thrust"]))
    print()

    # --- energy vs current: which one sizes the pack
    print("=== current-bound or energy-bound? ===\n")
    i_b = rows["480 km/h"]["elec"]["i"]
    for minutes in (1.0, 2.0, 4.0):
        wh = rows["480 km/h"]["p_elec"] * minutes / 60.0
        print(f"sprint {minutes:>4.1f} min -> {wh:7.1f} Wh "
              f"= {wh / (CELLS * V_CELL_NOM):5.2f} Ah;  current needs "
              f"{i_b / C_RATING:5.2f} Ah")
    print()

    print("=== gates ===\n")
    checks = []
    st, q48 = rows["static"], rows["480 km/h"]
    checks.append(("static pack closure is feasible", st["elec"]["feasible"],
                   "ok" if st["elec"]["feasible"] else "no real root"))
    checks.append(("480 km/h pack closure is feasible", q48["elec"]["feasible"],
                   "ok" if q48["elec"]["feasible"] else "no real root"))
    vc = q48["elec"]["v_term"] / CELLS if q48["elec"]["feasible"] else 0.0
    checks.append(("terminal voltage >= 3.3 V/cell at burst", vc >= 3.30,
                   f"{vc:.2f} V/cell"))
    checks.append(("static T/W >= 2.0", st["tw"] >= 2.0, f"{st['tw']:.2f}"))
    checks.append(("thrust at 480 km/h covers drag",
                   q48["thrust_total"] >= S.DRAG_480,
                   f"{q48['thrust_total']:.2f} vs {S.DRAG_480:.2f} N"))

    ok = True
    for name, passed, val in checks:
        print(f"[{'PASS' if passed else 'FAIL'}] {name}  ({val})")
        ok = ok and passed

    def clean(d):
        return dict(v0=d["v0"], gamma=d["gamma"],
                    thrust_total=d["thrust_total"],
                    p_shaft_total=d["p_shaft_total"], p_elec=d["p_elec"],
                    auw=d["auw"], tw=d["tw"], pack_wh=d["pack_wh"],
                    pack_kg=d["pack_kg"],
                    rpm={str(k): v for k, v in d["rpm"].items()},
                    validity=d["p"]["validity"],
                    elec={k: (None if isinstance(v, float) and
                              not math.isfinite(v) else v)
                          for k, v in d["elec"].items()})

    out = dict(assumptions=dict(cells=CELLS, v_cell_nom=V_CELL_NOM,
                                v_cell_full=V_CELL_FULL,
                                r_cell_ref=R_CELL_REF, ah_ref=AH_REF,
                                r_wire=R_WIRE,
                                specific_energy=SPECIFIC_ENERGY,
                                c_rating=C_RATING, eta_motor=ETA_MOTOR,
                                eta_esc=ETA_ESC, m_fixed=M_FIXED),
               points={k: clean(v) for k, v in rows.items()},
               cap_table=table,
               checks=[(n, bool(p), v) for n, p, v in checks], ok=bool(ok))
    json.dump(out, open("power_closure.json", "w"), indent=1)
    print("\nwrote power_closure.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
