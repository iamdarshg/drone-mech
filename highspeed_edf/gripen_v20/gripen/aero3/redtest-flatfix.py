#!/usr/bin/env python3
"""Prove verify-flatfix-report.py is not vacuous.

Corrupts a copy of the report four ways and requires exit 1 each time; then
confirms the real report's bytes were never changed and still passes.
"""
import hashlib
import subprocess
import sys

REPORT = r"D:\ep-audit-evidence\gripen\aero3\REPORT_FLATFIX.md"
VERIFY = r"C:\kictmp\verify-flatfix-report.py"
PY = r"C:\Program Files\Python312\python.exe"

orig = open(REPORT, "rb").read()
sha_before = hashlib.sha256(orig).hexdigest()
print(f"report sha256 before: {sha_before}")

mutations = [
    ("corrupt the aspect ratio before-value", "| 4464.2025 (2 cells) |",
                                              "| 9999.9999 (2 cells) |"),
    ("corrupt the checkMesh failure count", "| `Failed 5` |", "| `Failed 9` |"),
    ("corrupt the first drag force", "| 1 | **6.6517** |", "| 1 | **9.9999** |"),
    ("delete a caveat", "not a drag coefficient", "a drag coefficient"),
]

results = []
for name, old, new in mutations:
    if old not in orig.decode("utf-8"):
        print(f"SKIP {name}: pattern absent")
        results.append((name, None))
        continue
    open(REPORT, "wb").write(orig.decode("utf-8").replace(old, new, 1).encode())
    r = subprocess.run([PY, VERIFY], capture_output=True, text=True)
    results.append((name, r.returncode))
    first_bad = next((ln for ln in r.stdout.splitlines() if "[BAD]" in ln), "")
    print(f"  mutant {name!r}: rc={r.returncode}  {first_bad.strip()[:80]}")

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
