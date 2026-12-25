#!/usr/bin/env python3
"""Round 60 FSI, geometry-consistent wing: planform + thickness measured from the
CFD wall extraction (same 1.35 m compliant STL as the CFD mesh) instead of the
scaled 1.596 m v6 measured table.  Everything else identical to fsi_beam60.py.
Writes fsi_beam60b.json.
"""
import json, os, sys
import numpy as np

EDF2 = r"D:\ep-audit-evidence\push\drone-mech\highspeed_edf\gripen_v20\gripen\edf2"
OUT = r"D:\ep-audit-evidence\fsi-round60"
sys.path.insert(0, os.path.join(EDF2, "code"))
import beam_model as B

T_WALL = 0.99e-3
RHO_SHELL = 1240.0
E_PLA = 3.5e9
G_PLA = 3.5e9 / 2.7
RHO_AIR = 1.225
V0 = 480.0 / 3.6
Q = 0.5 * RHO_AIR * V0 * V0
EA_FRAC = 0.45

d = np.load(os.path.join(OUT, "wallextract.npz"))
cent, Sf, area, p = d["cent"], d["Sf"], d["area"], d["p"]
F = RHO_AIR * p[:, None] * Sf
x, y, z = cent[:, 0], cent[:, 1], cent[:, 2]
wing_faces = (np.abs(z) > 0.075) & (x > 0.02) & (x < 0.50) & (y < 0.02)
zroot = 0.088
wp = wing_faces & (z > 0) & (z >= zroot)
wm = wing_faces & (np.abs(z) >= zroot)
print("wing faces |z|>=%.4f: %d (both) ; z>0: %d ; area z>0 %.5f m2" % (
    zroot, int(wm.sum()), int(wp.sum()), float(area[wp].sum())))

# 21 station bins between root and tip
edges = np.linspace(zroot, 0.359434, 22)
st = []
for a, b in zip(edges[:-1], edges[1:]):
    mb = wp & (z >= a) & (z < b)
    if mb.sum() < 20:
        continue
    x0, x1 = x[mb].min(), x[mb].max()
    y0, y1 = y[mb].min(), y[mb].max()
    st.append(dict(z=0.5 * (a + b), le=float(x0), te=float(x1), chord=float(x1 - x0),
                   tmax=float(y1 - y0), ymid=float(0.5 * (y0 + y1))))
z_full = np.array([s["z"] for s in st])
le_x = np.array([s["le"] for s in st])
c = np.array([s["chord"] for s in st])
tmax = np.array([s["tmax"] for s in st])
y_mid = np.array([s["ymid"] for s in st])
te_x = le_x + c
ROOT_Z = float(z_full[0])
print("CFD-derived stations: %d ; z %.4f..%.4f ; chord %.4f..%.4f ; tmax %.4f..%.4f" % (
    len(z_full), z_full[0], z_full[-1], c[0], c[-1], tmax[0], tmax[-1]))

props = [B.section_props(ci, ti, T_WALL) for ci, ti in zip(c, tmax)]
Ix = np.array([q["Ix"] for q in props])
J = np.array([q["J"] for q in props])
A_shell = np.array([q["A_shell"] for q in props])
m = A_shell * RHO_SHELL
Ip = m * (0.25 * c) ** 2
EI = E_PLA * Ix
GJ = G_PLA * J
K, M = B.beam_matrices(z_full, EI, GJ, m, Ip)
f, phis = B.beam_modes(K, M, 4)
Kq, Mq = B.modal_matrices(K, M, phis)
print("modes (CFD-geometry beam):", np.round(f, 3), "Hz")

# strips matching the same edges for load mapping
edges2 = np.empty(len(z_full) + 1)
edges2[1:-1] = 0.5 * (z_full[:-1] + z_full[1:])
edges2[0] = zroot
edges2[-1] = z_full[-1] + 0.004
q_down = np.zeros(len(z_full)); mz = np.zeros(len(z_full)); cp_x = []
strip_rows = []
for i in range(len(z_full)):
    a, b = edges2[i], edges2[i + 1]
    mb = wp & (z >= a) & (z <= b)
    if mb.sum() == 0:
        strip_rows.append(dict(z=float(z_full[i]), n=0)); cp_x.append(None); continue
    dz = b - a
    x_ea = le_x[i] + EA_FRAC * c[i]
    y_ea = y_mid[i]
    Fb = F[mb].sum(0)
    Mz = float(np.sum((x[mb] - x_ea) * F[mb, 1] - (y[mb] - y_ea) * F[mb, 0]))
    q_down[i] = -Fb[1] / dz
    mz[i] = Mz / dz
    cp_x.append(float(np.sum(x[mb] * F[mb, 1]) / Fb[1]) if abs(Fb[1]) > 1e-9 else None)
    strip_rows.append(dict(z=float(z_full[i]), z0=float(round(a, 4)), z1=float(round(b, 4)),
                           n=int(mb.sum()), chord=float(c[i]), x_ea=float(x_ea), y_ea=float(y_ea),
                           Fx=float(Fb[0]), Fy=float(Fb[1]), Fz=float(Fb[2]), Mz=float(Mz),
                           q_down=float(q_down[i]), mz=float(mz[i])))
