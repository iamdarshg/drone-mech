#!/usr/bin/env python3
"""Extract the forces history from a simpleFoam log.

The function object's own `writeInterval 100` means no postProcessing/*.dat appears
for a 60-step run, so the only record is the block it prints each step:

    forces forces write:
        Sum of forces
            Total    : (x y z)
            Pressure : (...)
            Viscous  : (...)

This parses that stream into a serialisable history and reports the drag force
(x component) the way the case defines it: freestream along +x.
"""
import re
import sys
import json

path = sys.argv[1]
out = sys.argv[2] if len(sys.argv) > 2 else None

text = open(path, errors="replace").read()
lines = text.splitlines()

# walk the log, tracking the current Time and the last "Sum of forces / Total"
cur_t = None
rows = []
i = 0
while i < len(lines):
    ln = lines[i]
    m = re.match(r"^Time = (\S+)", ln)
    if m:
        cur_t = float(m.group(1))
        i += 1
        continue
    if "Sum of forces" in ln:
        # the Total line is the first one after this header
        for j in range(i + 1, min(i + 6, len(lines))):
            mt = re.search(r"Total\s*:\s*\(([^)]*)\)", lines[j])
            if mt:
                comps = [float(v) for v in mt.group(1).split()]
                if len(comps) == 3 and cur_t is not None:
                    rows.append(dict(t=cur_t, fx=comps[0], fy=comps[1], fz=comps[2]))
                break
    i += 1

if not rows:
    print(f"FAIL no 'Sum of forces / Total' rows found in {path}")
    sys.exit(2)

# de-duplicate: each step prints under "forces forces write:" but the initial
# "forces forces:" block can repeat the same time; keep the LAST per time value
dedup = {}
for r in rows:
    dedup[r["t"]] = r
rows = [dedup[k] for k in sorted(dedup)]

print(f"parsed {len(rows)} force reports from {path}")
print(f"  first t={rows[0]['t']}  Total=({rows[0]['fx']:.6g} {rows[0]['fy']:.6g} {rows[0]['fz']:.6g})")
print(f"  last  t={rows[-1]['t']}  Total=({rows[-1]['fx']:.6g} {rows[-1]['fy']:.6g} {rows[-1]['fz']:.6g})")

mag = [abs(r["fx"]) for r in rows]
peak = max(mag)
print(f"  |fx| peak {peak:.6g} N at t={rows[mag.index(peak)]['t']}")

# physical sanity: a 1.6 m airframe at 83.9 m/s has drag order 1-50 N
sane = [r for r in rows if abs(r["fx"]) < 1e4]
print(f"  steps with |fx| < 1e4 N (plausible): {len(sane)} of {len(rows)}")
if sane:
    last = sane[-1]
    print(f"  last plausible: t={last['t']} fx={last['fx']:.4f} N")

if out:
    json.dump(rows, open(out, "w"), indent=1)
    print(f"wrote {out}")
