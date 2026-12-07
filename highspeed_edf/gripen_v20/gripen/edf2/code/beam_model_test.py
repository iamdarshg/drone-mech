"""Self-test for beam_model.py against the reference flutter table.

The gate is exact reproduction, not approximate: the reference values in
struct/summary.json came from this same mathematics, so any disagreement means
the port changed something. Tolerances are 1e-6 relative because the two
implementations should be bit-identical up to summation order.

Three things this caught during the port, each of which looked like a result:
  1. numpy.linalg.eigh has no generalized overload. The reference uses
     scipy.linalg.eigh(K, M); numpy raises AttributeError on the second arg.
  2. naca_contour takes an ABSOLUTE thickness, not a t/c ratio. Feeding the
     measured `thick` (metres) straight through as t/c made every section 2.3x
     too thin, Ix 5.4x too small, and the fin modes 25.8/40.9 Hz instead of
     85.9/141.4 Hz -- a 3.3x error in flutter speed with no error message.
  3. The k-method formulation. B = rho*A + (k^2/b^2)*M scales lambda by
     (b/k)^2, flipping the sign of g and mis-scaling V. The correct form is
     M + rho*(b^2/k^2)*A. Wrong form: no crossings found at all.
"""

import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import beam_model as B

REF = {
    # component: (V_flutter, V_divergence, b_ref, [f1, f2])
    "wing": (192.63819255541097, 360.7845083972782, 0.5 * 0.42, (96.25266183550526, 161.27651041348878)),
    "canard": (393.0893684497256, 670.0432379673637, 0.5 * 0.18, (261.9750099152898, 532.9195706929338)),
    "fin": (147.4237782319108, 266.9072999162781, 0.5 * 0.30, (85.93304039870448, 141.3853662810974)),
}
AXIS = {"wing": "z", "canard": "z", "fin": "y"}
T_WALL = 0.99e-3
RHO_SHELL = 1240.0
E_PLA = 3.5e9
G_PLA = 3.5e9 / 2.7
EAF = 0.45
VMAX_REF = 75.0


