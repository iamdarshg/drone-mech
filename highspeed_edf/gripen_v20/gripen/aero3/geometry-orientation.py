"""Measure the aircraft patch's own bounding box inside the aero volume mesh.

The whole case assumes the freestream (83.9, 0, 0) runs ALONG the fuselage. The
print extents are 1596.19 x 390.69 x 849.95 mm = span x height x LENGTH, so the
longest AIRFRAME axis is 1596 mm (the span, not the length). The domain box
(-3.202..3.198, -2.538..2.658, -2.826..2.826) is nearly cubic and cannot tell me
which way the aircraft points.

If the airframe's 1596 mm span lies along x, the freestream is hitting it
broadside and no turbulence modelling choice could ever converge - that would be
a setup error, not a mesh defect. This script settles it by measuring the
geometry rather than assuming.
"""
import gmsh
import numpy as np

MSH = r"D:\ep-audit-evidence\gripen\aero3\gripen_aero_volume.msh"

gmsh.initialize()
gmsh.option.setNumber("General.Terminal", 0)
gmsh.open(MSH)

print("physical groups (dim, tag, name):")
groups = {}
for dim, tag in gmsh.model.getPhysicalGroups():
    name = gmsh.model.getPhysicalName(dim, tag)
    ents = gmsh.model.getEntitiesForPhysicalGroup(dim, tag)
    groups[name] = (dim, tag, ents)
    print(f"  dim={dim} tag={tag} name={name!r} entities={ents}")

print("\nnode coordinate bounds per physical group:")
np_tags, coords, _ = gmsh.model.mesh.getNodes()
xyz = coords.reshape(-1, 3)
print(f"  whole model: {np_tags.size} nodes")
print(f"    x {xyz[:,0].min():.4f} .. {xyz[:,0].max():.4f}  ({np.ptp(xyz[:,0]):.4f} m)")
print(f"    y {xyz[:,1].min():.4f} .. {xyz[:,1].max():.4f}  ({np.ptp(xyz[:,1]):.4f} m)")
print(f"    z {xyz[:,2].min():.4f} .. {xyz[:,2].max():.4f}  ({np.ptp(xyz[:,2]):.4f} m)")

idx = {int(t): i for i, t in enumerate(np_tags)}

for name, (dim, tag, ents) in groups.items():
    if dim != 2:
        continue
    pts = []
    for ent in ents:
        types, tags2, nodes = gmsh.model.mesh.getElements(2, ent)
        for et, ns in zip(types2 := types, nodes):
            if et != 2:      # 3-node triangles only
                continue
            ns = ns.reshape(-1, 3)
            for tri in ns:
                for n in tri:
                    i = idx.get(int(n))
                    if i is not None:
                        pts.append(xyz[i])
    if not pts:
        print(f"  {name}: no triangles found")
        continue
    pts = np.array(pts)
    ext = pts.max(axis=0) - pts.min(axis=0)
    print(f"\n  {name}: {len(pts)} node references, {len(ents)} entities")
    print(f"    x {pts[:,0].min():>9.4f} .. {pts[:,0].max():>9.4f}   extent {ext[0]*1000:8.2f} mm")
    print(f"    y {pts[:,1].min():>9.4f} .. {pts[:,1].max():>9.4f}   extent {ext[1]*1000:8.2f} mm")
    print(f"    z {pts[:,2].min():>9.4f} .. {pts[:,2].max():>9.4f}   extent {ext[2]*1000:8.2f} mm")
    axis = "xyz"[int(np.argmax(ext))]
    print(f"    longest axis = {axis}  ({ext.max()*1000:.2f} mm)")
    print(f"    second      = {'xyz'[int(np.argsort(ext)[-2])]} ({np.sort(ext)[-2]*1000:.2f} mm)")
    print(f"    shortest    = {'xyz'[int(np.argmin(ext))]} ({ext.min()*1000:.2f} mm)")

gmsh.finalize()
