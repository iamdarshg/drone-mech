"""Prove the MASTER.md section-6.3 gate can fail.

A gate that reads a table is only a gate if a corrupted cell turns it red. There
are three mutants: the fin ratio reverting to the 75 m/s value, the wing ratio
fabricated, and the crossing temperature moved. The file is restored from a byte
copy and the SHA-256 is checked afterwards, so a surviving mutant cannot leave a
mutated MASTER.md behind.
"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
import shutil, subprocess, hashlib
M=os.path.join(HERE,"..","..","MASTER.md")
V=os.path.join(HERE,"verify_coupled_report.py")
orig=open(M,"rb").read(); h0=hashlib.sha256(orig).hexdigest()
def run():
    r=subprocess.run(["python",V],capture_output=True,text=True,encoding="utf-8",errors="replace")
    return r.returncode, [l for l in r.stdout.splitlines() if "MASTER 6.3" in l and ("PASS" in l or "FAIL" in l)]
try:
    rc0,rows0=run(); print("control rc=%s"%rc0); [print("   ",x) for x in rows0]
    assert rc0==0, "control must be green"
    for mut,label in (("| fin | 85.933, 141.385 | 147.424 | 266.907 | 1.966 | **1.106** | 2.002 |",
                       "| fin | 85.933, 141.385 | 147.424 | 266.907 | 1.966 | **1.966** | 2.002 |"),
                      ("| wing | 96.253, 161.277 | 192.638 | 360.785 | 2.569 | **1.445** | 2.706 |",
                       "| wing | 96.253, 161.277 | 192.638 | 360.785 | 2.569 | **1.000** | 2.706 |"),
                      ("39.16","39.99")):
        s=orig.decode("utf-8")
        assert mut in s, "mutation target missing: %s"%mut[:40]
        open(M,"w",encoding="utf-8",newline="\n").write(s.replace(mut,mut.split("|")[0] if False else (
            "| fin | 85.933, 141.385 | 147.424 | 266.907 | 1.966 | **1.966** | 2.002 |" if "fin |" in mut else
            "| wing | 96.253, 161.277 | 192.638 | 360.785 | 2.569 | **1.000** | 2.706 |" if "wing |" in mut else
            "39.99")))
        rc,rows=run()
        caught = rc!=0 and any("FAIL" in x for x in rows)
        print("mutant %-28s rc=%s caught=%s" % (label if False else mut[:26], rc, caught))
        for x in rows:
            if "FAIL" in x: print("      ",x)
        assert caught, "MUTANT SURVIVED: %s" % mut[:40]
finally:
    open(M,"wb").write(orig)
print("\nrestored sha match:", hashlib.sha256(open(M,"rb").read()).hexdigest()==h0)
