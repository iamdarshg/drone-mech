#!/usr/bin/env python3
"""Round 60 FSI: compliant-wing structural model + CFD load mapping.

Reads:
  D:/ep-audit-evidence/fsi-round60/wallextract.npz   (validated CFD wall faces, wr480_sa, 800)
  edf2/data/geometry_measured.json                   (1.596 m body stations, measured)
  edf2/code/beam_model.py                            (Hermite beam FE + NACA section props)

Builds the 1.35 m R-01-compliant wing (uniform scale 0.845758677 of the 1.596 m body),
computes modes and the static response to the CFD spanwise load.
Writes fsi_beam60.json.
"""
import json, os, sys
import numpy as np

EDF2 = r"D:\ep-audit-evidence\push\drone-mech\highspeed_edf\gripen_v20\gripen\edf2"
OUT = r"D:\ep-audit-evidence\fsi-round60"
sys.path.insert(0, os.path.join(EDF2, "code"))
import beam_model as B

SCALE = 0.845758677   # ROUND59-FINAL: compliant 1.35 m solid is a uniform scale of the 1.596 m body
T_WALL = 0.99e-3      # accepted shell thickness (beam_model_test.T_WALL)
RHO_SHELL = 1240.0
E_PLA = 3.5e9
G_PLA = 3.5e9 / 2.7
RHO_AIR = 1.225
V0 = 480.0 / 3.6
Q = 0.5 * RHO_AIR * V0 * V0

gm = json.load(open(os.path.join(EDF2, "data", "geometry_measured.json")))
wing = sorted(gm["wing"], key=lambda r: r["z"])
z_full = np.array([r["z"] for r in wing]) * SCALE
c = np.array([r["chord"] for r in wing]) * SCALE
tmax = np.array([r["thick"] for r in wing]) * SCALE
le_x = np.array([r["le_x"] for r in wing]) * SCALE
te_x = np.array([r["te_x"] for r in wing]) * SCALE
y_mid = 0.5 * np.array([r["y_min"] + r["y_max"] for r in wing]) * SCALE
print("compliant wing stations: z %.4f..%.4f  chord %.4f..%.4f  tmax %.4f..%.4f" % (
    z_full[0], z_full[-1], c[0], c[-1], tmax[0], tmax[-1]))
ROOT_Z = float(z_full[0])

# ---- structural model (same construction as beam_model_test.py for the wing) ----
props = [B.section_props(ci, ti, T_WALL) for ci, ti in zip(c, tmax)]
Ix = np.array([p["Ix"] for p in props])
J = np.array([p["J"] for p in props])
A_shell = np.array([p["A_shell"] for p in props])
m = A_shell * RHO_SHELL
Ip = m * (0.25 * c) ** 2
EI = E_PLA * Ix
GJ = G_PLA * J
K, M = B.beam_matrices(z_full, EI, GJ, m, Ip)
f, phis = B.beam_modes(K, M, 4)
print("compliant wing in-vacuo modes (beam FE):", np.round(f, 3), "Hz")

# ---- load extraction from CFD wall faces ----
d = np.load(os.path.join(OUT, "wallextract.npz"))
cent, Sf, area, p, U = d["cent"], d["Sf"], d["area"], d["p"], d["U"]
F = RHO_AIR * p[:, None] * Sf
x, y, z = cent[:, 0], cent[:, 1], cent[:, 2]
wing_faces = (np.abs(z) > 0.075) & (x > 0.02) & (x < 0.50) & (y < 0.02)
zroot = z_full[0]
wm = wing_faces & (np.abs(z) >= zroot)
wp = wing_faces & (z > 0)
print("wing faces (|z|>=%.4f): %d ; excluded inner ring (0.075..zroot): %d" % (
    zroot, int(wm.sum()), int((wing_faces & (np.abs(z) < zroot)).sum())))
print("wing faces z>0:", int(wp.sum()), " area", float(area[wp].sum()))

