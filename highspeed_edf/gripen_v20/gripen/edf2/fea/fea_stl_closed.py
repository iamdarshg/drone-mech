#!/usr/bin/env python3
"""Is stage1_blade.stl a CLOSED volume? If not, gmsh cannot fill it with tets.

WHY THIS MATTERS. gmsh exited 0 and wrote a 171 KB .msh containing 3128 SURFACE
triangles and ZERO tetrahedra. A parser that only counted "elements" would have
reported a fine mesh; a parser that counts tets reported zero and refused. The
surface-only result means the STL is not a watertight solid as far as gmsh is
concerned -- it silently meshed the shell.

This checks closedness properly: every edge must be shared by exactly TWO
triangles. An open boundary (edge used once) or a non-manifold edge (used 3+) both
break volume meshing, and they are distinguishable.

This is the same class of check the programme already applies to its own geometry
elsewhere (the Gripen wing/surface STLs are checked watertight: v28 report says
wing watertight True, 13 bodies). So if the BLADE STL is open, that is a real
finding about the blade asset, not a mesher quirk.
"""
import collections
import struct
import sys

STL = ("/mnt/d/ep-audit-evidence/push/drone-mech/highspeed_edf/"
       "gripen_v20/gripen/edf2/geometry/stage1_blade.stl")


def read_stl(path):
    with open(path, "rb") as fh:
        head = fh.read(80)
        n = struct.unpack("<I", fh.read(4))[0]
        tris = []
        for _ in range(n):
            d = fh.read(50)
            if len(d) < 50:
                break
            vs = []
            for k in range(3):
                vs.append(struct.unpack("<3f", d[12 + k * 12:24 + k * 12]))
            tris.append(tuple(tuple(round(c, 6) for c in v) for v in vs))
    return head, tris


def main():
    head, tris = read_stl(STL)
    print("triangles: %d" % len(tris))

    # weld vertices by exact rounded coordinate
    vidx, pts = {}, []
    faces = []
    for t in tris:
        f = []
        for v in t:
            if v not in vidx:
                vidx[v] = len(pts)
                pts.append(v)
            f.append(vidx[v])
        faces.append(tuple(f))
    print("welded vertices: %d" % len(pts))

    # edge use count
    ec = collections.Counter()
    for f in faces:
        for a, b in ((f[0], f[1]), (f[1], f[2]), (f[2], f[0])):
            ec[(min(a, b), max(a, b))] += 1

    once = [e for e, c in ec.items() if c == 1]
    multi = [e for e, c in ec.items() if c > 2]
    print("edges: %d total, %d used once (open boundary), %d used >2 (non-manifold)"
          % (len(ec), len(once), len(multi)))

    # orientation: for a closed solid each directed edge appears exactly once
    dcount = collections.Counter()
    for f in faces:
        dcount[(f[0], f[1])] += 1
        dcount[(f[1], f[2])] += 1
        dcount[(f[2], f[0])] += 1
    dup_directed = sum(1 for c in dcount.values() if c > 1)
    print("directed edges appearing more than once (bad winding): %d" % dup_directed)

    # signed volume via divergence theorem -- magnitude must be positive and sane
    vol = 0.0
    for f in faces:
        a, b, c = pts[f[0]], pts[f[1]], pts[f[2]]
        vol += (a[0] * (b[1] * c[2] - b[2] * c[1])
                - a[1] * (b[0] * c[2] - b[2] * c[0])
                + a[2] * (b[0] * c[1] - b[1] * c[0])) / 6.0
    print("signed volume: %.3f mm3" % vol)
    print("  (|vol| should be ~669 mm3 per blade_root_stress.json mesh.volume_mm3)")

    closed = (not once and not multi)
    print()
    if closed:
        print("CLOSED: the shell is watertight, so a tet mesh SHOULD be possible;")
        print("if gmsh still writes 0 tets the .geo needs an explicit volume/surface loop.")
    else:
        print("NOT CLOSED: %d open edges and %d non-manifold edges." % (len(once), len(multi)))
        print("A volume mesh cannot be made from an open shell. Either the STL has holes")
        print("or duplicate/degenerate faces; that is a finding about the blade asset.")
    return 0 if closed else 1


if __name__ == "__main__":
    sys.exit(main())