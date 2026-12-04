#!/usr/bin/env python3
"""Red test: the ortho verifier must FAIL when the report is wrong.

A gate that has only ever printed OK is not evidence. This makes three separate
corruptions of REPORT_ORTHO_AB.md on a COPY, points the verifier at each, and
requires a non-zero exit. The real report is restored from its hash first and its
hash is re-checked afterwards, so a failed restore cannot pass silently.
"""
import hashlib
import shutil
import subprocess
import sys
import os

REAL = r"D:\ep-audit-evidence\gripen\aero3\REPORT_ORTHO_AB.md"
COPY = r"C:\kictmp\report-mutant.md"
VER = r"C:\kictmp\verify-ortho-report.py"
PY = r"C:\Program Files\Python312\python.exe"


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


# The verifier reads a hard-coded path; make it honour an argv override so the
# copies can be tested without touching the real file.
src = open(VER, encoding="utf-8").read()
if "sys.argv[1]" not in src:
    src = src.replace(
        'REPORT = r"D:\\ep-audit-evidence\\gripen\\aero3\\REPORT_ORTHO_AB.md"',
        'REPORT = sys.argv[1] if len(sys.argv) > 1 else '
        'r"D:\\ep-audit-evidence\\gripen\\aero3\\REPORT_ORTHO_AB.md"')
    open(VER, "w", encoding="utf-8").write(src)
    print("patched verifier to accept an argv report path")

before = sha(REAL)
shutil.copy2(REAL, COPY)

MUTANTS = [
    ("swap the 1.121e6 ratio for the old wrong 23x",
     "1.121e6x", "23x"),
    ("claim the aspect is 4462.7",
     "these are voxel-surface artifacts", "aspect 4462.7; these are voxel-surface artifacts"),
    ("invent a bounding-k count of 99 for base",
     "| 7.737e11 | 25 | t=18 |", "| 7.737e11 | 99 | t=18 |"),
]


def run(report):
    r = subprocess.run([PY, VER, report], capture_output=True, text=True)
    tail = [l for l in r.stdout.splitlines() if l.startswith("  [BAD]")]
    return r.returncode, tail


fails = []
print("\ncontrol: the unmodified copy must PASS")
rc, bad = run(COPY)
print(f"  exit={rc}  (expect 0)  bad={len(bad)}")
if rc != 0:
    fails.append("control copy did not pass — the verifier is red for the wrong reason")

for desc, old, new in MUTANTS:
    text = open(REAL, encoding="utf-8").read()
    if old not in text:
        print(f"SKIP: pattern not found for {desc!r}")
        fails.append(f"could not build mutant: {desc}")
        continue
    open(COPY, "w", encoding="utf-8").write(text.replace(old, new, 1))
    rc, bad = run(COPY)
    print(f"\nmutant: {desc}")
    print(f"  exit={rc}  (expect non-zero)")
    for b in bad[:4]:
        print("   ", b.strip())
    if rc == 0:
        fails.append(f"mutant NOT caught: {desc}")

shutil.copy2(REAL, COPY)
if sha(REAL) != before:
    fails.append("REAL REPORT CORRUPTED — restore failed")

after = sha(REAL)
print(f"\nreal report sha256 unchanged: {before == after}")
print(f"  {before}")
print(f"  {after}")
os.remove(COPY)
print(f"removed {COPY}")

if fails:
    print("\nRED TEST FAILED:")
    for f in fails:
        print("  -", f)
    sys.exit(1)
print("\nall three mutants caught; the verifier is not vacuous")
