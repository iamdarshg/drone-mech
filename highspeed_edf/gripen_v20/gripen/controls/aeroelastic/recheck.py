"""Independent recomputation of the two headline numbers, by a different route.

Divergence: instead of k = GJ/L and q = k/(S c CL_a e), compute the twist of the surface under a
1 N.m hinge moment by integrating d(theta)/dx = M/(GJ) over the cantilever, then find the dynamic
pressure at which the aerodynamic pitching moment about the hinge equals the elastic restoring
moment at that twist. Aero moment about the hinge for a surface deflection theta with the hinge at
x_h/c ahead of the AC: M_aero = q S c CL_a theta (x_ac - x_h).  Divergence when they are equal.
"""
import math
SPAN, CHORD, T = 1.407, 0.564, 0.877e-3
G = 1.3e9; RHO = 1.2; CLA = 2*math.pi
box_h, box_d = 0.35*CHORD, 0.06*CHORD
A0 = box_h*box_d
J = 4*A0**2/((2*(box_h+box_d))/T); GJ = G*J
M_test = 1.0                                   # N.m applied at the hinge
for L in (SPAN, SPAN/2, 0.6, 0.8):
    theta = M_test*L/GJ                       # tip twist per unit hinge moment (rad/(N.m))
    e = 0.25*CHORD                            # hinge -> AC arm
    # q * S * c * CLA * e * theta = M_test  ->  q at which aero moment equals the applied moment
    q_div = 1.0/(SPAN*CHORD*CLA*e*theta)
    v = math.sqrt(2*q_div/RHO)
    print(f"L={L:.3f} m: theta={theta*1e3:.4f} mrad/(N.m)  q_div={q_div:.1f} Pa  V_div={v:.1f} m/s = {v*3.6:.0f} km/h")

# bond: recompute from first principles, no helper functions
F = 61.42; lever = 0.0033
M = F*lever
t = 0.877e-3
for W in (0.002118, 0.020, 0.030, 0.050):
    Z = W*t*t/6.0
    print(f"bond W={W*1e3:6.3f} mm: Z={Z*1e9:.5f} mm3  sigma={M/Z/1e6:8.1f} MPa  SF={41e6/(M/Z):6.3f}")
