"""Where the peel moment actually goes: measured contact, not an assumed patch width.

The previous sizing solved for a boss diameter such that a skin patch ONE DIAMETER wide carries the
moment in bending. That is not how a bonded boss behaves, and it under-predicted the boss. The real
mechanism is that the moment from the off-plane rod force resolves into a couple over the boss
FOOTPRINT, so what matters is the bond shear margin, then the skin in bending over the footprint
plus one wall thickness of spread. Both are computed here, and the boss is sized against a target
margin rather than against an assumed relief.
"""
import json, math

# measured
SKIN = 0.877e-3
SIG_INTER, SIG_BULK = 41e6, 68e6
TAU_BOND = 5.0e6
SIG_PEEL = 1.5e6
RHO, G, E = 1240.0, 1.3e9, 3.5e9
M_HINGE = 5.0102*1.5*0.0980665
R_HORN, BLADE_Z = 12.0e-3, 3.3e-3
F_ROD = M_HINGE/R_HORN
M_PEEL = F_ROD*BLADE_Z

def evaluate(D, wall):
    """Boss: annulus of OD D and wall `wall`, bonded to the skin on its annular face; the horn
    mounts on its top face. Moment carried as a couple over the annulus mean diameter."""
    r_o, r_i = D/2.0, D/2.0 - wall
    A_bond = math.pi*(r_o**2 - r_i**2)          # annular glue face
    tau = F_ROD/A_bond
    # the couple arm is the mean diameter
    arm = (r_o + r_i)/2.0
    F_couple = M_PEEL/(2*arm)                   # push/pull per side
    # bond normal at the annulus outer edge
    I_ann = math.pi/4.0*(r_o**4 - r_i**4)
    sig_bond_normal = M_PEEL*r_o/I_ann
    # skin bending under the boss: effective width = D + one wall of spread each side
    W = D + 2*wall
    Z_skin = W*SKIN**2/6.0
    sig_skin = M_PEEL/Z_skin
    return dict(boss_d_mm=round(D*1e3, 1), wall_mm=round(wall*1e3, 2),
                glue_area_mm2=round(A_bond*1e6, 1),
                bond_shear_MPa=round(tau/1e6, 2), bond_shear_SF=round(TAU_BOND/tau, 2),
                bond_peel_MPa=round(sig_bond_normal/1e6, 2), bond_peel_SF=round(SIG_PEEL/sig_bond_normal, 2),
                skin_sigma_MPa=round(sig_skin/1e6, 1), skin_allow_MPa=round(SIG_INTER/1e6, 1),
                skin_SF=round(SIG_INTER/sig_skin, 2),
                governs=("skin bending" if SIG_INTER/sig_skin < min(TAU_BOND/tau, SIG_PEEL/sig_bond_normal)
                         else ("bond peel" if SIG_PEEL/sig_bond_normal < TAU_BOND/tau else "bond shear")))

rows = []
for D in (0.020, 0.024, 0.028, 0.032, 0.036, 0.040):
    for w in (2.0e-3, 3.0e-3):
        rows.append(evaluate(D, w))
ok = [r for r in rows if r["skin_SF"] >= 1.5 and r["bond_peel_SF"] >= 1.5 and r["bond_shear_SF"] >= 1.5]
res = dict(provenance="analytical sizing from measured inputs; no FEA",
           load=dict(rod_force_N=round(F_ROD, 2), peel_moment_Nmm=round(M_PEEL*1e6, 2),
                     skin_mm=round(SKIN*1e3, 3)),
           sweep=rows, passing=ok,
           minimum_passing=ok[0] if ok else None,
           verdict=("a bonded boss can carry the horn if it is at least "
                    f"{ok[0]['boss_d_mm']} mm OD with a {ok[0]['wall_mm']} mm wall"
                    if ok else "no boss in this sweep clears 1.5 on all three margins"))
print(json.dumps({k: res[k] for k in ("load", "minimum_passing", "verdict")}, indent=2))
print("--- full sweep (D, wall, skin_SF, peel_SF, shear_SF, governs)")
for r in rows:
    print(f"{r['boss_d_mm']:5.1f} {r['wall_mm']:4.2f}  skin {r['skin_SF']:5.2f}  peel {r['bond_peel_SF']:5.2f}  shear {r['bond_shear_SF']:6.2f}  {r['governs']}")
open(r"D:\ep-audit-evidence\gripen\controls\horn_boss.json", "w").write(json.dumps(res, indent=2))
