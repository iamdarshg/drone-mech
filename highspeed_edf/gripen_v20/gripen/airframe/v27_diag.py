"""Where do the v27 knuckles actually land, relative to the bodies they are meant to hinge?"""
import numpy as np
import trimesh

S = 0.1132666
SU = S * 1000.0

def mm(v):
    return v / 1000.0 / S

V23 = r"D:\ep-audit-evidence\gripen\airframe\gripen_solid_v23_servotrays.stl"
V25 = r"D:\ep-audit-evidence\gripen\airframe\gripen_surfaces_v25_horns.stl"

PIN_D, BORE_CLR, BOSS_D = 0.8, 0.10, 3.4
KNUCKLES, SIDE_CLR = 5, 0.30
HINGE_LINE = {"aileron": (0.06894, 3.81675), "flap": (0.06316, 3.72147)}
FAMILY_SPAN = {"aileron": 159.4, "flap": 169.9}

wing = trimesh.load(V23, force="mesh").split(only_watertight=False)
surf = trimesh.load(V25, force="mesh").split(only_watertight=False)
wing_halves = [b for b in wing if float(b.extents[0]) > 4.0]
plates = [b for b in surf if 150.0 <= b.extents[2] * SU <= 180.0]

print("wing halves (print mm):")
for b in wing_halves:
    print("   x %7.1f..%7.1f  y %6.1f..%6.1f  z %6.1f..%6.1f  vol %9.0f mm3" % (
        b.bounds[0][0] * SU, b.bounds[1][0] * SU, b.bounds[0][1] * SU, b.bounds[1][1] * SU,
        b.bounds[0][2] * SU, b.bounds[1][2] * SU, b.volume * SU ** 3))
print("plates (print mm):")
for b in plates:
    print("   x %7.1f..%7.1f  y %6.1f..%6.1f  z %6.1f..%6.1f  vol %9.0f mm3" % (
        b.bounds[0][0] * SU, b.bounds[1][0] * SU, b.bounds[0][1] * SU, b.bounds[1][1] * SU,
        b.bounds[0][2] * SU, b.bounds[1][2] * SU, b.volume * SU ** 3))

for family, span in FAMILY_SPAN.items():
    for sign in (+1, -1):
        sb = [b for b in plates if sign * (b.bounds[0][2] + b.bounds[1][2]) > 0
              and abs(b.extents[2] * SU - span) < 3.0]
        if not sb:
            print(f"{family} {sign:+d}: no plate"); continue
        sbody = sb[0]
        z0, z1 = float(sbody.bounds[0][2]), float(sbody.bounds[1][2])
        usable = (z1 - z0) * SU * 0.70
        klen = (usable - (KNUCKLES - 1) * SIDE_CLR) / KNUCKLES
        pitch = klen + SIDE_CLR
        z_first = (z0 + z1) / 2.0 - mm(usable) / 2.0 + mm(klen) / 2.0
        zmid = (z0 + z1) / 2.0
        m, b0 = HINGE_LINE[family]
        x_hinge = (m * zmid + b0) * SU
        y_c = (float(sbody.bounds[0][1]) + float(sbody.bounds[1][1])) / 2.0 * SU
        print(f"\n{family} {sign:+d}: plate z {z0*SU:.1f}..{z1*SU:.1f}, usable {usable:.1f}, "
              f"klen {klen:.2f}, pitch {pitch:.2f}")
        print(f"   hinge x {x_hinge:.2f} mm, y_c {y_c:.2f} mm, z_first(model) {z_first:.4f} "
              f"= {z_first*SU:.1f} mm")
        for i in range(KNUCKLES):
            zc = z_first + mm(i * pitch)
            print(f"   knuckle {i}: z {zc*SU:7.1f} mm (model {zc:.4f})")
        # does a knuckle at z_first actually land inside the plate's z range?
        print(f"   plate z range {z0*SU:.1f}..{z1*SU:.1f} vs first knuckle centre {z_first*SU:.1f}, "
              f"last {(z_first + mm((KNUCKLES-1)*pitch))*SU:.1f}")
        # how far is the hinge x from the plate's own x range?
        print(f"   plate x {sbody.bounds[0][0]*SU:.1f}..{sbody.bounds[1][0]*SU:.1f} vs hinge x {x_hinge:.1f}")
        # and the y overlap
        print(f"   plate y {sbody.bounds[0][1]*SU:.2f}..{sbody.bounds[1][1]*SU:.2f} vs knuckle y {y_c:.2f}")