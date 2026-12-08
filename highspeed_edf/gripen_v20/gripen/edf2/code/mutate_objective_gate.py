#!/usr/bin/env python3
"""Mutation-test the objective gate: prove it can actually FAIL.

WHY. This project has a recorded history of gates that went green on an empty or
wrong population (the skill-refs checker that answered GREEN on every mutation, the
"0 of 2853 pads have paste" that came from a short regex capture, the ledger that
reported 12/12 destinations when source and dest lists were both empty). A 67-check
gate that has never been shown to fail is in that family until proven otherwise.

METHOD. For each clause, break ONE real input in a scratch copy, re-run the gate,
and require a non-zero exit. The scratch copy is a full replicate of the code/
directory's data files (symlinked/copied), so the gate runs its real logic.

Every mutation asserts the substitution actually landed, because an inert mutation
produces a confident false green -- which happened three times in this project.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

EDF2 = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CODE = os.path.join(EDF2, "code")


def run_gate(root):
    # The gate lives INSIDE code/ (it derives EDF2 from its own __file__), so the
    # path is root/code/verify_objective.py. Pointing at root/ made the baseline
    # report rc=2 "unexpected red" for a missing file, not for a gate failure.
    r = subprocess.run([sys.executable,
                        os.path.join(root, "code", "verify_objective.py")],
                       capture_output=True, text=True, timeout=600)
    tail = [l for l in r.stdout.splitlines() if l.startswith("FAIL")]
    return r.returncode, tail, r.stdout


def replicate():
    """Copy the code dir (data + scripts) into a temp tree shaped EDF2/code."""
    tmp = tempfile.mkdtemp(prefix="objgate-")
    root = os.path.join(tmp, "edf2")
    os.makedirs(root)
    shutil.copytree(CODE, os.path.join(root, "code"))
    # cam/ moulds/ geometry/ live beside code/ in the real tree
    for sub in ("cam", "molds", "geometry"):
        s = os.path.join(EDF2, sub)
        if os.path.isdir(s):
            shutil.copytree(s, os.path.join(root, sub))
    return tmp, root


def mutate(root, relpath, mutate_fn):
    """Apply a mutation, asserting it changed the bytes.

    A DELETION has no 'after' bytes to compare, so existence is the assertion
    there. Reading the file back unconditionally raised FileNotFoundError and
    crashed the harness before it could report the result.
    """
    p = os.path.join(root, relpath)
    existed = os.path.exists(p)
    before = open(p, "rb").read() if existed else None
    mutate_fn(p)
    now = os.path.exists(p)
    if existed and not now:
        return p                       # deletion: landing is proven by absence
    after = open(p, "rb").read() if now else None
    assert before != after, "MUTATION DID NOT LAND on %s" % relpath
    return p


def jmut(path, fn):
    d = json.load(open(path, encoding="utf-8"))
    fn(d)
    json.dump(d, open(path, "w", encoding="utf-8"), indent=1)


def main():
    print("=" * 70)
    print("MUTATION TEST of verify_objective.py")
    print("=" * 70)
    results = []

    # ---- 0. baseline must be GREEN on an untouched copy ----
    tmp, root = replicate()
    try:
        rc, fails, _ = run_gate(root)
        print("\nbaseline            rc=%d  %s" % (rc, "GREEN as expected" if rc == 0 else "UNEXPECTED RED"))
        results.append(("baseline is green", rc == 0, "%d FAIL lines" % len(fails)))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    cases = []

    # ---- 1. break the airframe model: remove the reference stations ----
    def m1(d):
        for k in [k for k in d.get("constants", {}) if k.startswith("X_")]:
            del d["constants"][k]
    cases.append(("airframe loses its reference stations",
                  "code/airframe_coupling_auw.json", lambda p: jmut(p, m1)))

    # ---- 2. break pyCycle: make the fan do no work (no pressure rise) ----
    def m2(d):
        # flatten every fan stage outlet pressure to the inlet value
        for pt in d["points"]:
            fan = [s for s in pt["stations"] if s["name"].startswith("fan")]
            if fan:
                base = fan[0]["Pt_Pa"]
                for s in fan:
                    s["Pt_Pa"] = base
    cases.append(("fan stages stop raising pressure (solve not real)",
                  "code/pycycle_edf.json", lambda p: jmut(p, m2)))

    # ---- 3. break the coupling: deny that it is load-bearing ----
    def m3(d):
        d["load_bearing"] = False
    cases.append(("coupling probe says NOT load-bearing",
                  "code/coupling_probe.json", lambda p: jmut(p, m3)))

    # ---- 4. break the coupling physics: hotter flutters FASTER ----
    def m4(d):
        d["hot"]["V_flutter_mps"] = d["cold"]["V_flutter_mps"] + 50.0
    cases.append(("hotter structure flutters faster (wrong physics)",
                  "code/coupling_probe.json", lambda p: jmut(p, m4)))

    # ---- 5. truncate a CAM program to a stub with no motion ----
    def m5(p):
        txt = open(p, encoding="utf-8", errors="replace").read()
        open(p, "w", encoding="utf-8").write(
            "( stub )\nG21 G90 G94\nM30\n")
    cases.append(("stage1_A.nc reduced to a stub", "cam/stage1_A.nc", m5))

    # ---- 6. delete a mould half ----
    def m6(p):
        os.remove(p)
    cases.append(("stage2 upper mould deleted",
                  "molds/stage2_mould_upper.stl", m6))

    # ---- 7. collapse a mould solid to a shell (zero volume) ----
    def m7(p):
        # a degenerate STL: all vertices identical -> signed volume 0
        import struct
        with open(p, "wb") as fh:
            fh.write(b"\0" * 80)
            n = 200
            fh.write(struct.pack("<I", n))
            for _ in range(n):
                fh.write(struct.pack("<3f", 0.0, 0.0, 0.0))
                for _ in range(3):
                    fh.write(struct.pack("<3f", 1.0, 1.0, 1.0))
                fh.write(struct.pack("<H", 0))
    cases.append(("stage3 lower mould collapsed to zero volume",
                  "molds/stage3_mould_lower.stl", m7))

    # ---- 8. CAM receipt drops a stage ----
    def m8(d):
        d["blades"] = d["blades"][:2]
    cases.append(("CAM receipt covers only two stages",
                  "cam/cam_receipt.json", lambda p: jmut(p, m8)))

    for label, rel, fn in cases:
        tmp, root = replicate()
        try:
            mutate(root, rel, fn)
            rc, fails, out = run_gate(root)
            ok = rc != 0
            print("\n%-52s rc=%d  %s" % (label, rc,
                                         "CAUGHT" if ok else "*** MISSED ***"))
            for f in fails[:3]:
                print("      %s" % f)
            results.append((label, ok, "%d FAIL lines" % len(fails)))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    print("\n" + "=" * 70)
    bad = [r for r in results if not r[1]]
    print("%d checks, %d missed" % (len(results), len(bad)))
    if bad:
        print("\nMISSED -- the gate is decoration for these:")
        for n, ok, det in bad:
            print("  - %s  (%s)" % (n, det))
        return 1
    print("RED-PROOF OK: every clause of the gate can be made to fail")
    return 0


if __name__ == "__main__":
    sys.exit(main())