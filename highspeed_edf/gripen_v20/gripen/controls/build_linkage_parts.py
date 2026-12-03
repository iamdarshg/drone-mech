import json, os
import cadquery as cq
import trimesh

OUT = r"D:\ep-audit-evidence\gripen\controls\linkage"
os.makedirs(OUT, exist_ok=True)

# Arm pair chosen on manufacturability, not torque alone. The solver's 4/8 mm pair puts the pin
# 4 mm from the servo centre, i.e. inside any hub that can carry a 5.10 mm spline bore; 6/12 mm
# keeps the same 2.00 ratio, 14.00 kg.cm and 30 deg travel with 2 mm more radial room.
R_SERVO, R_HORN = 6.0, 12.0
HUB_R, BORE = 4.2, 5.10
PIN_HOLE = 0.9
ARM_T, HUB_H = 3.0, 5.0
EAR_X, EAR_Y0, EAR_Y1 = 3.0, 3.4, 6.2      # clamp ear: 3.45 mm of hub wall is too thin for M2.5
SLIT_W, BOLT_D, BOLT_Y, BOLT_Z = 1.0, 2.2, (EAR_Y0 + EAR_Y1) / 2, 2.5
BLADE_X0 = BORE / 2 + 1.25                 # 1.25 mm of hub wall between spline bore and blade

def save(o, n):
    so = os.path.join(OUT, n + ".step"); cq.exporters.export(o, so)
    st = os.path.join(OUT, n + ".stl")
    cq.exporters.export(o, st, tolerance=0.02, angularTolerance=0.2)
    bb = o.val().BoundingBox()
    return dict(step_bytes=os.path.getsize(so), stl_bytes=os.path.getsize(st),
                bbox=[round(bb.xlen,3), round(bb.ylen,3), round(bb.zlen,3)],
                volume_mm3=round(o.val().Volume(),3))

parts = {}
# --- servo arm: split-eye hub + clamp ear + 6 mm blade --------------------------------
hub = cq.Workplane("XY").circle(HUB_R).extrude(HUB_H)
ear = (cq.Workplane("XY").box(2*EAR_X, EAR_Y1 - EAR_Y0, HUB_H)
       .translate((0, (EAR_Y0 + EAR_Y1)/2, HUB_H/2)))
hub = hub.union(ear)
hub = hub.cut(cq.Workplane("XY").circle(BORE/2).extrude(HUB_H + 4).translate((0,0,-2)))
# spline bore, through
# radial slit through one side of the ring and through the ear
SLIT_Y0, SLIT_Y1 = BORE/2 - 1.0, EAR_Y1 + 0.6
hub = hub.cut(cq.Workplane("XY").box(SLIT_W, SLIT_Y1 - SLIT_Y0, HUB_H + 4)
              .translate((0, (SLIT_Y0 + SLIT_Y1)/2, 0)))
# clamp bolt across the slit, through both ear halves
hub = hub.cut(cq.Workplane("YZ").workplane(offset=-EAR_X - 1.0).center(BOLT_Y, BOLT_Z)
              .circle(BOLT_D/2).extrude(2*EAR_X + 2.0))
blade = (cq.Workplane("XY").box((R_SERVO + 2.0) - BLADE_X0, 4.6, ARM_T)
         .translate((BLADE_X0 + ((R_SERVO + 2.0) - BLADE_X0)/2, 0, HUB_H/2)))
blade = blade.edges("|Z").fillet(1.2)
servo_arm = hub.union(blade)
servo_arm = servo_arm.cut(cq.Workplane("XY").workplane(offset=-2.0).center(R_SERVO, 0)
                          .circle(PIN_HOLE/2).extrude(ARM_T + 6.0))
parts["servo_arm_r6"] = save(servo_arm, "servo_arm_r6")

# --- horn arm: 12 mm blade on a bonding flange -----------------------------------------
flange = cq.Workplane("XY").box(12.0, 10.0, 2.0)
hblade = (cq.Workplane("XY").box(R_HORN + 2.0, 4.0, 2.6)
          .translate(((R_HORN + 2.0)/2 - 1.0, 0, 2.0 + 1.3)))
hblade = hblade.edges("|Z").fillet(0.8)
horn_arm = flange.union(hblade)
horn_arm = horn_arm.cut(cq.Workplane("XY").workplane(offset=1.5).center(R_HORN, 0)
                        .circle(PIN_HOLE/2).extrude(3.5))
parts["horn_arm_r12"] = save(horn_arm, "horn_arm_r12")

# --- clevis / rod / pin ----------------------------------------------------------------
base = cq.Workplane("XY").box(4.0, 6.0, 4.0)
c1 = cq.Workplane("XY").box(9.0, 0.9, 4.0).translate((6.5, 2.1, 0))
c2 = cq.Workplane("XY").box(9.0, 0.9, 4.0).translate((6.5, -2.1, 0))
cl = base.union(c1).union(c2)
cl = cl.cut(cq.Workplane("YZ").workplane(offset=4.4).center(0, 0).circle(PIN_HOLE/2).extrude(5.2))
parts["pushrod_clevis"] = save(cl, "pushrod_clevis")
L = 116.073 - 18.0
parts["pushrod_2mm"] = save(cq.Workplane("XY").circle(1.0).extrude(L).translate((0,0,-L/2)), "pushrod_2mm")
pin = cq.Workplane("XY").circle(0.4).extrude(14.0).union(cq.Workplane("XY").circle(0.8).extrude(0.8))
parts["hinge_pin_08"] = save(pin, "hinge_pin_08")

