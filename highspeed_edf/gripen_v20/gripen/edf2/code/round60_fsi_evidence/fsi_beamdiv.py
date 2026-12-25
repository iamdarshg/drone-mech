import json, os, sys
import numpy as np
EDF2 = r"D:\ep-audit-evidence\push\drone-mech\highspeed_edf\gripen_v20\gripen\edf2"
OUT = r"D:\ep-audit-evidence\fsi-round60"
sys.path.insert(0, os.path.join(EDF2, "code"))
import beam_model as B

d = json.load(open(os.path.join(OUT, "fsi_beam60.json")))
st = d["stations"]
x = np.array([s["z"] for s in st]); c = np.array([s["chord"] for s in st])
tmax = np.array([s["tmax"] for s in st]); EI = np.array([s["EI"] for s in st])
GJ = np.array([s["GJ"] for s in st]); m = np.array([s["m"] for s in st])
Ip = m * (0.25 * c) ** 2
K, M = B.beam_matrices(x, EI, GJ, m, Ip)
f, phis = B.beam_modes(K, M, 4)
Kq, Mq = B.modal_matrices(K, M, phis)
hm = [lambda yy, i=i: -np.interp(yy, x, phis[0::3, i]) for i in range(4)]
am = [lambda yy, i=i: np.interp(yy, x, phis[2::3, i]) for i in range(4)]
EAF = 0.45
A0 = B.steady_aero(x, c, EAF, hm[:2], am[:2])
vd, qd = B.divergence(Kq[:2, :2], A0)
V0 = 480.0 / 3.6
print("compliant wing beam modes (4):", np.round(f, 3))
print("divergence speed %.3f m/s = %.4fx 480 km/h; q_div %.1f Pa" % (vd, vd / V0, qd))
# flutter k-method candidate + residual, reported as UNQUALIFIED diagnostic only
b_ref = 0.5 * float(np.mean(c))
tab = B.vg_sweep(Kq[:2, :2], Mq[:2, :2], x, c, EAF, hm[:2], am[:2], b_ref, nk=700, kmin=2e-3, kmax=1.5)
vf = None; sel = None
for j in range(2):
    r = B.first_crossing(tab, f[j], ftol=0.35, Vmin=2.0, Vmax=400.0)
    if r and (vf is None or r["V"] < vf):
        vf = r["V"]; sel = r
res = B.flutter_residual(vf, sel["f"], Kq[:2, :2], Mq[:2, :2], x, c, EAF, hm[:2], am[:2], b_ref) if vf else None
print("k-method crossing candidate V=%.3f m/s, f=%.2f Hz, residual=%.3e (bar 1e-3) => qualified=%s" % (
    vf, sel["f"], res, bool(res is not None and res < 1e-3)))
json.dump(dict(modes_hz=[float(v) for v in f], divergence_mps=float(vd),
               divergence_ratio_vs_480=float(vd / V0), divergence_q_pa=float(qd),
               eaf=EAF, b_ref=float(b_ref), n_stations=int(len(x)),
               k_method_candidate_mps=float(vf) if vf else None,
               k_method_candidate_hz=float(sel["f"]) if sel else None,
               k_method_residual=float(res) if res is not None else None,
               residual_bar=1e-3,
               qualified_flutter=False,
               note="steady divergence from the beam module's own steady_aero; k-method crossing is an unqualified diagnostic (residual far above 1e-3 bar) and must not be quoted as a flutter margin"),
          open(os.path.join(OUT, "fsi_beamdiv.json"), "w"), indent=1)
