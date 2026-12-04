"""Compare two gmsh 4.1 .msh files honestly - and FAIL if anything parses to zero.

The first version of this script reported "structure identical: 0 tets, 0
triangles" and exited 0. Both counts were zero because its regexes were wrong for
the format, so it compared two empty populations and called them equal. That is
the exact failure this programme has hit before: a checker that parses zero
records must exit non-zero, never PASS.

gmsh 4.1 puts the counts on ONE line:
    $Nodes
    4 47165 1 47165            <- numEntityBlocks numNodes minTag maxTag
    <blocks...>
    $EndNodes
so `(\\d+)\\s*\\n` never matches. Same shape for $Elements.

This parses correctly, hard-fails on an empty population, and additionally checks
the thing that actually matters here: whether each entity still carries its
physical-group tags, because gmshToFoam assigns patches from those and the welded
run ended up with every surface face falling into defaultFaces.
"""
import re
import sys

ORIG = r"D:\ep-audit-evidence\gripen\aero3\gripen_aero_volume.msh"
WELD = r"D:\ep-audit-evidence\gripen\aero3\gripen_aero_volume_welded.msh"

TYPE_NAME = {1: "line2", 2: "tri3", 3: "quad4", 4: "tet4", 5: "hex8",
             6: "prism6", 7: "pyramid5", 8: "line3", 9: "tri6", 10: "quad9",
             11: "tet10", 12: "hex27", 13: "prism18", 14: "pyramid14",
             15: "point1", 16: "quad8", 17: "hex20", 18: "prism15",
             19: "pyramid13", 20: "tri9", 21: "tri10", 26: "line4", 29: "tet20"}
DIM_OF = {1: 0, 2: 1, 3: 1, 4: 2, 5: 2, 6: 2, 7: 2, 8: 2, 9: 2, 10: 2,
          11: 3, 12: 3, 13: 3, 14: 3, 15: 1, 16: 2, 17: 3, 18: 3, 19: 3,
          20: 2, 21: 2, 26: 0, 29: 3}


def section(txt, name):
    m = re.search(r"\$" + name + r"\s*\n(.*?)\n\$End" + name, txt, re.S)
    return m.group(1) if m else None


def scan(path):
    txt = open(path, "r", errors="replace").read()
    out = {"bytes": len(txt), "path": path}

    fmt = section(txt, "MeshFormat")
    out["format"] = fmt.strip() if fmt else "MISSING"

    pn = section(txt, "PhysicalNames")
    out["physical_names"] = pn.strip().splitlines() if pn else []

    # ---- entities, including their physical tags ----
    ent = section(txt, "Entities")
    if ent:
        lines = ent.splitlines()
        hdr = [int(c) for c in lines[0].split()[:4]]
        out["entities_header"] = hdr
        # gmsh 4.1 entity lines carry FLOAT bounding boxes, so tags are not at a
        # fixed index. points: tag x y z nPhys [tags...]  -> nPhys at 4
        # curves/surfaces/volumes: tag xMin yMin zMin xMax yMax zMax nPhys [tags]
        #                          -> nPhys at 7
        i = 1
        ents = []
        for dim, count, nphys_at in ((0, hdr[0], 4), (1, hdr[1], 7),
                                     (2, hdr[2], 7), (3, hdr[3], 7)):
            for _ in range(count):
                p = lines[i].split(); i += 1
                tag = int(p[0])
                nphys = int(p[nphys_at])
                ph = int(p[nphys_at + 1]) if nphys >= 1 else 0
                ents.append((dim, tag, ph))
        out["entities"] = ents
        out["entities_with_phys"] = [e for e in ents if e[2] != 0]
    else:
        out["entities_header"] = None
        out["entities"] = []
        out["entities_with_phys"] = []

    # ---- nodes ----
    nd = section(txt, "Nodes")
    if nd:
        lines = nd.splitlines()
        hdr = [int(c) for c in lines[0].split()]
        out["nodes_header"] = hdr
        out["nodes"] = hdr[1]
    else:
        out["nodes_header"] = None
        out["nodes"] = 0

    # ---- elements: header is "numEntityBlocks numElements minTag maxTag" ----
    el = section(txt, "Elements")
    by_type, by_dim, blocks = {}, {}, []
    declared = 0
    if el:
        lines = el.splitlines()
        hdr = [int(c) for c in lines[0].split()]
        declared = hdr[1]
        i = 1
        for _ in range(hdr[0]):
            bh = [int(c) for c in lines[i].split()]
            i += 1
            edim, etag, etype, n = bh[0], bh[1], bh[2], bh[3]
            blocks.append((edim, etag, etype, n))
            by_type[etype] = by_type.get(etype, 0) + n
            d = DIM_OF.get(etype, -1)
            by_dim[d] = by_dim.get(d, 0) + n
            i += n
    out["elements"] = declared
    out["blocks"] = blocks
    out["by_type"] = dict(sorted(by_type.items()))
    out["by_dim"] = dict(sorted(by_dim.items()))
    return out


