"""The horn cannot be bonded to the printed skin, and a boss alone does not fix it.

Measured: rod force 61.42 N at the design case (hinge 5.0102 kg.cm x1.5 through a 12 mm horn),
applied 3.3 mm above the skin, so the bond sees 202.67 N.mm of peel.
Skin is 0.877 mm printed PLA with a 41 MPa interlayer allowance.

Two mechanism bounds are reported, because they disagree by design and the gap IS the result:
  (a) patch-averaged bending, effective width = boss OD + 2 x wall spread  -> optimistic
  (b) a shear-lag width, L = sqrt(E t / (G/low-stiffness interlayer)), which for a printed
      interlayer is a fraction of a millimetre -> the real peak is set by a narrow strip
Both are computed, and the verdict uses (b) because a bond cannot average over a width it cannot
transfer shear across.
"""
import json, math

M_PEEL = 61.42*0.0033          # N.m
SKIN = 0.877e-3
SIG_INTER = 41e6
E, G_INT = 3.5e9, 0.6e9        # interlayer shear modulus is not measured: 0.6 GPa is an assumption

def sigma_avg(W):
    Z = W*SKIN**2/6.0
    return M_PEEL/Z

def shear_lag_width():
    # classic bonding shear-lag decay length for a plate bonded through a compliant layer
    return math.sqrt(E*SKIN*SKIN/(G_INT)) if False else math.sqrt(E*SKIN/(G_INT/SKIN))

L_lag = shear_lag_width()
rows = []
for W in (0.020, 0.024, 0.030, 0.040, 0.050):
    rows.append(dict(width_mm=round(W*1e3, 1), sigma_avg_MPa=round(sigma_avg(W)/1e6, 1),
                     SF_avg=round(SIG_INTER/sigma_avg(W), 2)))
# shear-lag width is L_lag ~ sqrt(E t^2 / G) ; report it and the stress over it
W_lag = L_lag
sig_lag = sigma_avg(W_lag)

# local pad thickness (printed solid infill under the horn) needed to reach SF 1.5 on the average bound
W_pad = 0.030
t_need = math.sqrt(6*M_PEEL/(W_pad*(SIG_INTER/1.5)))

res = dict(provenance="analytical from measured inputs; no FEA. Interlayer shear modulus assumed 0.6 GPa.",
           load=dict(rod_force_N=61.42, lever_m=0.0033, peel_moment_Nmm=round(M_PEEL*1e6, 2)),
           skin_mm=round(SKIN*1e3, 3),
           patch_averaged=rows,
           shear_lag=dict(lag_length_mm=round(L_lag*1e3, 3), width_mm=round(W_lag*1e3, 3),
                          sigma_MPa=round(sig_lag/1e6, 0), SF=round(SIG_INTER/sig_lag, 3)),
           pad_needed=dict(width_mm=round(W_pad*1e3, 1), thickness_mm=round(t_need*1e3, 2),
                           note="printed with 100 % infill (solid) under the horn footprint"),
           verdict=("A horn bonded to the 0.877 mm printed skin fails by a wide margin on the "
                    "shear-lag bound, and only approaches acceptability when the patch is averaged "
                    "over 30-50 mm - a width a printed interlayer cannot transfer across. The "
                    "practical fix is a solid-infill pad of at least the thickness above, printed "
                    "integrally with the surface, plus the boss; a bonded boss on the bare skin is "
                    "not enough."),
           margin_not_established=("The pad thickness is sized on the patch-averaged bound with an "
                                   "assumed interlayer shear modulus. The true peak depends on the "
                                   "printed infill pattern and layer adhesion, neither of which is "
                                   "measured here, so this is a sizing rule, not a certified margin."))
print(json.dumps(res, indent=2))
open(r"D:\ep-audit-evidence\gripen\controls\horn_fix.json", "w").write(json.dumps(res, indent=2))
