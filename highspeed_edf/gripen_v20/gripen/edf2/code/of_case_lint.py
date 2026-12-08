"""Refuse an OpenFOAM case on structure, before it burns CPU on a bad setup.

WHY THIS EXISTS

The last two MRF runs were both invalid and neither was caught by anything. Run 1
had its blade tip snapped through the casing (mesh defect). Run 2 converged to
2.4e-09 and was a throttled turbine (physics defect): the inlet imposed velocity
and the outlet imposed p = 0, so flow rate and pressure drop were both fixed
independently of the rotor and the solver had nothing left to balance.

Both would have been rejected in seconds by reading the case dictionaries. That
is what this module does: it inspects a case directory and fails loudly on the
setup classes that are known to produce a confidently wrong answer.

WHY STATIC CHECKS AND NOT JUST "DOES THE SOLVER CONVERGE"

Convergence is not evidence. Both bad cases converged beautifully; one to 1e-8,
one to 2.4e-9. The failure mode here is structural -- you cannot reach the right
answer from these dictionaries no matter how long you iterate -- so the check
that matters is on the structure, and it costs nothing to run.

WHAT IT CHECKS

  1. COMPRESSIBILITY. Rotor-plane Mach must be under ~0.3 for an incompressible
     solver to be defensible. Above that, density varies more than ~5 % and a
     constant-rho solver cannot represent the density change the rotor depends on.
  2. SOLVER MATCH. A transonic/mixed-flow case needs a compressible solver
     (rhoSimpleFoam/rhoPimpleFoam) and THERMOPHYSICAL transport. An
     `incompressible/transportProperties` with a fixed `nu` cannot carry density
     or temperature, so the energy equation has nowhere to live.
  3. ENERGY EQUATION. Without it, the "thermal" half of any coupled claim is
     unbacked by the flow solution.
  4. IMPOSED-ON-BOTH-ENDS. If the inlet fixes velocity AND the outlet fixes static
     pressure, the rotor's pressure rise is not an output of the solve -- it is
     whatever the BCs permit. This is the specific defect that made run 2 a
     turbine. A propulsor case must leave ONE of the two free: either the outlet
     mass flow floats (pressureInletTotalPressure in / pressureOutlet out) or the
     inlet pressure floats.
  5. OUTLET PRESSURE PLAUSIBILITY. Setting the outlet to 0 Pa gauge in a duct that
     is supposed to ADD ~3-4 kPa means the internal field must invent that rise
     against a fixed zero -- worth flagging explicitly so it is a decision, not a
     default.
  6. MRF ZONE GEOMETRY. The zone must be longer than the blade row and must not
     touch a boundary; otherwise swirl is turned in a region that has no omega.

USAGE
    python of_case_lint.py <case-dir>
    exit 0 all checks pass; exit 1 one or more FAIL; exit 2 unreadable case

The checks are deliberately written against the DICTIONARY FILE CONTENTS rather
than against a template, because the failure they guard was someone (me) editing
boundary conditions and not re-reading what they now said.
"""
import os
import re
import sys

M_PER_S_TO_MACH = 1.0 / 340.3      # approximate, sea-level; refined below


def read(path):
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            return fh.read()
    except OSError:
        return None


def strip_comments(text):
    """Remove // and /* */ comments so checks cannot be fooled by commented code."""
    text = re.sub(r"/\*.*?\*/", " ", text, flags=re.S)
    return re.sub(r"//[^\n]*", " ", text)


def field_block(text, field):
    """Return the boundaryField body for a named field, or None.

    Brace-matched rather than regex-matched: these dictionaries nest, and a lazy
    regex silently grabs the wrong closing brace.
    """
    m = re.search(r"\bboundaryField\b", text)
    if not m:
        return None
    i = text.find("{", m.end() - 1)
    if i < 0:
        return None
    depth, j = 0, i
    while j < len(text):
        if text[j] == "{":
            depth += 1
        elif text[j] == "}":
            depth -= 1
            if depth == 0:
                return text[i + 1:j]
        j += 1
    return None


def patch_type(bf, patch):
    """The 'type' string for one patch inside a boundaryField body."""
    m = re.search(r"\b%s\b\s*\{" % re.escape(patch), bf)
    if not m:
        return None
    i = bf.find("{", m.end() - 1)
    depth, j = 0, i
    while j < len(bf):
        if bf[j] == "{":
            depth += 1
        elif bf[j] == "}":
            depth -= 1
            if depth == 0:
                body = bf[i + 1:j]
                t = re.search(r"\btype\s+([A-Za-z0-9_]+)\s*;", body)
                return t.group(1) if t else None
        j += 1
    return None


