"""Gate the long-duct MRF result: is the solver number admissible and does it agree?

WHY THIS EXISTS

The programme has had a string of results that converged beautifully and were
still wrong, because no gate checked what the number MEANT:

  - a case whose rotor carried 0.20 N, 98 % of it VISCOUS (a rotating box of air)
  - mass balance drifting -5,285 kg/s while residuals read 1.5e-4
  - a strip sweep where every point had figure of merit > 1 (momentum-impossible)

This gate checks the three things those failures had in common, on the actual
post-processing files:

  1. CONVERGENCE, on the force itself, not on a residual. The last rows of
     force.dat must agree to 1e-3 N. A residual can be small while the quantity
     of interest still walks.
  2. MASS BALANCE. The last global continuity error must be small AND the
     cumulative error must have stopped changing. A cumulative that is still
     climbing per iteration means the "converged" state is drifting.
  3. ADMISSIBILITY. The force must be pressure-dominated (a fan's load is
     pressure, not skin friction) and the point must satisfy FM <= 1, using the
     BEMT shaft power since the case does not yet write a moment.

It also recomputes the independent comparison and refuses to pass if the CFD and
the momentum-path BEMT disagree by more than the tolerance, so the agreement
cannot quietly rot.

Exit 0 only if every check passes. Exit 2 if the inputs are missing, because a
gate on an absent file is not evidence of anything.
"""
import math
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

CASE = os.environ.get("MRF_CASE", "/root/aero/mrf2_longduct")
RPM = 45500.0
VA = 149.77
RHO = 1.225
TOL_AGREE = 0.12          # 12 % CFD vs BEMT
TOL_CONV = 1e-3           # N
TOL_GLOBAL = 1e-4         # kg/s on the last timestep


def read_forces(path):
    """Return (time, total_z, pressure_z, viscous_z) rows from force.dat."""
    rows = []
    if not os.path.exists(path):
        return rows
    for line in open(path, "r", errors="replace"):
        p = line.split()
        if len(p) >= 10 and not p[0].startswith("#"):
            try:
                v = [float(x) for x in p[:10]]
            except ValueError:
                continue
            rows.append((v[0], v[3], v[6], v[9]))
    return rows


def read_scalar(path):
    rows = []
    if not os.path.exists(path):
        return rows
    for line in open(path, "r", errors="replace"):
        p = line.split()
        if len(p) >= 2 and not p[0].startswith("#"):
            try:
                rows.append((float(p[0]), float(p[1])))
            except ValueError:
                pass
    return rows


def last_continuity(logpath):
    """(global, cumulative) of the final timestep."""
    if not os.path.exists(logpath):
        return None
    g = c = None
    for line in open(logpath, "r", errors="replace"):
        m = re.search(r"global\s*=\s*([-+0-9.eE]+).*cumulative\s*=\s*([-+0-9.eE]+)",
                      line)
        if m:
            g, c = float(m.group(1)), float(m.group(2))
    return (g, c) if g is not None else None


def continuity_drift(logpath, n=25):
    """How much the cumulative moved over the last n reported steps."""
    if not os.path.exists(logpath):
        return None
    cum = []
    for line in open(logpath, "r", errors="replace"):
        m = re.search(r"cumulative\s*=\s*([-+0-9.eE]+)", line)
        if m:
            cum.append(float(m.group(1)))
    if len(cum) < n + 1:
        return None
    return abs(cum[-1] - cum[-1 - n])


def fm_of(thrust, power, mdot, va):
    p_ideal = thrust * va + thrust * thrust / (2.0 * mdot)
    return p_ideal / power if power > 1e-12 else float("inf")


