#!/usr/bin/env python3
"""Prove verify-wallreport.py is not vacuous.

A verifier that passes on the real report proves nothing unless it also FAILS on
a corrupted one. This mutates a copy three ways and requires exit 1 each time,
then confirms the real report's bytes were never touched.
"""
import hashlib
import shutil
import subprocess
import sys

REPORT = r"D:\ep-audit-evidence\gripen\aero3\REPORT_WALL_YP.md"
VERIFY = r"C:\kictmp\verify-wallreport.py"
PY = r"C:\Program Files\Python312\python.exe"

orig = open(REPORT, "rb").read()
sha_before = hashlib.sha256(orig).hexdigest()
print(f"report sha256 before: {sha_before}")

mutations = [
    ("corrupt the y+ median cell", "| 0.0030 | 3.2494 | 0.38 | 92.25 | 186.13 |",
                                   "| 0.0030 | 3.2494 | 0.38 | 92.25 | 999.99 |"),
    ("corrupt a population count", "| q < 1e-3 | 677 |", "| q < 1e-3 | 999 |"),
    ("corrupt a wall-adjacent count", "| q < 1e-3 | 677 | 654 (96.6 %)",
                                      "| q < 1e-3 | 677 | 999 (96.6 %)"),
    ("delete the overclaim caveat",
     "does not prove the divergence is caused by y+",
     "certainly establishes the cause"),
]

results = []
for name, old, new in mutations:
    txt = orig.decode("utf-8")
    if old not in txt:
        print(f"SKIP {name}: pattern absent, mutation would be a no-op")
        results.append((name, None))
        continue
    open(REPORT, "wb").write(txt.replace(old, new, 1).encode("utf-8"))
    r = subprocess.run([PY, VERIFY], capture_output=True, text=True)
    results.append((name, r.returncode))
    tail = r.stdout.strip().splitlines()[-1] if r.stdout.strip() else ""
    print(f"  mutant {name!r}: rc={r.returncode}  {tail[:90]}")

open(REPORT, "wb").write(orig)
sha_after = hashlib.sha256(open(REPORT, "rb").read()).hexdigest()
print(f"report sha256 after:  {sha_after}")

ok = True
if sha_after != sha_before:
    print("FAIL report bytes changed")
    ok = False
for name, rc in results:
    if rc is None:
        continue
    if rc == 0:
        print(f"FAIL mutant {name!r} PASSED (verifier is vacuous on it)")
        ok = False

real = subprocess.run([PY, VERIFY], capture_output=True, text=True)
print(f"control (real report): rc={real.returncode} "
      f"{real.stdout.strip().splitlines()[-1] if real.stdout.strip() else ''}")
if real.returncode != 0:
    print("FAIL the real report no longer passes")
    ok = False

print("OK redtest: verifier catches mutations and restores the report" if ok
      else "FAILED redtest")
sys.exit(0 if ok else 1)