def component_table(gm, name):
    st = gm[name]
    ax = AXIS[name]
    s = np.array([[r[ax], r["chord"], r["thick"]] for r in st])
    s = s[np.argsort(s[:, 0])]
    return s[:, 0], s[:, 1], s[:, 2]


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    gm = json.load(open(os.path.join(here, "..", "data", "geometry_measured.json")))
    checks = []
    results = {}

    for nm in ("wing", "canard", "fin"):
        x, c, tmax = component_table(gm, nm)
        props = [B.section_props(ci, ti, T_WALL) for ci, ti in zip(c, tmax)]
        ix = np.array([p["Ix"] for p in props])
        jj = np.array([p["J"] for p in props])
        area = np.array([p["A_shell"] for p in props])
        m = area * RHO_SHELL
        ip = m * (0.25 * c) ** 2

        K, M = B.beam_matrices(x, E_PLA * ix, G_PLA * jj, m, ip)
        f, phis = B.beam_modes(K, M, 2)
        Kq, Mq = B.modal_matrices(K, M, phis)
        hm = [lambda yy, i=i: -np.interp(yy, x, phis[0::3, i]) for i in range(2)]
        am = [lambda yy, i=i: np.interp(yy, x, phis[2::3, i]) for i in range(2)]

        vf_exp, vd_exp, b_ref, f_exp = REF[nm]

        # 1-2: in-vacuo modes
        for i in (0, 1):
            d = abs(f[i] - f_exp[i]) / f_exp[i]
            checks.append((f"{nm} mode {i+1} {f[i]:.4f} Hz", d < 1e-6, f"rel err {d:.2e}"))

        # 3: divergence, which exercises steady_aero and the determinant route
        vd, _q = B.divergence(Kq, B.steady_aero(x, c, EAF, hm, am))
        d = abs(vd - vd_exp) / vd_exp
        checks.append((f"{nm} V_divergence {vd:.4f} m/s", d < 1e-6, f"rel err {d:.2e}"))

        # 4: flutter speed from the k-method sweep
        tab = B.vg_sweep(Kq, Mq, x, c, EAF, hm, am, b_ref, nk=700,
                         kmin=2e-3, kmax=1.5)
        vf = None
        for j in range(2):
            r = B.first_crossing(tab, f[j], ftol=0.35, Vmin=2.0, Vmax=400.0)
            if r and (vf is None or r["V"] < vf):
                vf = r["V"]
        ok = vf is not None and abs(vf - vf_exp) / vf_exp < 1e-6
        checks.append((f"{nm} V_flutter {vf if vf else float('nan'):.4f} m/s", ok,
                       f"expected {vf_exp:.4f}"))

        # 5: the reported flutter ratio, which is what the reports quote
        ratio = vf / VMAX_REF if vf else float("nan")
        exp_ratio = vf_exp / VMAX_REF
        d = abs(ratio - exp_ratio) / exp_ratio
        checks.append((f"{nm} flutter_ratio {ratio:.4f}", d < 1e-6, f"expected {exp_ratio:.4f}"))

        results[nm] = dict(modes_Hz=f.tolist(), V_flutter=float(vf) if vf else None,
                           V_divergence=float(vd), flutter_ratio=float(ratio),
                           b_ref=b_ref, eaf=EAF)

    # 6: Theodorsen must approach the k -> infinity limit of 0.5, and be causal
    c_hi = B.theodorsen_C(500.0)
    checks.append(("Theodorsen C(k->inf) -> 0.5", abs(abs(c_hi) - 0.5) < 0.02,
                   f"|C| = {abs(c_hi):.4f}"))
    c_lo = B.theodorsen_C(1e-6)
    checks.append(("Theodorsen C(k->0) -> 1 - i*small", abs(c_lo.real - 1.0) < 0.05,
                   f"C = {c_lo:.4f}"))

    # 7: the unbonded-seam penalty must be large. If J_open were close to J the
    #    glue-line warning in the reports would be meaningless.
    p = B.section_props(0.4299, 0.0088, T_WALL)
    ratio = p["J_open"] / p["J"]
    checks.append(("closed cell beats open seam by >100x", ratio < 1e-2,
                   f"J_open/J = {ratio:.2e}"))

    # 8: the cheapest wrong formulation must actually fail, so the gate has
    #    teeth. Using B = rho*A + (k^2/b^2)*M finds no crossing at all.
    x, c, tmax = component_table(gm, "fin")
    props = [B.section_props(ci, ti, T_WALL) for ci, ti in zip(c, tmax)]
    ix = np.array([p["Ix"] for p in props])
    jj = np.array([p["J"] for p in props])
    area = np.array([p["A_shell"] for p in props])
    m = area * RHO_SHELL
    ip = m * (0.25 * c) ** 2
    K, M = B.beam_matrices(x, E_PLA * ix, G_PLA * jj, m, ip)
    f2, ph2 = B.beam_modes(K, M, 2)
    Kq2, Mq2 = B.modal_matrices(K, M, ph2)
    hm2 = [lambda yy, i=i: -np.interp(yy, x, ph2[0::3, i]) for i in range(2)]
    am2 = [lambda yy, i=i: np.interp(yy, x, ph2[2::3, i]) for i in range(2)]
    b_ref = 0.15
    wrong_rows = []
    for k in np.geomspace(2e-3, 1.5, 200):
        A = B.generalised_aero(k, x, c, EAF, hm2, am2)
        Bm = RHO_SHELL * A + (k**2 / b_ref**2) * Mq2
        lam = np.linalg.eigvals(np.linalg.solve(Bm, Kq2))
        lam = lam[np.isfinite(lam) & (np.real(lam) > 0)]
        om = np.sqrt(np.real(lam))
        # one row PER ROOT, not one row per k: np.array would build a ragged
        # object array when the root count changes, which is what happened.
        for i in range(lam.size):
            wrong_rows.append((k, om[i] * b_ref / k,
                               om[i] / (2 * np.pi),
                               -np.imag(lam[i]) / np.real(lam[i])))
    tab_w = np.array(wrong_rows)
    wrong_hit = None
    for j in range(2):
        r = B.first_crossing(tab_w, f2[j], ftol=0.35, Vmin=2.0, Vmax=400.0)
        if r and (wrong_hit is None or r["V"] < wrong_hit):
            wrong_hit = r["V"]
    checks.append(("wrong B = rho*A + (k^2/b^2)*M finds NO flutter", wrong_hit is None,
                   f"found {wrong_hit}" if wrong_hit else "no crossing, as expected"))

    npass = sum(1 for _n, ok, _d in checks if ok)
    print("beam_model self-test: %d/%d" % (npass, len(checks)))
    for name, ok, detail in checks:
        print("  %-52s %s  %s" % (name, "PASS" if ok else "FAIL", detail))

    out = os.path.join(here, "beam_model_test.json")
    json.dump(dict(checks=[dict(name=n, ok=bool(o), detail=d) for n, o, d in checks],
                   passed=npass, total=len(checks), components=results,
                   tolerance="1e-6 relative against struct/summary.json"),
              open(out, "w"), indent=1)
    print("\nwrote %s" % out)
    return 0 if npass == len(checks) else 1


if __name__ == "__main__":
    sys.exit(main())