def main():
    checks = []

    def check(name, ok, detail=""):
        checks.append((name, bool(ok)))
        print(("PASS " if ok else "FAIL ") + name + ("  " + detail if detail else ""))

    force_path = os.path.join(CASE, "postProcessing", "forcesRotor", "0", "force.dat")
    log_path = os.path.join(CASE, "log.simpleFoam")
    rows = read_forces(force_path)
    if len(rows) < 50:
        print("REFUSING: %d force rows found at %s" % (len(rows), force_path))
        print("A gate on an absent or short record is not evidence.")
        return 2

    last = rows[-1]
    t, fz, pz, vz = last
    print("case %s" % CASE)
    print("final t=%.0f  Fz_total %+.6f N  (pressure %+.6f, viscous %+.6f)"
          % (t, fz, pz, vz))
    print()

    # ---- 1. convergence on the force itself ------------------------------
    tail = [r[1] for r in rows[-10:]]
    spread = max(tail) - min(tail)
    check("force is converged (last 10 rows agree)", spread < TOL_CONV,
          "spread %.3e N" % spread)

    # ---- 2. mass balance --------------------------------------------------
    cont = last_continuity(log_path)
    if cont:
        g, c = cont
        check("final global continuity error is small", abs(g) < TOL_GLOBAL,
              "global %.3e kg/s, cumulative %.6f" % (g, c))
    else:
        check("final global continuity error is small", False,
              "no continuity lines found in log.simpleFoam")

    drift = continuity_drift(log_path)
    if drift is not None:
        check("cumulative continuity has stopped drifting", drift < 1e-5,
              "moved %.3e over the last 25 steps" % drift)
    else:
        check("cumulative continuity has stopped drifting", False,
              "fewer than 26 continuity lines")

    # ---- 3. admissibility -------------------------------------------------
    p_share = abs(pz) / (abs(pz) + abs(vz)) if (abs(pz) + abs(vz)) > 0 else 0.0
    check("load is pressure-dominated, as a fan's must be", p_share > 0.60,
          "pressure is %.1f %% of |Fz|" % (100.0 * p_share))

    try:
        import bemt
        import staged_blades as S
    except Exception as e:
        print("REFUSING: cannot import the BEMT path (%s)" % e)
        return 2

    pitches, va_ref = S.design_pitches()
    spec = S.STAGE_BLADES[1]
    got = S.stage_arrays(spec, 60)
    r_edges, chord, secs = got[1], got[5], got[6]
    beta_rad = [float(b) for b in pitches[1]]
    sol = bemt.solve_rotor(D=S.D_ROTOR, B=spec["B"], rpm=RPM, V0=VA,
                           rho=RHO, n=60, geom=(r_edges, chord, beta_rad),
                           sections=secs)
    t_bemt, q_bemt = float(sol["T"]), float(sol["Q"])
    omega = 2.0 * math.pi * RPM / 60.0
    p_shaft = q_bemt * omega
    a_ann = math.pi * ((S.D_ROTOR / 2.0) ** 2 - S.R_HUB ** 2)
    mdot = RHO * a_ann * VA
    fm = fm_of(fz, p_shaft, mdot, VA)

    print()
    print("  CFD  Fz        %.4f N" % fz)
    print("  BEMT T         %.4f N   (Q %.4f Nm -> shaft %.1f W)" % (t_bemt, q_bemt, p_shaft))
    print("  mdot %.5f kg/s through A %.6f m2" % (mdot, a_ann))
    print("  FM = P_ideal/P_shaft = %.4f" % fm)
    print()

    check("momentum theory is satisfied at this point (FM <= 1)", fm <= 1.0,
          "FM %.4f" % fm)
    rel = abs(fz - t_bemt) / t_bemt
    check("CFD and momentum-path BEMT agree within tolerance", rel < TOL_AGREE,
          "%.1f %% apart (CFD %.4f, BEMT %.4f)" % (100.0 * rel, fz, t_bemt))

    # ---- and against the path that was wrong ------------------------------
    try:
        fast = S.evaluate_stage(spec, pitches[1], RPM, VA, RHO)
        t_fast = float(fast["T"])
        check("the fast path is the outlier, not the CFD",
              abs(t_fast - fz) / fz > abs(t_bemt - fz) / fz,
              "fast %.3f N vs CFD %.3f N (%.1f x)"
              % (t_fast, fz, t_fast / fz))
    except Exception as e:
        print("  (fast-path comparison skipped: %s)" % e)

    fails = [n for n, ok in checks if not ok]
    print()
    print("%d checks, %d failed" % (len(checks), len(fails)))
    if fails:
        print("VERDICT: FAIL")
        for n in fails:
            print("  - " + n)
        return 1
    print("VERDICT: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())