res = B.solve_beam(z_full, EI, GJ, m, Ip, q_down, mz)
w = res["w"]; th = res["theta"]; ph = res["phi"]
dzs = np.diff(edges2)
Mroot = float(np.sum(q_down * dzs * (z_full - ROOT_Z)))
print("total wing z>0: Fy=%.3f N (both %.3f) Fx=%.3f (both %.3f)" % (
    F[wp, 1].sum(), 2 * F[wp, 1].sum(), F[wp, 0].sum(), 2 * F[wp, 0].sum()))
print("root bending by strip integration: %.4f N.m (both %.4f)" % (Mroot, 2 * Mroot))
print("FE root: shear %.3f N bending %.4f N.m torque %.4f N.m" % (
    res["reaction_shear_N"], res["reaction_bending_Nm"], res["reaction_torque_Nm"]))
print("tip deflection %.4f mm ; tip twist %.3f deg ; tip slope %.5f rad" % (
    w[-1] * 1e3, np.degrees(ph[-1]), th[-1]))

# divergence + unqualified k-method candidate (same conventions as fsi_beamdiv.py)
hm = [lambda yy, i=i: -np.interp(yy, z_full, phis[0::3, i]) for i in range(4)]
am = [lambda yy, i=i: np.interp(yy, z_full, phis[2::3, i]) for i in range(4)]
A0 = B.steady_aero(z_full, c, EA_FRAC, hm[:2], am[:2])
vd, qd = B.divergence(Kq[:2, :2], A0)
b_ref = 0.5 * float(np.mean(c))
tab = B.vg_sweep(Kq[:2, :2], Mq[:2, :2], z_full, c, EA_FRAC, hm[:2], am[:2], b_ref,
                 nk=700, kmin=2e-3, kmax=1.5)
vf = None; sel = None
for j in range(2):
    r = B.first_crossing(tab, f[j], ftol=0.35, Vmin=2.0, Vmax=400.0)
    if r and (vf is None or r["V"] < vf):
        vf = r["V"]; sel = r
resid = B.flutter_residual(vf, sel["f"], Kq[:2, :2], Mq[:2, :2], z_full, c, EA_FRAC, hm[:2], am[:2], b_ref) if vf else None
print("divergence %.3f m/s = %.3fx 480 km/h ; q_div %.1f Pa" % (vd, vd / V0, qd))
print("k-method candidate V=%.3f m/s f=%.2f Hz residual=%.3e qualified=%s" % (
    vf, sel["f"], resid, bool(resid is not None and resid < 1e-3)))

json.dump(dict(
    scale="CFD geometry (1.35 m compliant STL), wing planform/thickness measured from wr480_sa wall faces",
    root_z=ROOT_Z, t_wall=T_WALL, rho_shell=RHO_SHELL, E=E_PLA, G=G_PLA,
    v=V0, q=Q, rho_air=RHO_AIR, ea_frac=EA_FRAC,
    stations=[dict(z=float(z_full[i]), chord=float(c[i]), tmax=float(tmax[i]),
                   le_x=float(le_x[i]), te_x=float(te_x[i]), y_mid=float(y_mid[i]),
                   Ix=float(Ix[i]), J=float(J[i]), A_shell=float(A_shell[i]),
                   m=float(m[i]), EI=float(EI[i]), GJ=float(GJ[i])) for i in range(len(z_full))],
    modes_hz=[float(v) for v in f],
    strip_rows=strip_rows, strip_edges=[float(v) for v in edges2],
    cp_x=[None if v is None else float(v) for v in cp_x],
    q_down=[float(v) for v in q_down], mz=[float(v) for v in mz],
    static=dict(w=[float(v) for v in w], theta=[float(v) for v in th], phi=[float(v) for v in ph],
                reaction_shear_N=res["reaction_shear_N"], reaction_bending_Nm=res["reaction_bending_Nm"],
                reaction_torque_Nm=res["reaction_torque_Nm"], tip_w_mm=float(w[-1] * 1e3),
                tip_phi_deg=float(np.degrees(ph[-1])), tip_theta=float(th[-1])),
    divergence_mps=float(vd), divergence_ratio_vs_480=float(vd / V0), divergence_q_pa=float(qd),
    k_method_candidate_mps=float(vf) if vf else None,
    k_method_candidate_hz=float(sel["f"]) if sel else None,
    k_method_residual=float(resid) if resid is not None else None,
    residual_bar=1e-3, qualified_flutter=False,
    root_bending_strip_Nm=float(Mroot),
), open(os.path.join(OUT, "fsi_beam60b.json"), "w"), indent=1)
print("wrote fsi_beam60b.json")
