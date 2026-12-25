"""Test CadQuery import of the blade STL and a hub+blade union with fillet."""
import time

import cadquery as cq

STL = r"D:\ep-audit-evidence\push\drone-mech\highspeed_edf\gripen_v20\gripen\edf2\geometry\stage1_blade.stl"

t0 = time.time()
# import STL as a solid
shape = cq.importers.importStl(STL)
print("import:", type(shape), shape.ShapeType() if hasattr(shape, "ShapeType") else "", time.time() - t0)
bb = shape.BoundingBox()
print("bbox x %.2f..%.2f y %.2f..%.2f z %.2f..%.2f" % (bb.xmin, bb.xmax, bb.ymin, bb.ymax, bb.zmin, bb.zmax))
print("solids", len(shape.Solids()), "faces", len(shape.Faces()), "edges", len(shape.Edges()))
print("volume", shape.Volume())
# hub cylinder R=13, x from 0 to 20 (axis = x!). Workplane YZ extrude along x.
hub = cq.Workplane("YZ").circle(13.0).extrude(20.0)
print("hub volume", hub.val().Volume())
u = shape.union(hub)
print("union solids", len(u.Solids()), "faces", len(u.Faces()), "edges", len(u.Edges()), "volume", u.Volume())
# find the intersection edge near r=13 from the blade surface
cands = []
for e in u.Edges():
    c = e.Center()
    r = (c.y ** 2 + c.z ** 2) ** 0.5
    if 12.3 < r < 13.7:
        cands.append(e)
print("edges near r=13:", len(cands))
for e in cands[:20]:
    c = e.Center()
    print("  edge len %.2f at (%.2f, %.2f, %.2f) r=%.2f" % (e.Length(), c.x, c.y, c.z, (c.y**2+c.z**2)**0.5))
