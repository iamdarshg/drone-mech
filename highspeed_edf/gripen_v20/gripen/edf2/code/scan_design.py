"""Where should the blade pitch be cut, and how is the work shared?

Two things this scan exists to settle, both raised by reading the 480 km/h row:

  * stage 3 was producing -771 W while stage 1 carried 5 kW. A series duct at
    one incidence cannot do that unless the stages were designed backwards.
  * 5 kW through one stage at 350 km/h is not a design, it is a stall.

Pitch is cut at ONE flow speed and frozen, so the design point is the single
decision that fixes the whole envelope. This reports both ends for each cut.

The momentum bound is computed without the blade element model at all: a disk of
area A in a stream at V0 making thrust T needs vi from T = 2*rho*A*vi*(V0+vi)
and costs P = T*(V0+vi). If that exceeds the electrical envelope, no blade can
do it and the requirement is what fails, not the design.
"""

import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import staged_blades as S            # noqa: E402
import edf_common as C               # noqa: E402

N = 60
N_DUCTS = 2


def momentum_bound(T_per_duct, V0, D=S.D_ROTOR, r_hub=S.R_HUB):
    """Lowest possible shaft power to make T_per_duct at V0 (actuator disk)."""
    A = math.pi * ((D / 2) ** 2 - r_hub ** 2)
    k = T_per_duct / (2.0 * C.RHO * A)
    vi = (-V0 + math.sqrt(V0 * V0 + 4.0 * k)) / 2.0
    return dict(vi=vi, P=T_per_duct * (V0 + vi), A=A,
                Vj=V0 + 2.0 * vi, mdot=C.RHO * A * (V0 + vi))


def main():
    print("=" * 96)
    print("1. MOMENTUM BOUND - what power is physically needed to reach 480 km/h")
    print("=" * 96)
    V0_480 = 480 / 3.6
    T_total = S.DRAG_480
    T_per_duct = T_total / N_DUCTS
    b = momentum_bound(T_per_duct, V0_480)
    print("disc area per duct      {:.2f} cm2   (D {:.1f} mm, hub {:.1f} mm)".format(
        b["A"] * 1e4, S.D_ROTOR * 1000, S.R_HUB * 2 * 1000))
    print("thrust needed           {:.2f} N total, {:.2f} N per duct".format(
        T_total, T_per_duct))
    print("induced velocity        {:.2f} m/s".format(b["vi"]))
    print("exit velocity           {:.2f} m/s   (M {:.3f})".format(
        b["Vj"], b["Vj"] / C.A_SOUND))
    print("minimum shaft power     {:.0f} W   ({:.2f} kW)".format(
        b["P"] * N_DUCTS, b["P"] * N_DUCTS / 1000))
    print("electrical nominal      {:.0f} W   ({:.2f} kW)".format(
        S.P_NOMINAL_W, S.P_NOMINAL_W / 1000))
    print("electrical burst        {:.0f} W   ({:.2f} kW)".format(
        S.P_BURST_W, S.P_BURST_W / 1000))
    margin = S.P_BURST_W / (b["P"] * N_DUCTS)
    verdict = "FEASIBLE" if margin > 1.0 else "NOT FEASIBLE at this disk area"
    print("burst / required        {:.2f}x   -> {}".format(margin, verdict))

    print()
    print("=" * 96)
    print("2. DESIGN-POINT SCAN - cut pitch at each Va, freeze, run the envelope")
    print("=" * 96)
    print("{:>6} {:>9} {:>7} {:>7} {:>11} {:>11} {:>10} {:>6}  {}".format(
        "Va_dsn", "T_stat", "T@350", "T@480", "P@350_1", "P@480_1",
        "stg3@480", "rpm", "solidity"))
    best = None
    for va_dsn in (110.0, 120.0, 130.0, 140.0, 150.0):
        pitches = S.design_pitches(Va=va_dsn, n=N)
        stat, _ = S.best_point(0.0, pitches, N)
        mid, _ = S.best_point(350 / 3.6, pitches, N)
        fast, _ = S.best_point(V0_480, pitches, N)
        if stat is None or fast is None or mid is None:
            print("{:6.0f}  no valid operating point".format(va_dsn))
            continue
        sg = [round(S.solidity(S.STAGE_BLADES[k], pitches[k], N), 3) for k in (1, 2, 3)]
        print("{:6.0f} {:9.2f} {:7.2f} {:7.2f} {:11.0f} {:11.0f} {:10.2f} {:6.0f}  {}".format(
            va_dsn, stat["thrust"], mid["thrust"], fast["thrust"],
            mid["P"], fast["P"], fast["stages"][3]["T"], fast["rpm"], sg))
        tot = fast["thrust"] * N_DUCTS
        if best is None or tot > best[1]:
            best = (va_dsn, tot, fast, stat, mid)

    if best:
        va_dsn, tot, fast, stat, mid = best
        print()
        print("best cut: Va_design {:.0f} m/s -> {:.2f} N total at 480 km/h "
              "(needs {:.2f} N)".format(va_dsn, tot, S.DRAG_480))
        print("  static   {:7.2f} N total, {:6.2f} kW".format(
            stat["thrust"] * N_DUCTS, stat["P"] * N_DUCTS / 1000))
        print("  350 km/h {:7.2f} N total, {:6.2f} kW, rpm {:.0f}".format(
            mid["thrust"] * N_DUCTS, mid["P"] * N_DUCTS / 1000, mid["rpm"]))
        print("  480 km/h {:7.2f} N total, {:6.2f} kW, rpm {:.0f}, exit M {:.3f}".format(
            fast["thrust"] * N_DUCTS, fast["P"] * N_DUCTS / 1000,
            fast["rpm"], fast["exit_mach"]))
        for k in sorted(fast["stages"]):
            s = fast["stages"][k]
            print("    stage {}: T {:+7.2f} N  P {:7.0f} W  alpha {:+.2f}/{:+.2f}".format(
                k, s["T"], s["P"], s["alpha_root"], s["alpha_tip"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())