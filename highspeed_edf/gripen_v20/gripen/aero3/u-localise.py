"""Where is the 2.98e7 m/s cell, and what does its position say?

u-field-audit.py found |U| max = 2.981794e+07 m/s in the field potentialFoam
wrote. A single cell tearing to 3e7 m/s is a boundary pathology, not noise, and
WHERE it is discriminates between my hypotheses:

  * on or near the aircraft surface  -> the body is not being treated as
    impermeable to the potential flow (Phi leaks through the wall)
  * at a box corner / edge           -> the six-face inletOutlet has no consistent
    net-flux constraint, so Phi runs away where the pattern pins down badly
  * in the far interior              -> a mesh defect, unrelated to the BCs

Cell ordering: 0/U's internalField list is in cell ID order, and the Cx/Cy/Cz
files from writeCellCentres are the same 307,169 cells in the same order, so
index i is the same cell in all four files.

Usage: python u-localise.py <0_U> <Cx> <Cy> <Cz> [--top N]
"""
import re
import sys


def parse_scalar(path):
    text = open(path, "r", errors="replace").read()
    m = re.search(r"internalField\s+nonuniform\s+List<scalar>\s*\n(\d+)\s*\n\((.*?)\n\)\s*;",
                  text, re.S)
    if not m:
        raise SystemExit(f"{path}: no nonuniform List<scalar> internalField")
    n = int(m.group(1))
    vals = [float(t) for t in m.group(2).split()]
    if len(vals) != n:
        raise SystemExit(f"{path}: declared {n} but parsed {len(vals)}")
    return vals


def parse_vectors(path):
    text = open(path, "r", errors="replace").read()
    m = re.search(r"internalField\s+nonuniform\s+List<vector>\s*\n(\d+)\s*\n\((.*?)\n\)\s*;",
                  text, re.S)
    if not m:
        raise SystemExit(f"{path}: no nonuniform List<vector> internalField")
    n = int(m.group(1))
    out = []
    for v in re.findall(r"\(([^()]+)\)", m.group(2)):
        p = v.split()
        if len(p) != 3:
            continue
        out.append(tuple(float(c) for c in p))
    if len(out) != n:
        raise SystemExit(f"{path}: declared {n} but parsed {len(out)}")
    return out


def main(argv):
    args = [a for a in argv if not a.startswith("--")]
    topn = 10
    for a in argv:
        if a.startswith("--top"):
            topn = int(a.split("=")[1]) if "=" in a else 10
    if len(args) < 4:
        raise SystemExit(__doc__)

    U = parse_vectors(args[0])
    cx = parse_scalar(args[1])
    cy = parse_scalar(args[2])
    cz = parse_scalar(args[3])
    n = len(U)
    if not (len(cx) == len(cy) == len(cz) == n):
        raise SystemExit(f"size mismatch: U {n}, Cx {len(cx)}, Cy {len(cy)}, Cz {len(cz)}")

    mags = [(u[0] ** 2 + u[1] ** 2 + u[2] ** 2) ** 0.5 for u in U]

    # box extents from the cell centres, and the aircraft bbox from the gmsh audit
    bx = (min(cx), max(cx))
    by = (min(cy), max(cy))
    bz = (min(cz), max(cz))
    AC = {"x": (-0.802, 0.798), "y": (-0.138, 0.258), "z": (-0.426, 0.426)}

    print(f"cells: {n}")
    print(f"domain   x {bx[0]:+.4f}..{bx[1]:+.4f}  y {by[0]:+.4f}..{by[1]:+.4f}  z {bz[0]:+.4f}..{bz[1]:+.4f}")
    print(f"aircraft x {AC['x'][0]:+.4f}..{AC['x'][1]:+.4f}  "
          f"y {AC['y'][0]:+.4f}..{AC['y'][1]:+.4f}  z {AC['z'][0]:+.4f}..{AC['z'][1]:+.4f}")

    order = sorted(range(n), key=lambda i: mags[i], reverse=True)

    def classify(i):
        """Where is cell i: near the box wall, near a box edge/corner, or interior?"""
        x, y, z = cx[i], cy[i], cz[i]
        # distance to nearest box face, as a fraction of that axis's half-width
        dx = min(x - bx[0], bx[1] - x) / (0.5 * (bx[1] - bx[0]))
        dy = min(y - by[0], by[1] - y) / (0.5 * (by[1] - by[0]))
        dz = min(z - bz[0], bz[1] - z) / (0.5 * (bz[1] - bz[0]))
        near_face = sum(1 for d in (dx, dy, dz) if d < 0.02)
        # inside the aircraft bbox means it is beside/at the body
        in_body = (AC["x"][0] - 0.05 <= x <= AC["x"][1] + 0.05 and
                   AC["y"][0] - 0.05 <= y <= AC["y"][1] + 0.05 and
                   AC["z"][0] - 0.05 <= z <= AC["z"][1] + 0.05)
        if in_body:
            return "near aircraft"
        if near_face >= 2:
            return "box edge/corner"
        if near_face == 1:
            return "box face"
        return "interior"

    print(f"\ntop {topn} cells by |U|:")
    print(f"{'idx':>8} {'|U| m/s':>12} {'x':>9} {'y':>9} {'z':>9}  where")
    buckets = {}
    for i in order[:topn]:
        where = classify(i)
        buckets[where] = buckets.get(where, 0) + 1
        print(f"{i:8d} {mags[i]:12.4e} {cx[i]:9.4f} {cy[i]:9.4f} {cz[i]:9.4f}  {where}")

    print(f"\nbuckets over the top {topn}: {buckets}")

    # how many cells overall are absurd?
    for cut in (1e3, 1e4, 1e5, 1e6):
        k = sum(1 for m in mags if m > cut)
        print(f"  cells with |U| > {cut:.0e} m/s: {k}")

    print("\nreading:")
    top_where = classify(order[0])
    if top_where == "near aircraft":
        print("  the runaway sits on the body -> Phi is not respecting the wall;")
        print("  check that the aircraft patch is actually a wall for potentialFoam")
    elif top_where in ("box face", "box edge/corner"):
        print("  the runaway sits on the box boundary -> the six-face inletOutlet")
        print("  has no consistent net-flux constraint. Use `pressureInletOutletVelocity`")
        print("  with a single inflow face, or set freestreamVelocity/freestream on")
        print("  the farfield and let the solver own the split.")
        return 1
    else:
        print("  the runaway is interior -> consistent with a mesh defect, not the BCs.")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
