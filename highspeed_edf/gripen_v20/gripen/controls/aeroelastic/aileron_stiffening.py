"""v31 corrections: the torsion inertia, the wing mass, and what stiffening actually costs.

Three numbers in REPORT_V31 were wrong, all from the same habit of reusing a half-derivation:

  1. I_theta used the plate's radius of gyration about its own centre (c/4) instead of about the
     hinge, understating it 8.5x and overstating f_theta 2.9x. Correct f_theta is ~13 Hz, not 38.
  2. The surface mass was taken as 0.708 kg; the measured one-sided planform is 1.407 x 0.5644 =
     0.7941 m2 (planform_proj_m2_full = 1.588 is the mirror double count), so at 0.877 mm the shell
     is 0.864 kg.
  3. The "closed box costs +1.49 kg for the pair" table multiplied a skin area, not a perimeter, so
     the box masses were roughly 2.4x too low.

None of this rescues the surface: divergence stays at 95-141 km/h against 360. What changes is the
PRICE of the fix, and that is what decides whether it is a design change or a dead end.
"""
import json, math

T0, G, CLA, RHO_PLA, RHO_AIR = 0.877e-3, 1.3e9, 2*math.pi, 1240.0, 1.2
HM = 5.0102*0.0980665*1.5
SPAN, CM = 1.407, 0.5644
PLAN = SPAN*CM

def box(t, d):
    A0 = CM*d
    J = 4*A0*A0/(2*(CM+d)/t)
    k = G*J/SPAN
    q = 1/(SPAN*CM*CLA*0.25*CM*(SPAN/(G*J)))
    v = math.sqrt(2*q/RHO_AIR)
    m = 2*(CM+d)*t*SPAN*RHO_PLA
    return J, k, v*3.6, m

base_m = PLAN*T0*RHO_PLA
base_J, base_k, base_v, _ = box(T0, 0.06*CM)

# frontier: cheapest closed box that clears 360 km/h
best = None
for d_mm in range(20, 161, 5):
    for t_mm in [x/10 for x in range(8, 51)]:
        J, k, v, m = box(t_mm*1e-3, d_mm*1e-3)
        if v >= 360.0:
            if best is None or m < best["mass_kg"]:
                best = dict(t_mm=t_mm, d_mm=d_mm, V_div_kmh=round(v, 0),
                            mass_kg=round(m, 3), added_kg=round(m-base_m, 3),
                            J=J)
            break

# how much mass for 360 at a fixed 1.5 mm skin, and the mass at which it would fit a 0.3 kg budget
need_t = T0*(360.0/base_v)**2
alt = box(need_t, 0.06*CM)
out = dict(provenance="analytical, corrected; integrated section compliance, box torsion, no FEA",
           hinge_moment_Nm=round(HM, 4),
           baseline=dict(wall_mm=round(T0*1e3, 3), depth_mm=round(0.06*CM*1e3, 1),
                         mass_kg=round(base_m, 3), J=base_J,
                         V_div_kmh=round(base_v, 0), f_theta_Hz=round(
                             math.sqrt(base_k/(base_m*CM*CM/3))/(2*math.pi), 2)),
           stiffen_uniform_wall=dict(wall_mm=round(need_t*1e3, 2), V_div_kmh=round(alt[2], 0),
                                     mass_kg=round(alt[3], 3), added_kg=round(alt[3]-base_m, 3)),
           cheapest_closed_box_360=best,
           mass_budget_note=("added mass for ONE aileron; the aircraft is 2.80 kg, so the pair costs "
                             "the figure below twice over and must be compared with the whole airframe."),
           pair_added_kg=round(2*best["added_kg"], 3),
           pair_share_of_auw_pct=round(2*best["added_kg"]/2.804*100, 1),
           verdict=("The surface diverges at 95-141 km/h. The cheapest closed box that reaches 360 km/h "
                    "costs the added mass above PER AILERON, which is a structural redesign of the "
                    "wing trailing edge rather than a wall-thickness change. Until that is either "
                    "paid or the design speed is lowered, the printed aileron has no flight envelope "
                    "at 360 km/h."),
           unchanged_conclusions=["divergence 95-141 km/h vs 360 design point",
                                  "horn bond SF 0.055 on the shear-lag bound",
                                  "free play 2.87-4.30 deg leaves no torsional stiffness",
                                  "flutter not closable in this environment"])
print(json.dumps(out, indent=2))
open(r"D:\ep-audit-evidence\gripen\controls\aileron_stiffening.json", "w").write(json.dumps(out, indent=2))
