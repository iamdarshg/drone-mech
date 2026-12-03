"""Aileron torsional stiffness: sensitivity band, because one number here would be a guess.

The surface is driven at ONE spanwise station (the horn) and is free elsewhere, so the stiffness
that resists aeroelastic twist is the surface's own box torsion over the distance from the horn to
the tips - not a full-span root-fixed case. Both ends of that interpretation are computed and the
band is reported; the tip-to-horn distance is the realistic one.

Measured inputs: span 1.407 m, mean chord 0.564 m, printed wall 0.877 mm, G_PLA 1.3 GPa,
hinge moment 5.0102 kg.cm at 15 deg / 360 km/h, horn radius 12 mm, rod force 61.42 N,
flange 12 x 10 x 2.0, blade mid-plane 3.3 mm above the skin.
"""
import json, math

SPAN, CHORD, T = 1.407, 0.564, 0.877e-3
G, RHO = 1.3e9, 1240.0
RHO_AIR, CL_A = 1.2, 2.0*math.pi
V_DES = 360/3.6
M_HINGE = 5.0102*1.5*0.0980665        # N.m, x1.5

box_h, box_d = 0.35*CHORD, 0.06*CHORD
A0 = box_h*box_d
J = 4*A0**2/((2*(box_h + box_d))/T)
GJ = G*J
m_surf = SPAN*(box_h + 2*box_d)*T*RHO
I_th = m_surf*(CHORD**2 + box_d**2)/12.0
e = 0.25*CHORD                        # hinge to section AC

def band(L_cant):
    """Torsion spring of a cantilever of length L_cant: k = GJ/L (unit tip twist per unit root
    moment, converted to the effective torsional spring about the hinge line)."""
    k = GJ/L_cant
    f = math.sqrt(k/I_th)/(2*math.pi)
    q_div = k/(SPAN*CHORD*CL_A*e)
    v_div = math.sqrt(2*q_div/RHO_AIR)
    # twist at the design hinge moment, applied at one station
    theta = M_HINGE/k
    return dict(cantilever_m=round(L_cant, 3), k_Nm_per_rad=round(k, 1), f_theta_Hz=round(f, 2),
                twist_at_design_deg=round(math.degrees(theta), 2),
                V_div_mps=round(v_div, 1), V_div_kmh=round(v_div*3.6, 0),
                margin_vs_design=round(v_div/V_DES, 2))

rows = [band(L) for L in (SPAN/2, 0.6, 0.8, SPAN)]
out = dict(provenance="analytical sensitivity band from measured geometry; no FEA",
           geometry=dict(span_m=SPAN, chord_m=CHORD, skin_mm=T*1e3,
                         box_h_mm=round(box_h*1e3, 1), box_d_mm=round(box_d*1e3, 1),
                         J_m4=float(f"{J:.6g}"), GJ_Nm2=round(GJ, 1),
                         surface_mass_kg=round(m_surf, 4), I_theta_kgm2=round(I_th, 6)),
           band=rows,
           interpretation=("The driven-at-one-station case (cantilever = tip-to-horn, ~0.70 m) is "
                           "the realistic one; a full-span root-fixed case is shown only as the "
                           "optimistic end. Below the design speed at BOTH ends of the band means the "
                           "surface needs stiffness, not analysis."),
           verdict=None)
lo = min(r["V_div_kmh"] for r in rows); hi = max(r["V_div_kmh"] for r in rows)
out["verdict"] = dict(v_div_range_kmh=[lo, hi], design_kmh=360,
                      passes=(hi >= 360),
                      statement=(f"torsional divergence falls between {lo} and {hi} km/h against a "
                                 f"360 km/h design point, so the aileron is twist-limited below design "
                                 f"speed at every interpretation of the cantilever length"))

# what skin thickness would be needed to reach the design speed at the realistic length?
def thickness_for(v_target_kmh, L_cant):
    v = v_target_kmh/3.6
    q = 0.5*RHO_AIR*v*v
    k_need = q*SPAN*CHORD*CL_A*e
    GJ_need = k_need*L_cant
    J_need = GJ_need/G
    # J = 4A0^2 / (perimeter/t)  ->  t = J*perimeter/(4A0^2)
    per = 2*(box_h + box_d)
    return round((J_need*per/(4*A0**2))*1e3, 2)
out["thickness_needed_mm"] = {f"L={L}": thickness_for(360, L) for L in (0.70, SPAN)}
out["thickness_needed_note"] = ("printed 0.877 mm wall cannot reach 360 km/h; the figure is the wall "
                                "needed if the box were uniformly thickened, before any rib or torgue-"
                                "tube relief, and it is above what a single-wall print can hold")
print(json.dumps(out, indent=2))
open(r"D:\ep-audit-evidence\gripen\controls\aileron_torsion.json","w").write(json.dumps(out, indent=2))
