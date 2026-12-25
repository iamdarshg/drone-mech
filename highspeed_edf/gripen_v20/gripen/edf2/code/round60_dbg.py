import math
import numpy as np
from round60_section import load_stl, section_loop, poly_props, STL

# test on a rotated rectangle 13 x 1.2, 20 deg
th = math.radians(20)
c, s = math.cos(th), math.sin(th)
R = np.array([[c, -s], [s, c]])
rect = np.array([[-6.5, -0.6], [6.5, -0.6], [6.5, 0.6], [-6.5, 0.6]])
print("rect area", 13 * 1.2)
print("rect props", poly_props(rect @ R.T))

tri = load_stl(STL)
P = section_loop(tri, 11.52)
print("\nloop pts", len(P))
# shoelace and self-intersection check
y, z = P[:, 0], P[:, 1]
y2, z2 = np.roll(y, -1), np.roll(z, -1)
area = 0.5 * (y * z2 - z * y2).sum()
print("shoelace area", area)
# check consecutive segment lengths (should be small, ~ element size)
d = np.hypot(np.diff(np.r_[y, y[0]]), np.diff(np.r_[z, z[0]]))
print("seg lengths min/med/max", d.min(), np.median(d), d.max())
print("first 20 pts:")
for p in P[:20]:
    print("  %.2f %.2f" % (p[0], p[1]))
# convex hull area
from scipy.spatial import ConvexHull
h = ConvexHull(P)
print("convex hull area", h.volume)
print("hull pts", len(h.vertices), "of", len(P))
# covariance of area? use centroid and moments of the loop directly with the
# standard polygon formulas, printing intermediate values
y, z = P[:, 0], P[:, 1]
y2, z2 = np.roll(y, -1), np.roll(z, -1)
cr = y * z2 - z * y2
A = 0.5 * cr.sum()
cy = ((y + y2) * cr).sum() / (6 * A)
cz = ((z + z2) * cr).sum() / (6 * A)
print("A", A, "C", cy, cz)
Iyc = ((z * z + z * z2 + z2 * z2) * cr).sum() / 12 - A * cz * cz
Izc = ((y * y + y * y2 + y2 * y2) * cr).sum() / 12 - A * cy * cy
Iyzc = ((y * z2 + 2 * y * z + 2 * y2 * z2 + y2 * z) * cr).sum() / 24 - A * cy * cz
print("Iyc", Iyc, "Izc", Izc, "Iyzc", Iyzc)
