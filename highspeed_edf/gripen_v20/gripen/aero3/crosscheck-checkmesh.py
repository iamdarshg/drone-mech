"""
Cross-check checkMesh against my own static audit.

Two independent answers must agree:
  1. my parse says tet index 202471 is collapsed
  2. checkMesh wrote 202471 into highAspectRatioCells
If they disagree, one of the two is wrong and neither should be trusted.

Then: shortEdges holds FOAM point ids (0-based, points-file order), while my
audit works in GMSH node tags. Those numberings are different, so the apex is
matched by COORDINATE, not by id - matching by id would give a confident
false negative.

Exit 0 if checkMesh and the static audit agree on the cell, 1 if they do not.
"""
import os
import re
import sys
import numpy as np

SETS = os.environ.get("GRIPEN_OF_SETS") or r"C:\kictmp\ofsets"
MESH = os.environ.get("GRIPEN_AERO_MESH") or \
    r"D:\ep-audit-evidence\gripen\aero3\gripen_aero_volume.msh"
APEX_TAG = 13278
APEX_XYZ = (0.620, -0.048, 0.074)
COLLAPSED_CELL_INDEX = 202471


def read_set(path):
    """OpenFOAM set body is `N(id id id ...)` possibly wrapped over lines."""
    txt = open(path).read()
    m = re.search(r"^\s*(\d+)\s*\((.*?)\)\s*$", txt, re.S | re.M)
    if not m:
        return None, []
    n = int(m.group(1))
    ids = [int(x) for x in re.findall(r"-?\d+", m.group(2))]
    return n, ids


print("=== checkMesh objection sets ===")
declared = {}
for name in ("highAspectRatioCells", "shortEdges", "skewFaces",
             "lowVolRatioFaces", "twoInternalFacesCells"):
    n, ids = read_set(os.path.join(SETS, name))
    declared[name] = ids
    tag = "" if (n is None or n == len(ids)) else "  <-- COUNT MISMATCH"
    print(f"  {name:24s} declared {n}  parsed {len(ids)}{tag}")
    if len(ids) <= 6:
        print(f"      {ids}")

# ------------------------------------------------ agreement on the cell
haz = declared["highAspectRatioCells"]
print(f"\n=== test 1: does checkMesh flag the collapsed cell? ===")
print(f"  static audit says cell index {COLLAPSED_CELL_INDEX} is collapsed")
print(f"  checkMesh highAspectRatioCells = {haz}")
if COLLAPSED_CELL_INDEX in haz:
    print("  PASS checkMesh independently flags the same cell")
    agree = True
else:
    print("  FAIL checkMesh does NOT flag the cell my audit found; one is wrong")
    agree = False

# ------------------------------------------------ apex in shortEdges?
print(f"\n=== test 2: is the apex point in shortEdges? ===")
# Read Foam points by coordinate. points file: header, then N ( (x y z) ... )
pt = os.path.join(r"C:\kictmp\ofsets", "points")
if not os.path.isfile(pt):
    print("  (points file not exported; exporting now would need the case)")
    apex_pt_index = None
else:
    txt = open(pt).read()
    body = txt[txt.index("("):]
    nums = re.findall(r"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?", body)
    pts = np.array(nums, dtype=float).reshape(-1, 3)
    d = np.linalg.norm(pts - np.array(APEX_XYZ), axis=1)
    apex_pt_index = int(np.argmin(d))
    print(f"  nearest Foam point to {APEX_XYZ}: index {apex_pt_index} "
          f"at {np.round(pts[apex_pt_index], 6).tolist()}, distance {d[apex_pt_index]:.3e} m")

short = declared["shortEdges"]
if apex_pt_index is not None:
    if apex_pt_index in short:
        print(f"  PASS apex point {apex_pt_index} IS in shortEdges {short}")
    else:
        print(f"  NOTE apex point {apex_pt_index} is NOT in shortEdges {short} - "
              f"the second short edge is a different point, so the collapsed "
              f"cell is thin in a way that does not shorten an edge below the "
              f"threshold")

print()
if agree:
    print("PASS checkMesh and the static audit agree")
    sys.exit(0)
print("FAIL disagreement between checkMesh and the static audit")
sys.exit(1)