"""Decide whether an OpenFOAM run actually succeeded, from the log.

Every gate I built during this investigation was wrong at least once, in the same
way: it trusted something that does not mean what it looks like.

  * `checkMesh` exits 0 while printing "Failed 5 mesh checks". Verified twice,
    deliberately. A gate on the exit code passes a mesh that five checks reject.
  * `simpleFoam` exits 0 while diverging. Run 3 reached Time = 300 and returned
    0 with the sum of forces at 1.29e127 and then -4.42e132, and 147 bounding-k
    events. Reaching the end time is not convergence.
  * `checkMesh` with and without -allGeometry -allTopology reports different
    failure COUNTS for the same mesh. That is the flags, not the mesh. I nearly
    recorded a patch-type fix as a mesh improvement because of it.

So this module reads the numbers instead: it refuses to call a run converged
unless the forces are finite and settled, and it reports the flags a checkMesh
result was produced with so two results cannot be compared by accident.

Run it on the logs in /root/aero/gripen_case:

    python solver-gate.py log.simpleFoam3 log.laminar
    python solver-gate.py --checkmesh log.checkMesh

Exit codes: 0 trusted result, 1 the run did not converge, 2 could not judge.
"""
import math
import re
import sys

# Anything above this magnitude in a force report is not a force, it is a
# numerical explosion. The aircraft is 2 kg; a force of 1e6 N is already absurd.
FORCE_SANE_N = 1.0e6

# A converged run must have the last forces within this fraction of the forces a
# few reports earlier, otherwise it is still moving (or oscillating).
SETTLED_TOL = 0.02


def parse_forces(lines):
    """Pull (time, (fx, fy, fz)) out of forces function-object output."""
    out = []
    t = None
    for line in lines:
        m = re.match(r"^Time = ([\d.eE+-]+)", line)
        if m:
            t = float(m.group(1))
            continue
        if "Sum of forces" in line:
            continue
        m = re.match(r"^\s*Total\s*:\s*\(([^)]+)\)", line)
        if m and t is not None:
            parts = m.group(1).split()
            if len(parts) == 3:
                try:
                    fx, fy, fz = (float(p) for p in parts)
                except ValueError:
                    continue
                out.append((t, (fx, fy, fz)))
    return out


def judge_solver(path):
    with open(path, "r", errors="replace") as fh:
        lines = fh.readlines()

    facts = {}
    facts["reached"] = None
    for line in lines:
        m = re.match(r"^Time = ([\d.eE+-]+)", line)
        if m:
            facts["reached"] = float(m.group(1))

    fatal = [ln.strip() for ln in lines if "FOAM FATAL" in ln]
    facts["fatal"] = fatal[0] if fatal else None
    facts["bad_alloc"] = any("bad_alloc" in ln for ln in lines)
    facts["bounding_k"] = sum(1 for ln in lines if "bounding k" in ln)

    forces = parse_forces(lines)
    facts["force_samples"] = len(forces)

    if not forces:
        facts["verdict"] = "UNJUDGEABLE"
        facts["why"] = "no force reports in the log, so there is nothing to converge"
        return facts

    mags = [math.sqrt(fx * fx + fy * fy + fz * fz) for _, (fx, fy, fz) in forces]
    facts["force_max"] = max(mags)
    facts["force_last"] = mags[-1]
    facts["force_first"] = mags[0]

    nonfinite = sum(1 for m in mags if not math.isfinite(m))
    facts["nonfinite"] = nonfinite

    if facts["fatal"]:
        facts["verdict"] = "FAILED"
        facts["why"] = "FOAM FATAL: " + facts["fatal"]
    elif facts["bad_alloc"]:
        facts["verdict"] = "FAILED"
        facts["why"] = "ran out of memory (bad_alloc) - not a physics result"
    elif nonfinite:
        facts["verdict"] = "DIVERGED"
        facts["why"] = f"{nonfinite} non-finite force reports"
    elif facts["force_max"] > FORCE_SANE_N:
        facts["verdict"] = "DIVERGED"
        facts["why"] = (
            f"peak |F| = {facts['force_max']:.3e} N exceeds {FORCE_SANE_N:.0e} N; "
            f"exit code and endTime say nothing about this"
        )
    else:
        # Settled? Compare the last two reports.
        if len(mags) >= 2 and mags[-2] > 0:
            drift = abs(mags[-1] - mags[-2]) / mags[-2]
            facts["force_drift"] = drift
            if drift > SETTLED_TOL:
                facts["verdict"] = "UNCONVERGED"
                facts["why"] = (
                    f"last two force reports differ by {drift*100:.2f}%, above "
                    f"{SETTLED_TOL*100:.0f}% - still moving"
                )
                return facts
        facts["verdict"] = "CONVERGED"
        facts["why"] = (
            f"finite and settled: |F| peak {facts['force_max']:.4g} N, "
            f"last {facts['force_last']:.4g} N"
        )
    return facts


def judge_checkmesh(path):
    with open(path, "r", errors="replace") as fh:
        text = fh.read()

    facts = {}
    m = re.search(r"Failed (\d+) mesh checks", text)
    facts["failed_checks"] = int(m.group(1)) if m else 0
    facts["mesh_ok"] = "Mesh OK" in text

    # Which flags produced this? Comparing a default run with a -allGeometry run
    # is comparing two different tests.
    facts["all_geometry"] = "-allGeometry" in text
    facts["all_topology"] = "-allTopology" in text

    facts["failures"] = [
        ln.strip()
        for ln in text.splitlines()
        if ln.strip().startswith("***") or ln.strip().startswith("*Number")
    ]

    if facts["failed_checks"]:
        facts["verdict"] = "FAILED_CHECKS"
        facts["why"] = (
            f"{facts['failed_checks']} check(s) failed; note checkMesh still exits 0"
        )
    elif facts["mesh_ok"]:
        facts["verdict"] = "OK"
        facts["why"] = "Mesh OK"
    else:
        facts["verdict"] = "UNJUDGEABLE"
        facts["why"] = "neither 'Mesh OK' nor 'Failed N mesh checks' present"
    return facts


def report(label, facts):
    print(f"--- {label}")
    for k in sorted(facts):
        if k in ("why", "verdict"):
            continue
        print(f"    {k:16s} {facts[k]}")
    print(f"    {'verdict':16s} {facts['verdict']}")
    print(f"    {'why':16s} {facts['why']}")


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    mode = "solver"
    paths = []
    for a in argv:
        if a == "--checkmesh":
            mode = "checkmesh"
        else:
            paths.append(a)
    if not paths:
        print(__doc__)
        return 2

    worst = 0
    for p in paths:
        try:
            facts = judge_checkmesh(p) if mode == "checkmesh" else judge_solver(p)
        except FileNotFoundError:
            print(f"--- {p}\n    UNJUDGEABLE  file not found")
            worst = max(worst, 2)
            continue
        report(p, facts)
        v = facts["verdict"]
        if v in ("DIVERGED", "FAILED", "FAILED_CHECKS", "UNCONVERGED"):
            worst = max(worst, 1)
        elif v in ("UNJUDGEABLE",):
            worst = max(worst, 2)
    return worst


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