# span strips on the beam stations
zq = np.linspace(ROOT_Z, z_full[-1], len(z_full))
# actually use measured stations directly as the beam nodes; strip boundaries at midpoints
edges = np.empty(len(z_full) + 1)
edges[1:-1] = 0.5 * (z_full[:-1] + z_full[1:])
edges[0] = zroot
edges[-1] = z_full[-1] + 0.004
EA_FRAC = 0.45   # beam_model EAF: elastic axis at 45% chord (a = 2*0.45-1 = -0.1)
CP_ROWS = []
q_down = np.zeros(len(z_full))     # N/m, positive = downward (-y)
mz = np.zeros(len(z_full))         # N.m/m, positive = right-hand about +z
strip_rows = []
for i in range(len(z_full)):
    a, b = edges[i], edges[i + 1]
    mb = wp & (z >= a) & (z <= b)
    if mb.sum() == 0:
        strip_rows.append(dict(z=float(z_full[i]), n=0)); continue
    dz = b - a
    x_ea = le_x[i] + EA_FRAC * c[i]
    y_ea = y_mid[i]
    Fb = F[mb].sum(0)
    rx = x[mb] - x_ea
    ry = y[mb] - y_ea
    Mz = float(np.sum(rx * F[mb, 1] - ry * F[mb, 0]))
    # centre of pressure of the vertical force on this strip
    x_cp = float(np.sum(x[mb] * F[mb, 1]) / Fb[1]) if abs(Fb[1]) > 1e-9 else None
    CP_ROWS.append(x_cp)
    # mean pressure top vs bottom using local mid line
    top = p[mb][y[mb] > y_ea]
    bot = p[mb][y[mb] <= y_ea]
    strip_rows.append(dict(z=float(z_full[i]), z0=float(round(a, 4)), z1=float(round(b, 4)),
                           n=int(mb.sum()), chord=float(c[i]), x_ea=float(x_ea), y_ea=float(y_ea),
                           Fx=float(Fb[0]), Fy=float(Fb[1]), Fz=float(Fb[2]),
                           Mz=float(Mz), p_top=float(top.mean()) if top.size else None,
                           p_bot=float(bot.mean()) if bot.size else None,
                           area=float(area[mb].sum())))
    q_down[i] = -Fb[1] / dz
    mz[i] = Mz / dz
    print("z=%.3f..%.3f n=%4d  Fy=%7.3f  q_down=%7.2f N/m  Mz=%7.4f Nm/m  p_top=%7.1f p_bot=%7.1f" % (
        a, b, mb.sum(), Fb[1], q_down[i], mz[i],
        strip_rows[-1]["p_top"] if strip_rows[-1]["p_top"] is not None else float("nan"),
        strip_rows[-1]["p_bot"] if strip_rows[-1]["p_bot"] is not None else float("nan")))

print("total wing z>0: Fy=%.3f N (both wings %.3f), Fx=%.3f (both %.3f), Fz=%.3f" % (
    F[wp, 1].sum(), 2 * F[wp, 1].sum(), F[wp, 0].sum(), 2 * F[wp, 0].sum(), F[wp, 2].sum()))
dz_strip = np.diff(edges)
Mroot_strip = float(np.sum(q_down * dz_strip * (z_full - ROOT_Z)))
print("root bending moment by strip integration: %.4f N.m (both wings %.4f)" % (
    Mroot_strip, 2 * Mroot_strip))
print("mean centre-of-pressure x (load-weighted over wing) = %.4f m ; EA frac %.2f" % (
    float(np.sum(x[wp] * F[wp, 1]) / np.sum(F[wp, 1])), EA_FRAC))
print("strip CP x/LE (fraction of chord):", [None if v is None else round((v - le_x[i]) / c[i], 3) for i, v in enumerate(CP_ROWS)])

# ---- static response ----
res = B.solve_beam(z_full, EI, GJ, m, Ip, q_down, mz)
w = res["w"]; th = res["theta"]; ph = res["phi"]
print("\nstatic response under CFD wing load (z>0):")
for i in range(len(z_full)):
    print("z=%.3f  w=%8.4f mm  theta=%+.5f  phi=%+.5f deg  q=%7.2f N/m" % (
        z_full[i], w[i] * 1e3, th[i], np.degrees(ph[i]), q_down[i]))
mom, shear = B.statics_MV(z_full, q_down)
print("FE root: shear %.3f N, bending %.4f N.m, torque %.4f N.m" % (
    res["reaction_shear_N"], res["reaction_bending_Nm"], res["reaction_torque_Nm"]))
print("statics_MV root: shear %.3f N, moment %.4f N.m" % (shear[0], mom[0]))
print("tip deflection: %.4f mm ; tip twist %.3f deg ; tip slope %.5f rad" % (
    w[-1] * 1e3, np.degrees(ph[-1]), th[-1]))

json.dump(dict(
    scale=SCALE, root_z=ROOT_Z, t_wall=T_WALL, rho_shell=RHO_SHELL, E=E_PLA, G=G_PLA,
    v=V0, q=Q, rho_air=RHO_AIR,
    stations=[dict(z=float(z_full[i]), chord=float(c[i]), tmax=float(tmax[i]),
                   le_x=float(le_x[i]), te_x=float(te_x[i]), y_mid=float(y_mid[i]),
                   Ix=float(Ix[i]), J=float(J[i]), A_shell=float(A_shell[i]),
                   m=float(m[i]), EI=float(EI[i]), GJ=float(GJ[i])) for i in range(len(z_full))],
    modes_hz=[float(v) for v in f],
    strip_rows=strip_rows,
    strip_edges=[float(v) for v in edges],
    cp_x=[None if v is None else float(v) for v in CP_ROWS],
    ea_frac=EA_FRAC,
    q_down=[float(v) for v in q_down], mz=[float(v) for v in mz],
    static=dict(w=[float(v) for v in w], theta=[float(v) for v in th], phi=[float(v) for v in ph],
                reaction_shear_N=res["reaction_shear_N"],
                reaction_bending_Nm=res["reaction_bending_Nm"],
                reaction_torque_Nm=res["reaction_torque_Nm"],
                statics_shear=float(shear[0]), statics_moment=float(mom[0]),
                tip_w_mm=float(w[-1] * 1e3), tip_phi_deg=float(np.degrees(ph[-1])),
                tip_theta=float(th[-1])),
), open(os.path.join(OUT, "fsi_beam60.json"), "w"), indent=1)
print("wrote fsi_beam60.json")
