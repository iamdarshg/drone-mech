"""Red test for verify-inlet-report.py.

The verifier's constants were rewritten in this session to the 6S operating
point.  That is exactly the move that can turn a verifier into a rubber stamp,
so this script proves the checks still BIND: it mutates the report and the
source data in several independent ways and requires each mutant to fail.

A mutant that survives is reported as a HOLE and the run exits non-zero.
"""
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
REPORT = HERE / "REPORT_INLET_TWR.md"
VERIFY = HERE / "verify-inlet-report.py"

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

original = REPORT.read_text(encoding="utf-8")
TMP = pathlib.Path(tempfile.mkdtemp(prefix="redtest-inlet-"))


def run_verifier(report_text):
    """Copy the verifier, point it at a mutant report, and run it.

    verify-inlet-report.py hardcodes the absolute REPORT path, so the copy's
    REPORT constant is rewritten to the mutant file.  Without this the copy
    would quietly grade the ORIGINAL report and every mutant would look either
    spuriously caught or spuriously clean.
    """
    work = pathlib.Path(tempfile.mkdtemp(dir=TMP))
    mutant = work / REPORT.name
    mutant.write_text(report_text, encoding="utf-8", newline="\n")

    src = VERIFY.read_text(encoding="utf-8")
    # a lambda replacement: a raw Windows path in the template would be read as
    # a backreference ("bad escape \\U" from D:\\U...), so never pass it literally
    patched, n = re.subn(r'^REPORT = r".*?"$',
                         lambda m: f'REPORT = r"{mutant}"', src,
                         count=1, flags=re.M)
    if n != 1:
        raise RuntimeError(f"could not redirect REPORT in the verifier (n={n})")
    (work / VERIFY.name).write_text(patched, encoding="utf-8", newline="\n")

    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    p = subprocess.run([sys.executable, str(work / VERIFY.name)],
                       capture_output=True, text=True, env=env, cwd=str(work))
    return p.returncode, p.stdout + p.stderr


MUTANTS = []


def mutant(name, old, new, expect_text_in=None):
    MUTANTS.append((name, old, new, expect_text_in))


# 1. the stale bench-point loss must be rejected if reintroduced
mutant("reinstate the bench-point loss 9.43 N",
       "**7.421 N** it currently loses", "**9.43 N** it currently loses",
       "9.43 N")

# 2. the 8.5 s bound must not be quoted at its bench value
mutant("quote the bench 8.5 s bound 214 km/h",
       "buys **168.8 km/h** (vanes closed)", "buys **214 km/h** (vanes closed)",
       "168.8 km/h")

# 3. the capture area at 350 km/h
mutant("corrupt the 350 km/h capture area",
       "| 350 | 2 337 mm² | **0.549**", "| 350 | 2 637 mm² | **0.549**",
       "350 row capture-area")

# 4. the spillage drag (the report wraps this line, so match across the break)
mutant("corrupt the 0.45 spillage drag",
       "3.34 / 5.01 /\n6.68 N", "3.34 / 4.21 /\n6.68 N",
       "spillage")

# 5. the throat Mach
mutant("corrupt the design throat Mach",
       "the throat sits at **Mach 0.157**", "the throat sits at **Mach 0.177**",
       "throat Mach")

# 6. the mechanism table's T/W after
mutant("corrupt the lip T/W after",
       "+6.24 N, T/W 0.562→0.782", "+6.24 N, T/W 0.562→0.752",
       "0.782")

# 7. the loss as a fraction of rotor thrust
mutant("corrupt the 31.3 % share",
       "31.3 % of rotor thrust at", "37.5 % of rotor thrust at", "31.3 %")

# 8. the lip/area ratio (three mentions in the report; the count check binds)
mutant("corrupt one 2.04x mention",
       "2.04\u00d7 more,", "1.44\u00d7 more,", "2.04x")
# 9. the CD0 threshold
mutant("corrupt the CD0 threshold",
       "**CD0 < 0.0093**", "**CD0 < 0.0390**", "0.0093")


def main():
    # control: the unmutated report must PASS
    rc, out = run_verifier(original)
    ok = (rc == 0)
    print(f"[control] clean report -> rc {rc} (want 0) "
          f"{'PASS' if ok else 'FAIL'}")
    if not ok:
        print(out[-1500:])
        shutil.rmtree(TMP, ignore_errors=True)
        return 1

    holes = 0
    for name, old, new, expect in MUTANTS:
        if old not in original:
            print(f"[SKIP]   {name}: pattern absent from the report")
            holes += 1
            continue
        rc, out = run_verifier(original.replace(old, new, 1))
        caught = rc != 0
        named = (expect is None) or (expect in out)
        if caught and named:
            print(f"[caught] {name}")
        else:
            print(f"[HOLE]   {name}: rc {rc}, named={named}")
            holes += 1

    print(f"\n{len(MUTANTS)} mutants, {len(MUTANTS)-holes} caught, {holes} hole(s)")
    shutil.rmtree(TMP, ignore_errors=True)
    return 0 if holes == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
