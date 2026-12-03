"""Divergence from the MEASURED station table, integrated, with the section stiffness bounded.

Three bugs in the first two passes, all named rather than quietly patched:
  1. RHO was air density (1.2) where the shell density (1240) belongs -> mass 0.0017 kg, f_theta 305 Hz.
  2. planform_proj_m2_full double counts (0.7941 of it is the true one-sided planform), so use
     planform_trapz_m2_full = 0.7941 m2.
  3. Wall-needed mixed units. It is simply t_need = t * (V_target / V_now)^2, because J scales with wall.

J is bounded two ways, and the verdict must hold across the band:
  (A) full measured chord x measured max thickness -> upper bound on J, highest divergence
  (B) 0.35c x 0.06c as in aileron4                 -> lower bound on J, lowest divergence

Frame from surfaces.json: x = chord aft, y = thickness, z = spanwise.
"""
import json, math

S = json.load(open(r"D:\ep-audit-evidence\gripen\controls\surfaces.json"))
T, G, CLA = 0.877e-3, 1.3e9, 2*math.pi
RHO_PLA, RHO_AIR = 1240.0, 1.2
HM = 5.0102*0.0980665*1.5          # kg.cm -> N.m, x1.5

def J_box(w, h):
    A0 = w*h
    return 4*A0*A0/(2*(w+h)/T)

def compliance(st, mode):
    inv = 0.0
    for i in range(len(st)-1):
        dz = st[i+1]["z"] - st[i]["z"]
        def gj(s):
            c = s["te_x"] - s["hinge_x"]
            h = s["thickness"] if mode == "A" else 0.06*c
            w = c if mode == "A" else 0.35*c
            return G*J_box(w, h)
        inv += dz*0.5*(1/gj(st[i]) + 1/gj(st[i+1]))
    return inv

out = {"provenance": "analytical, integrated over the measured 9-station table; no FEA",
       "hinge_moment_Nm": round(HM, 4),
       "density_note": "shell 1240 kg/m3 (PLA); dynamic pressure uses 1.2 kg/m3 air",
       "surfaces": {}}
for side in ("aileron_stbd", "aileron_port"):
    surf = [s for s in S["surfaces"] if s["name"] == side][0]
    st = surf["stations"]
    span = max(s["z"] for s in st) - min(s["z"] for s in st)
    plan = surf["planform_trapz_m2_full"]          # one-sided, not the double-counted projection
    cm = surf["mean_chord_m_full"]
    m = plan*T*RHO_PLA
    Ith = m*cm*cm/3.0
    rows = []
    for mode in ("A", "B"):
        inv = compliance(st, mode)
        k = 1/inv
        q = 1/(span*cm*CLA*0.25*cm*inv)
        v = math.sqrt(2*q/RHO_AIR)
        rows.append(dict(model=("full chord x measured depth" if mode == "A" else "0.35c x 0.06c"),
                         k_Nm_per_rad=round(k, 1),
                         f_theta_Hz=round(math.sqrt(k/Ith)/(2*math.pi), 2),
                         twist_at_design_deg=round(math.degrees(HM*inv), 3),
                         V_div_kmh=round(v*3.6, 0),
                         wall_for_360_mm=round(T*(100.0/v)**2*1e3, 2)))
    out["surfaces"][side] = dict(span_m=round(span, 4), mean_chord_m=round(cm, 4),
                                 planform_m2=round(plan, 4), mass_kg=round(m, 4),
                                 I_theta=round(Ith, 5), cases=rows)

print(json.dumps(out, indent=2))
open(r"D:\ep-audit-evidence\gripen\controls\aileron_torsion_measured.json", "w").write(json.dumps(out, indent=2))