a = scan(ORIG)
b = scan(WELD)

print(f"{'metric':<26} {'original':>18} {'welded':>18}")
print("-" * 66)
for k in ("bytes", "format", "nodes", "elements"):
    print(f"{k:<26} {str(a[k]):>18} {str(b[k]):>18}")
print(f"{'entities (pt/cur/srf/vol)':<26} {str(a['entities_header']):>18} "
      f"{str(b['entities_header']):>18}")
print(f"{'entities WITH physical tag':<26} {len(a['entities_with_phys']):>18} "
      f"{len(b['entities_with_phys']):>18}")
print(f"{'element blocks':<26} {len(a['blocks']):>18} {len(b['blocks']):>18}")

print(f"\n{'element type':<26} {'original':>18} {'welded':>18}")
print("-" * 66)
for et in sorted(set(a["by_type"]) | set(b["by_type"])):
    print(f"{TYPE_NAME.get(et, 'type '+str(et)):<26} "
          f"{a['by_type'].get(et,0):>18} {b['by_type'].get(et,0):>18}")

print(f"\n{'physical names':<26}")
print(f"  original: {a['physical_names']}")
print(f"  welded  : {b['physical_names']}")

print("\nentities carrying a physical tag:")
for tag, nm in ((a, "original"), (b, "welded")):
    counts = {}
    for dim, _, ph in tag["entities_with_phys"]:
        if ph:
            counts[(dim, ph)] = counts.get((dim, ph), 0) + 1
    print(f"  {nm:<9}: {dict(sorted(counts.items()))}")

# ---- fail closed: nothing may be empty ----
fatal = []
if a["elements"] == 0 or b["elements"] == 0:
    fatal.append("element section parsed to zero")
if a["nodes"] == 0 or b["nodes"] == 0:
    fatal.append("node section parsed to zero")
if sum(a["by_type"].values()) != a["elements"]:
    fatal.append(f"original: blocks sum {sum(a['by_type'].values())} != declared {a['elements']}")
if sum(b["by_type"].values()) != b["elements"]:
    fatal.append(f"welded: blocks sum {sum(b['by_type'].values())} != declared {b['elements']}")

print()
if fatal:
    print("PARSE FAILURE - refusing to judge:")
    for f in fatal:
        print(f"  - {f}")
    sys.exit(2)

# ---- the real comparison ----
diff = []
for et in ("tri3", "tet4"):
    ea, eb = a["by_type"].get(2 if et == "tri3" else 4, 0), \
             b["by_type"].get(2 if et == "tri3" else 4, 0)
    if ea != eb:
        diff.append(f"{et} count {ea} -> {eb}")
if a["nodes"] != b["nodes"]:
    diff.append(f"nodes {a['nodes']} -> {b['nodes']}")
if a["entities_header"] != b["entities_header"]:
    diff.append(f"entities {a['entities_header']} -> {b['entities_header']}")
if a["physical_names"] != b["physical_names"]:
    diff.append("physical names changed")
if len(a["entities_with_phys"]) != len(b["entities_with_phys"]):
    diff.append(f"entities with a physical tag "
                f"{len(a['entities_with_phys'])} -> {len(b['entities_with_phys'])}")

print("VERDICT:")
if diff:
    print("  gmsh.write() did NOT produce a one-node edit:")
    for d in diff:
        print(f"    - {d}")
    print("  Do not use this file as a minimal repair.")
    sys.exit(1)
print(f"  structure matches: {a['by_type'].get(4,0)} tets, "
      f"{a['by_type'].get(2,0)} triangles, {a['nodes']} nodes, "
      f"{len(a['entities_with_phys'])} entities with physical tags.")
print("  So the defaultFaces came from something other than the file's inventory.")
sys.exit(0)
