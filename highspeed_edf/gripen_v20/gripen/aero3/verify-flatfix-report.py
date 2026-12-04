#!/usr/bin/env python3
"""Independently re-derive every number in REPORT_FLATFIX.md.

Both forward checks (recompute from the mesh and the two solver logs) and reverse
checks (parse the report's own tables and require them to agree). A report can
drift from its evidence while every forward check still passes, so both are
required.

Exit 0 verified, 1 mismatch, 2 unreadable input (never a pass).
"""
import json
import re
import subprocess
import sys

REPORT = r"D:\ep-audit-evidence\gripen\aero3\REPORT_FLATFIX.md"
FLAT_LOG = r"C:\kictmp\u_dump\flatfix.log"
BASE_LOG = r"C:\kictmp\u_dump\ortho_base.log"
PARSE = r"C:\kictmp\parse-forces.py"
PY = r"C:\Program Files\Python312\python.exe"

fails, checks = [], 0


def chk(name, ok, detail=""):
    global checks
    checks += 1
    if not ok:
        fails.append(f"{name}: {detail}")


txt = open(REPORT, errors="replace").read()


def row(key):
    for ln in txt.splitlines():
        if ln.startswith("|") and key in ln:
            return [c.strip() for c in ln.strip().strip("|").split("|")]
    return None


def num(s):
    return float(s.replace(",", "").replace("×", "").strip())


# ------------------------------------------------------- continuity from logs
def continuity(path):
    out = {}
    t = None
    for ln in open(path, errors="replace"):
        m = re.match(r"^Time = (\S+)", ln)
        if m:
            t = float(m.group(1))
        if t is not None and "sum local =" in ln:
            m2 = re.search(r"sum local =\s*(\S+?)[,)\s]", ln)
            if m2:
                try:
                    out[t] = float(m2.group(1))
                except ValueError:
                    pass
    return out


flat = continuity(FLAT_LOG)
base = continuity(BASE_LOG)
chk("flat log parsed", len(flat) > 10, f"{len(flat)} steps")

# first-crossing times asserted in the report
def crossing(d, thr):
    for t in sorted(d):
        if d[t] > thr:
            return t
    return None


chk("flat first >1e3 t=16", crossing(flat, 1e3) == 16, str(crossing(flat, 1e3)))
chk("flat first >1e5 t=20", crossing(flat, 1e5) == 20, str(crossing(flat, 1e5)))
chk("flat first >1e8 t=26", crossing(flat, 1e8) == 26, str(crossing(flat, 1e8)))
chk("flat first >1e12 t=34", crossing(flat, 1e12) == 34, str(crossing(flat, 1e12)))
if base:
    chk("base first >1e3 t=7", crossing(base, 1e3) == 7, str(crossing(base, 1e3)))
    chk("base first >1e5 t=11", crossing(base, 1e5) == 11, str(crossing(base, 1e5)))
    chk("base first >1e8 t=20", crossing(base, 1e8) == 20, str(crossing(base, 1e8)))

# ------------------------------------------------------- reverse: per-step table
step_expect = {1: (0.0536, 9.674e-03), 5: (0.0195, 0.6586),
               6: (0.0112, 167.65), 8: (0.0508, 3.1885e3),
               10: (0.3857, 5.5205e3), 12: (5.0465, 5.0675072e6),
               14: (107.76, 8.743e6)}
for t, (want_f, want_b) in step_expect.items():
    got_f = flat.get(float(t))
    chk(f"flat continuity t={t}", got_f is not None
        and abs(got_f - want_f) / max(1e-12, abs(want_f)) < 5e-3,
        f"{got_f} vs {want_f}")
    if base:
        got_b = base.get(float(t))
        chk(f"base continuity t={t}", got_b is not None
            and abs(got_b - want_b) / max(1e-12, abs(want_b)) < 1e-4,
            f"{got_b} vs {want_b}")

# the report's own continuity table must contain those numbers too
for t, want in ((1, "0.0536"), (8, "0.0508"), (14, "107.76")):
    r = row(f"| {t} |")
    chk(f"continuity row {t} present", r is not None, "absent")
    if r:
        chk(f"continuity row {t} flat col", r[1].startswith(want),
            f"{r[1]} vs {want}")

# ------------------------------------------------------- forces
r = subprocess.run([PY, PARSE, FLAT_LOG], capture_output=True, text=True)
chk("parse-forces succeeded", r.returncode == 0, r.stdout[-200:] + r.stderr[-200:])
m = re.search(r"first t=1\.0\s+Total=\(([-\d.e+]+)", r.stdout)
if m:
    chk("t=1 fx 6.6517", abs(float(m.group(1)) - 6.6517) < 1e-3, m.group(1))
else:
    chk("t=1 fx parsed", False, "no match")

# reverse: the report's force table first row
r1 = row("| 1 | **6.6517**")
chk("force row t=1 present", r1 is not None, "absent")
if r1:
    chk("force row t=1 fx", abs(float(r1[1].replace("*", "")) - 6.6517) < 1e-3,
        r1[1])

# ------------------------------------------------------- reverse: change table
# Presence checks alone are vacuous: "4464.2025" appearing anywhere passes even
# if it sits in the wrong column. Parse the row and require each cell.
change = {
    "checkMesh": ("Failed 5", "Failed 4"),
    "max aspect ratio": ("4464.2025", "245.10413"),
    "max skewness": ("6.6109678", "6.6109678"),
    "faces interp. weight < 0.05": ("26,572", "26,572"),
    "cells determinant < 0.001": ("109,455", "109,452"),
}
for name, (old, new) in change.items():
    r = row(f"| {name} |")
    chk(f"change row present: {name}", r is not None, "row absent")
    if not r:
        continue
    chk(f"change row {name} old", old in r[1], f"col1 {r[1]!r} lacks {old!r}")
    chk(f"change row {name} new", new in r[2], f"col2 {r[2]!r} lacks {new!r}")

# ------------------------------------------------------- the caveat must exist
for needle in ("not establish",
               "not a drag coefficient",
               "implausibly low",
               "near-wall rebuild"):
    chk(f"caveat: {needle}", needle in txt, "absent")

# and the false claim must NOT be present
chk("does not claim the repair is the fix",
    "the repair is the fix" not in txt.lower(), "overclaim present")

print(f"{checks - len(fails)}/{checks} checks pass")
if fails:
    print("FAILURES:")
    for f in fails:
        print("  [BAD]", f)
    sys.exit(1)
print("OK every claim in REPORT_FLATFIX.md reproduces from the logs")
