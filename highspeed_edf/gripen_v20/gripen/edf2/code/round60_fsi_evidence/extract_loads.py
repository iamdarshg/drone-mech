#!/usr/bin/env python3
"""Regional and spanwise CFD wall loads from the validated wall-face extraction."""
import json, os
import numpy as np

OUT = r"D:\ep-audit-evidence\fsi-round60"
d = np.load(os.path.join(OUT, "wallextract.npz"))
cent, Sf, area, p, U, own = d["cent"], d["Sf"], d["area"], d["p"], d["U"], d["owner"]
RHO = 1.225
V0 = 480.0 / 3.6
Q = 0.5 * RHO * V0 * V0
F = RHO * p[:, None] * Sf       # pressure force on body (validated)
x, y, z = cent[:, 0], cent[:, 1], cent[:, 2]

# geometry regions from earlier slicing:
# canard: x -0.46..-0.02, |z|>0.05, y<0.06 ; wing: x 0.02..0.50, |z|>0.075, y<0.06
# fin: x>0.46, y>0.04, |z|<0.08 ; fuselage: rest
regions = {
    "wing":   (np.abs(z) > 0.075) & (x > 0.02) & (x < 0.50) & (y < 0.06),
    "canard": (np.abs(z) > 0.05) & (x > -0.46) & (x < -0.02) & (y < 0.06),
    "fin":    (np.abs(z) < 0.08) & (x > 0.46) & (y > 0.04),
}
regions["fuselage"] = ~(regions["wing"] | regions["canard"] | regions["fin"])
print("total F:", F.sum(0), " (force.dat pressure 51.654 -83.229 -3.877)")
print("total area", area.sum())
for k, m in regions.items():
    Fk = F[m].sum(0)
    print("%-9s faces %5d area %.5f  F=(%8.3f %8.3f %8.3f)  CL=%+.4f" % (
        k, m.sum(), area[m].sum(), Fk[0], Fk[1], Fk[2], Fk[1]/(Q*area[m].sum())))
print("sum", sum(F[m].sum(0) for m in regions.values()))

# wing spanwise: split by side and |z| bins
print("\nWing spanwise pressure force (both sides summed, by |z|):")
wm = regions["wing"]
edges = np.linspace(0.075, 0.3595, 13)
rows = []
for a, b in zip(edges[:-1], edges[1:]):
    mb = wm & (np.abs(z) >= a) & (np.abs(z) < b)
    if mb.sum() == 0: continue
    Fb = F[mb].sum(0)
    rows.append(dict(z0=float(a), z1=float(b), faces=int(mb.sum()), area=float(area[mb].sum()),
                     Fx=float(Fb[0]), Fy=float(Fb[1]), Fz=float(Fb[2])))
    print("|z| %5.3f-%5.3f faces %4d area %.5f  F=(%7.3f %7.3f %7.3f)" % (a, b, mb.sum(), area[mb].sum(), *Fb))

# wing spanwise lift distribution per unit span: sum Fy / (2*dz) for both sides
print("\nspanwise lift per unit span (N/m), both wings:")
for r in rows:
    dz = r["z1"]-r["z0"]
    print("z %5.3f-%5.3f  dL/dz = %8.2f N/m   (total dL = %6.2f N)" % (r["z0"], r["z1"], r["Fy"]/(2*dz), r["Fy"]))

# canard & fin per unit span
for name, axis, lo, hi in (("canard", "z", 0.05, 0.205), ("fin", "y", 0.04, 0.215)):
    mm = regions[name]
    coord = np.abs(z) if axis == "z" else y
    print("\n%s spanwise:" % name)
    ed = np.linspace(lo, hi, 9)
    for a, b in zip(ed[:-1], ed[1:]):
        mb = mm & (coord >= a) & (coord < b)
        if mb.sum() == 0: continue
        Fb = F[mb].sum(0)
        print("  %s %5.3f-%5.3f faces %4d area %.5f F=(%7.3f %7.3f %7.3f)" % (axis, a, b, mb.sum(), area[mb].sum(), *Fb))

# pressure stats on wing and cp
print("\nwing p (Pa): min %.1f max %.1f; Cp min %.3f max %.3f" % (p[wm].min(), p[wm].max(), p[wm].min()/Q, p[wm].max()/Q))
# The Cp sign: pressure force y is negative -> suction on top? check upper (y>0.0) vs lower
up = wm & (y > 0.0)
lo = wm & (y <= 0.0)
print("wing upper faces %d mean p %.1f ; lower faces %d mean p %.1f" % (up.sum(), p[up].mean(), lo.sum(), p[lo].mean()))
print("wing upper F %s ; lower F %s" % (F[up].sum(0), F[lo].sum(0)))

# save for FEA mapping
np.savez(os.path.join(OUT, "wing_load.npz"), cent=cent[wm], Sf=Sf[wm], area=area[wm], p=p[wm], F=F[wm])
json.dump(dict(total=dict(F=F.sum(0).tolist(), area=float(area.sum())),
               regions={k: dict(faces=int(v.sum()), area=float(area[v].sum()),
                                F=F[v].sum(0).tolist(),
                                CL=float(F[v].sum(0)[1]/(Q*area[v].sum()))) for k, v in regions.items()},
               wing_spanwise=rows, q=Q, rho=RHO, v=V0),
          open(os.path.join(OUT, "regions_load.json"), "w"), indent=1)