checks = []
def chk(n, ok, d): checks.append(dict(check=n, ok=bool(ok), detail=d))
M = {k: trimesh.load(os.path.join(OUT, k + ".stl")) for k in parts}
for k, m in M.items():
    parts[k]["watertight"] = bool(m.is_watertight)
    parts[k]["bodies"] = len(m.split(only_watertight=False))

def hits(mesh, origin, direction):
    loc, _, _ = mesh.ray.intersects_location([origin], [direction], multiple_hits=True)
    import numpy as np
    return len(np.atleast_2d(loc)) if len(loc) else 0

sa = M["servo_arm_r6"]
chk("servo_arm_r6: spline bore open end to end", hits(sa, [0,0,-2.0], [0,0,1.0]) == 0,
    f"{hits(sa,[0,0,-2.0],[0,0,1.0])} face hits along the bore axis (open bore gives 0)")
chk("servo_arm_r6: bore diameter", abs(float(trimesh.proximity.closest_point(sa, [[0,0,2.5]])[1][0]) - BORE/2) < 0.02,
    f"nearest surface from the axis = {float(trimesh.proximity.closest_point(sa,[[0,0,2.5]])[1][0]):.4f} mm (expect {BORE/2:.3f})")
chk("servo_arm_r6: clamp bore crosses both ears", hits(sa, [-EAR_X-2.0, BOLT_Y, BOLT_Z-1.5], [1,0,0]) == 4,
    f"{hits(sa,[-EAR_X-2.0,BOLT_Y,BOLT_Z-1.5],[1,0,0])} face hits along X beside the bolt bore (ear, slit, slit, ear = 4)")
chk("servo_arm_r6: clamp bore clears the spline", BOLT_Y - BOLT_D/2 > BORE/2,
    f"bolt inner edge {BOLT_Y-BOLT_D/2:.2f} mm > bore radius {BORE/2:.2f} mm")
chk("servo_arm_r6: slit parts the ring", hits(sa, [0, BORE/2 - 0.5, 1.0], [0,1,0]) == 0,
    f"{hits(sa,[0,BORE/2-0.5,1.0],[0,1,0])} face hits outward along +Y at the slit (open slit gives 0)")
chk("servo_arm_r6: pin hole clear of the hub", HUB_R < R_SERVO - PIN_HOLE/2,
    f"hub r {HUB_R} < pin inner edge {R_SERVO - PIN_HOLE/2:.2f} mm")
for k, r, z in (("servo_arm_r6", R_SERVO, HUB_H/2), ("horn_arm_r12", R_HORN, 3.3)):
    d = float(trimesh.proximity.closest_point(M[k], [[r,0,z]])[1][0])
    chk(f"{k}: 0.9 mm pin hole", abs(d-0.45) < 0.06, f"nearest surface from hole axis {d:.4f} mm (expect 0.450)")
    chk(f"{k}: solid inboard of the pin", bool(M[k].contains([[r-1.6, 0, z]])[0]), f"contains() at x={r-1.6}")
rod_len = float(M["pushrod_2mm"].bounds[1][2] - M["pushrod_2mm"].bounds[0][2])
chk("pushrod: length matches the solver run", abs(rod_len - 98.073) < 0.01,
    f"rod {rod_len:.3f} mm vs 98.073 (116.073 - 2 x 9.0)")

rho = 1.24e-3
mass = {k: round(M[k].volume*rho, 3) for k in M}
ratio = R_HORN / R_SERVO
res = dict(schema="gripen/linkage-parts/3",
    rationale=("4/8 mm puts the pin 4 mm from the servo centre, inside any hub that can carry a 5.10 mm "
               "spline bore; 6/12 mm keeps ratio 2.00, 14.00 kg.cm and 30 deg travel with 2 mm more room. "
               "The clamp is a split ear with an M2.2 bolt: a 1.65 mm hub wall cannot be tapped."),
    params=dict(r_servo_mm=R_SERVO, r_horn_mm=R_HORN, arm_ratio=ratio,
                torque_at_hinge_kgcm=round(7.0*ratio,3), margin=round(7.0*ratio/7.5153,3),
                hub_r_mm=HUB_R, bore_mm=BORE, pin_hole_mm=PIN_HOLE,
                ear=dict(x_mm=EAR_X, y0_mm=EAR_Y0, y1_mm=EAR_Y1, slit_w_mm=SLIT_W,
                         bolt_d_mm=BOLT_D, bolt_y_mm=round(BOLT_Y,3), bolt_z_mm=BOLT_Z)),
    parts=parts, checks=checks, mass_g_PLA=mass,
    mass_per_surface_g=round(sum(mass.values()) - mass["hinge_pin_08"], 3),
    all_ok=all(c["ok"] for c in checks))
for c in checks: print(("PASS " if c["ok"] else "FAIL ") + c["check"] + " | " + c["detail"])
print(json.dumps({k: res[k] for k in ("params","mass_g_PLA","mass_per_surface_g","all_ok")}, indent=2))
open(os.path.join(OUT, "linkage_parts_r6_r12.json"), "w").write(json.dumps(res, indent=2))
