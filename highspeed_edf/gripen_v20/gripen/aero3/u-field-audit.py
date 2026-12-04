"""What did potentialFoam actually write into 0/U?

solver-gate.py read the FIRST force report of each run and they split by starting
field, not by physics:

    attempt 1  uniform 83.9 m/s start    first |F| =   565.07 N
    attempt 2  uniform, relaxed start    first |F| =  4736.21 N
    run 3      potentialFoam start       first |F| = 7.68e8 N
    laminar    potentialFoam start       first |F| = 7.68e8 N

Run 3 and the laminar arm agree to eight significant figures at 7.68e8 N. Two
independent divergences do not do that; one shared bad starting field does.

So this measures the field itself instead of guessing: parse 0/U, report the
magnitude distribution, and compare it against the 83.9 m/s the case claims.

Usage: python u-field-audit.py [path to the 0/U file]
Exit 0 if the field actually carries the freestream, 1 if it does not.
"""
import re
import sys

FREESTREAM = 83.9


def parse(path):
    text = open(path, "r", errors="replace").read()
    m = re.search(
        r"internalField\s+nonuniform\s+List<vector>\s*\n(\d+)\s*\n\((.*?)\n\)\s*;",
        text, re.S)
    if not m:
        return None, "no nonuniform List<vector> internalField block"
    n = int(m.group(1))
    vecs = re.findall(r"\(([^()]+)\)", m.group(2))
    if len(vecs) != n:
        return None, f"declared {n} vectors but parsed {len(vecs)}"
    mags = []
    for v in vecs:
        p = v.split()
        if len(p) != 3:
            continue
        try:
            x, y, z = (float(c) for c in p)
        except ValueError:
            continue
        mags.append((x * x + y * y + z * z) ** 0.5)
    if len(mags) != n:
        return None, f"parsed {len(mags)} usable vectors of {n}"
    mags.sort()
    return mags, None


def main(argv):
    path = argv[0] if argv else "0/U"
    mags, err = parse(path)
    if err:
        print(f"UNJUDGEABLE: {err}")
        return 2

    N = len(mags)
    print(f"file            : {path}")
    print(f"cells           : {N}")
    print(f"|U| min         : {mags[0]:.6e} m/s")
    print(f"|U| p01         : {mags[N // 100]:.6e}")
    print(f"|U| median      : {mags[N // 2]:.6e}")
    print(f"|U| p99         : {mags[99 * N // 100]:.6e}")
    print(f"|U| max         : {mags[-1]:.6e} m/s")

    below_1 = sum(1 for m in mags if m < 1.0)
    near_fs = sum(1 for m in mags
                  if abs(m - FREESTREAM) / FREESTREAM < 0.10)
    print(f"cells < 1 m/s           : {below_1} ({100.0 * below_1 / N:.1f} %)")
    print(f"cells within 10% of 83.9: {near_fs} ({100.0 * near_fs / N:.1f} %)")

    if near_fs < 0.01 * N:
        print("\nVERDICT: NOT a freestream. potentialFoam did not impose 83.9 m/s")
        print("  anywhere, so runs started from this file are not external-aero")
        print("  runs, and any A/B whose arms share this field cannot attribute")
        print("  the divergence to the turbulence model.")
        return 1
    print("\nVERDICT: the field carries the freestream; the start is usable.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
