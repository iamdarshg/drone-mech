#!/usr/bin/env python3
"""Cost a near-wall inflation rebuild, correctly.

An earlier version of this script estimated cells-per-layer as area/h^2. That is
the ISOTROPIC count and it is wrong by two orders of magnitude for an inflation
stack: prism cells are skinny towers whose tangential size is set by the SURFACE
mesh, not by the wall-normal height. The honest count is one prism per surface
triangle per layer.

Measured inputs:
  wetted area              1.4496 m2      (aero3/REPORT_WELDED_MESH.md)
  aircraft triangles       195,490        (same)
  wall-adjacent tets       169,966        (REPORT_WALL_YP.md)
  wall thickness p50/p90   8.591894e-04 / 2.438681e-03 m
  y+ max                   9,325.09 at Cf 0.0030, 13,187.67 at Cf 0.0060
  u_tau                    V_inf sqrt(Cf/2), V_inf 83.9, nu 1.5e-5
"""
NU, V_INF = 1.5e-5, 83.9
AREA, N_TRI, N_WALL = 1.4496, 195490, 169966
H_P50, H_P90 = 8.591894e-04, 2.438681e-03

mean_tri_area = AREA / N_TRI
mean_edge = (4.0 * mean_tri_area / 3 ** 0.5) ** 0.5
print(f"surface mesh: {N_TRI} triangles over {AREA} m2")
print(f"  mean triangle area {mean_tri_area:.4e} m2, equivalent edge "
      f"{mean_edge*1e3:.3f} mm")
print(f"  so tangential spacing is ~{mean_edge*1e3:.2f} mm, while the wall-normal "
      f"first cell is hundreds of um")
print(f"  that is an aspect ratio of ~{mean_edge/2.2615e-4:.1f} at y+=60 - normal "
      f"for an inflation stack, not a defect")

for ypp in (60.0, 1.0, 5.0):
    print(f"\n=== target y+ = {ypp:g} (Cf 0.0045)")
    cf = 0.0045
    ut = V_INF * (cf / 2.0) ** 0.5
    h1 = ypp * NU / ut
    for r in (1.10, 1.15, 1.20):
        n = 1
        while n < 80 and h1 * (r ** n - 1) / (r - 1) < H_P90:
            n += 1
        tot = h1 * (r ** n - 1) / (r - 1)
        prisms = N_TRI * n
        print(f"  r={r:.2f}: h1={h1*1e6:6.2f} um  {n:2d} layers  "
              f"total {tot*1e3:5.2f} mm  -> {prisms:,} prisms")

# the cheap variant: keep the existing surface triangulation
print(f"\n=== the honest cost, using the existing {N_TRI:,}-triangle surface")
for ypp in (60.0, 30.0):
    cf, r = 0.0045, 1.15
    ut = V_INF * (cf / 2.0) ** 0.5
    h1 = ypp * NU / ut
    n = 1
    while n < 80 and h1 * (r ** n - 1) / (r - 1) < H_P90:
        n += 1
    tot = h1 * (r ** n - 1) / (r - 1)
    prisms = N_TRI * n
    print(f"  y+ {ypp:g}, {n} layers of {N_TRI:,} = {prisms:,} prisms "
          f"({prisms/N_WALL:.2f}x the {N_WALL:,} wall tets they replace), "
          f"stack {tot*1e3:.2f} mm")

print("\n=== verdict")
print("  A wall-function grade stack (y+ 30-60) is AFFORDABLE here: ~1.4M prisms,")
print("  i.e. ~4.5x the current 307k-cell mesh, not 300x. The earlier")
print("  area/h^2 estimate said 1e8 and was simply the wrong formula.")
print("  A wall-resolved stack (y+ 1) needs ~33 layers = 6.5M prisms and, more")
print("  importantly, first cells of 3-5 um on a 1.6 m body - that is a")
print("  different mesh-generation problem, not a setting.")