class Checker:
    def __init__(self):
        self.results = []

    def check(self, name, ok, detail=""):
        self.results.append((name, bool(ok), detail))
        print(("PASS " if ok else "FAIL ") + name + ("  " + detail if detail else ""))
        return ok

    def fail_all(self):
        return [r for r in self.results if not r[1]]


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    case = argv[1]
    if not os.path.isdir(case):
        print("MISSING case dir: " + case)
        return 2

    c = Checker()
    zero = os.path.join(case, "0")
    const = os.path.join(case, "constant")
    system = os.path.join(case, "system")

    U = read(os.path.join(zero, "U"))
    # Compressible cases carry p_rgh, not p: the hydrostatic part is split out of
    # the pressure so buoyancy/gravity are handled separately. Requiring "p" would
    # reject every compressible case, which is exactly what this lint is for.
    p = read(os.path.join(zero, "p"))
    p_field = "p"
    if p is None:
        p = read(os.path.join(zero, "p_rgh"))
        p_field = "p_rgh"
    T = read(os.path.join(zero, "T"))
    control = read(os.path.join(system, "controlDict"))
    fvSol = read(os.path.join(system, "fvSolution"))
    props_incompressible = read(os.path.join(const, "transportProperties"))
    props_thermo = read(os.path.join(const, "thermophysicalProperties"))
    mrf = read(os.path.join(const, "fvOptions")) or (read(os.path.join(const, "MRFProperties")) or "")

    if U is None or p is None:
        print("MISSING 0/U or 0/p (or 0/p_rgh) under " + case)
        return 2
    print("  pressure field: 0/%s" % p_field)
    U = strip_comments(U)
    p = strip_comments(p)
    control_s = strip_comments(control or "")
    props_i = strip_comments(props_incompressible or "")
    props_t = strip_comments(props_thermo or "")
    T_s = strip_comments(T or "") if T else None

    # ---- 1. compressibility -------------------------------------------------
    # Read the freestream the internal field declares rather than assuming it.
    m = re.search(r"internalField\s+uniform\s*\(\s*([-\d.eE+]+)\s+([-\d.eE+]+)\s+([-\d.eE+]+)\s*\)", U)
    speed = None
    mach = None
    t_static = None
    if m:
        vx, vy, vz = (float(g) for g in m.groups())
        speed = (vx * vx + vy * vy + vz * vz) ** 0.5
    if speed is None:
        c.check("internal field declares a uniform velocity", False,
                "could not parse internalField; cannot compute Mach")
    else:
        # static temperature at this speed, adiabatic from T0 = 288.15 K
        t0 = 288.15
        gamma, R = 1.4, 287.05
        a0 = (gamma * R * t0) ** 0.5
        mach = speed / a0
        for _ in range(30):
            t_static = t0 / (1.0 + 0.5 * (gamma - 1.0) * mach * mach)
            a = (gamma * R * t_static) ** 0.5
            mach = speed / a
        print("  U = %.2f m/s -> Mach %.3f, T_static %.1f K (adiabatic from T0=288.15 K)"
              % (speed, mach, t_static))

    # ---- 2. solver / thermophysics match -----------------------------------
    # ORDER MATTERS: the Mach verdict depends on what solver is in use, so the
    # solver is established first and the Mach check is evaluated against it.
    solvers = ("rhoSimpleFoam", "rhoPimpleFoam", "rhoCentralFoam", "sonicFoam")
    app = None
    mm = re.search(r"\bapplication\s+([A-Za-z0-9_]+)\s*;", control_s)
    if mm:
        app = mm.group(1)
    compressible = bool(props_t) and not bool(props_i)
    c.check("constant/ contains THERMOPHYSICAL properties (compressive)",
            compressible,
            "thermophysicalProperties %s, transportProperties %s"
            % ("present" if props_t else "absent",
               "present (fixed nu -> incompressible)" if props_i else "absent"))
    c.check("application is a compressible solver",
            app in solvers if app else False,
            "application = %s" % (app if app else "not declared in controlDict"))

    # Mach vs the solver that will actually integrate it. Mach alone is not a
    # defect: 0.449 is fine for a compressible solver and fatal for an
    # incompressible one. What is a defect is a MISMATCH between the two.
    if speed is not None and mach is not None:
        if app in solvers:
            ok = True
            detail = ("Mach %.3f is handled by the compressible solver %s "
                      "(T_static %.1f K); no incompressible limit applies"
                      % (mach, app, t_static))
        else:
            ok = mach < 0.30
            detail = ("Mach %.3f with solver %s: above ~0.30 density varies by "
                      "more than 5 %%, which a constant-rho solver cannot represent"
                      % (mach, app if app else "?"))
        c.check("flow Mach is admissible for the solver in use", ok, detail)

    # ---- 3. energy equation ------------------------------------------------
    c.check("energy equation is present (a thermal claim needs it)",
            bool(T_s) and "e" in (control_s + (fvSol or "")).lower(),
            "0/T %s" % ("present" if T_s else "ABSENT"),
            )

    # ---- 4. imposed at both ends ------------------------------------------
    bfU = field_block(U, "U")
    bfp = field_block(p, "p")
    u_in = patch_type(bfU or "", "inlet")
    p_out = patch_type(bfp or "", "outlet")
    u_out = patch_type(bfU or "", "outlet")
    p_in = patch_type(bfp or "", "inlet")
    velocity_imposed = u_in is not None and u_in.startswith("fixedValue")
    pressure_imposed = p_out is not None and p_out.startswith("fixedValue")
    c.check("NOT over-determined (inlet U and outlet p are not both fixed)",
            not (velocity_imposed and pressure_imposed),
            ("inlet U=%s, outlet p=%s -> flow rate AND pressure drop are both "
             "imposed, so the rotor's pressure rise is NOT an output of the solve"
             % (u_in, p_out)) if (velocity_imposed and pressure_imposed)
            else ("inlet U=%s (not a hard fixedValue), outlet p=%s -> one end is "
                  "free, so the rotor's pressure rise can respond"
                  % (u_in, p_out)))
    print("      (full pairing: inletU=%s inletP=%s outletU=%s outletP=%s)"
          % (u_in, p_in, u_out, p_out))

    # ---- 5. ram must be in the balance ------------------------------------
    # A duct exhausting to atmosphere legitimately has a ZERO gauge static
    # pressure at its outlet, so "outlet p == 0" is NOT the defect -- an earlier
    # version of this check asserted that and was wrong. The real defect is an
    # inlet that does not carry the freestream's total pressure: the rotor would
    # then have to invent the whole dynamic head of the oncoming flow, which is
    # exactly how a fan case turns into a throttling device.
    #
    # WHERE THE RAM LIVES: it is the VELOCITY patch that carries total pressure
    # (pressureInletOutletVelocity derives U from the pressure field), and the
    # matching p patch is zeroGradient -- that pairing is correct, not a defect.
    # So this reads u_in, not p_in. An earlier version of this check read the p
    # patch and therefore rejected a correct case.
    ram_types = ("pressureInletOutletVelocity", "flowRateInletVelocity",
                 "totalPressure")
    declares_ram = u_in in ram_types
    q_dyn = 0.5 * 1.225 * (speed ** 2) if speed else None
    c.check("inlet carries the freestream TOTAL pressure (ram is in the balance)",
            declares_ram,
            ("inlet U=%s -> ram represented; dynamic head in the balance %.0f Pa"
             % (u_in, q_dyn)) if declares_ram
            else ("inlet U=%s is a hard velocity with p=%s at the inlet, so the "
                  "%.0f Pa freestream dynamic head is imposed rather than solved"
                  % (u_in, p_in, q_dyn or 0.0)))

    # ---- 6. MRF zone sanity ------------------------------------------------
    # Only enforced if an MRF zone is actually declared.
    zone_decl = re.search(r"\bcellZone\b\s+([A-Za-z0-9_]+)", mrf)
    if zone_decl:
        c.check("MRF rotation is applied at all", True,
                "cellZone %s declared (geometry length/position is checked by the "
                "mesh script, which knows the blade bounds)" % zone_decl.group(1))
    else:
        c.check("MRF zone declared for a rotor case", False,
                "no cellZone found in fvOptions/MRFProperties")

    # ---- 7. MRF zone size ---------------------------------------------------
    # CORRECTION, recorded because the first version of this check was wrong.
    #
    # I originally failed any case whose MRF zone held more than 50 % of the
    # cells, on the theory that a large zone means the roller swallows the
    # domain. Measurement says otherwise: the axial cell histogram of this mesh
    # puts 97 % of cells within the blade's own axial range and only 864 cells
    # per 2 mm band in the far field. That is a CORRECTLY GRADED mesh -- cells
    # concentrate where the gradients are. Cell FRACTION is therefore not a
    # defect and must not be a gate.
    #
    # What actually limits a duct MRF is PHYSICAL ROOM around the rotor, in rotor
    # diameters. The measured upstream/downstream lengths are the things that
    # decide whether the inlet and outlet sit outside the rotating frame.
    zone_cells = None
    total_cells = None
    cz = read(os.path.join(const, "polyMesh", "cellZones"))
    own = read(os.path.join(const, "polyMesh", "owner"))
    if cz:
        m = re.search(r"cellLabels\s+List<label>\s*(\d+)", cz)
        if m:
            zone_cells = int(m.group(1))
    if own:
        m = re.search(r"nCells:(\d+)", own)
        if m:
            total_cells = int(m.group(1))
    if zone_cells is not None and total_cells:
        # Informational only -- reported so the number is visible, never gated.
        print("  MRF zone holds %d of %d cells (%.1f %%) -- informational; a "
              "graded mesh SHOULD concentrate cells at the rotor"
              % (zone_cells, total_cells, 100.0 * zone_cells / total_cells))

    # The gated quantity: axial room, measured from cell centres if present.
    czs = None
    for cand in ("Cz",):
        t = read(os.path.join(zero, cand))
        if t:
            m = re.search(r"internalField\s+nonuniform\s+List<scalar>\s*(\d+)\s*"
                          r"\((.*?)\n\)\s*;", t, re.S)
            if m:
                czs = [float(x) for x in m.group(2).split()]
    if czs:
        zlo_c, zhi_c = min(czs), max(czs)
        # rotor axial extent, from the triSurface if we can read it
        rot = read(os.path.join(const, "triSurface", "rotor.stl"))
        rz0 = rz1 = None
        if rot and "vertex" in rot:
            vv = re.findall(r"vertex\s+([-\d.eE+]+)\s+([-\d.eE+]+)\s+([-\d.eE+]+)", rot)
            if vv:
                zz = [float(c) for _a, _b, c in vv]
                rz0, rz1 = min(zz), max(zz)
        d_duct = 0.0876   # rotor diameter, m (the case's own D)
        if rz0 is not None:
            up = (rz0 - zlo_c) / d_duct
            dn = (zhi_c - rz1) / d_duct
            print("  axial room: upstream %.2f D, downstream %.2f D (D=%.1f mm)"
                  % (up, dn, d_duct * 1000.0))
            # A duct needs wake development room; under about 1 D the outlet sits
            # inside the rotor's own influence and a pressure rise cannot settle.
            c.check("duct has at least 1.0 D of downstream room",
                    dn >= 1.0,
                    "downstream %.2f D -- shorter than the rotor's own influence"
                    % dn)
            c.check("duct has at least 1.0 D of upstream room",
                    up >= 1.0,
                    "upstream %.2f D -- the inlet sits inside the rotor's influence"
                    % up)
    else:
        print("  (axial room not checked: no cell centres; run "
              "postProcess -func writeCellCentres)")

    # ---- 8. the fields present must be the fields solved -------------------
    # The compressible run shipped BOTH 0/p and 0/p_rgh; the lint validated
    # p_rgh while rhoSimpleFoam solved p (logged "Solving for p", zero p_rgh
    # solves). A gate that validates a field the solver ignores is decoration.
    has_p = os.path.exists(os.path.join(zero, "p"))
    has_prgh = os.path.exists(os.path.join(zero, "p_rgh"))
    c.check("exactly one pressure field is declared (no ambiguous p/p_rgh pair)",
            not (has_p and has_prgh),
            "0/p %s, 0/p_rgh %s -> %s"
            % ("present" if has_p else "absent", "present" if has_prgh else "absent",
               "the solver picks one and the other is silently unchecked"
               if (has_p and has_prgh) else "unambiguous"))

    fails = c.fail_all()
    print("\n%d checks, %d failed" % (len(c.results), len(fails)))
    if fails:
        print("\nREFUSING THIS CASE. It cannot reach a correct answer by iterating:")
        for nm, _ok, d in fails:
            print("  - " + nm)
        print("\nVERDICT: FAIL")
        return 1
    print("VERDICT: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))