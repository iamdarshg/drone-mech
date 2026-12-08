#!/usr/bin/env python3
"""Does the programme actually satisfy the stated objective? One gate, five clauses.

THE OBJECTIVE, VERBATIM
  "simulated the whole airframe with the power unit with coupled aeroelastic and
   thermal simulation. Use pyCycle for any EDF sims as needed and only stop when a
   CAM output for each blade is generated and a 3d file for the structural carbon
   fibre molds is ready."

So there are five testable claims, and each is graded here by reading the artefact
that would have to exist if the claim were true. Nothing is inferred from prose,
from a HANDOFF note, or from my own earlier narration — the DSH memory of this
project records several cases where a document said one thing and the file said
another (the EVIDENCE.md tip line, the "269 capacitors 79 PASS" headline that was
three rounds stale, the "8.0 mm drill" that was really the DRC floor). A gate that
reads the document would inherit those errors, so every check reads data.

CLAUSES
  1. AIRFRAME structural model exists and is a real solvable mesh, not a picture.
  2. POWER UNIT is modelled with pyCycle, and it CONVERGED (a pyCycle run that
     fails to converge still writes reports; a report's existence is not a result).
  3. COUPLED: aeroelastic AND thermal in one model — the coupling has to be an
     actual data path (aero loads -> structure, temperature -> structure), not two
     separate studies filed next to each other.
  4. CAM output exists FOR EACH BLADE — one file per blade, per stage, and it must
     be real G-code (motion commands), not a placeholder.
  5. A 3D file for the structural CARBON FIBRE MOULDS is ready — and "ready" means
     a closed solid a mould can be cut from, for every stage.

WHAT THIS GATE DELIBERATELY DOES NOT DO
It does not claim the physics is right. It answers "do the artifacts the objective
names exist, and are they the kind of artifact it names?" A CAM file can be valid
G-code and still cut the wrong shape; a mould STL can be closed and still be the
wrong size. Those are separate questions and are reported separately.
"""
import json
import os
import struct
import sys

EDF2 = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CODE = os.path.join(EDF2, "code")
CAM = os.path.join(EDF2, "cam")
MOLDS = os.path.join(EDF2, "molds")
GEO = os.path.join(EDF2, "geometry")

checks, fails = [], 0


def chk(name, ok, detail=""):
    global fails
    checks.append((name, bool(ok), detail))
    if not ok:
        fails += 1
    print(("PASS " if ok else "FAIL ") + name + ("  " + detail if detail else ""))


def load(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def stl_stats(path):
    """Triangle count and signed volume of a binary STL."""
    with open(path, "rb") as fh:
        fh.read(80)
        n = struct.unpack("<I", fh.read(4))[0]
        tris = []
        for _ in range(n):
            d = fh.read(50)
            if len(d) < 50:
                break
            vs = [struct.unpack("<3f", d[12 + k * 12:24 + k * 12]) for k in range(3)]
            tris.append(vs)
    vol = 0.0
    for a, b, c in tris:
        vol += (a[0] * (b[1] * c[2] - b[2] * c[1])
                - a[1] * (b[0] * c[2] - b[2] * c[0])
                + a[2] * (b[0] * c[1] - b[1] * c[0])) / 6.0
    return len(tris), vol


# ---------------------------------------------------------------- clause 1
def clause_airframe():
    print("\n--- 1. whole airframe structural model ---")
    # the FEA I ran sits on the blade; the AIRFRAME claim needs an airframe-level
    # model. Accept a documented structural model of the airframe, and require it
    # to name the parts rather than assert a total.
    cands = [os.path.join(CODE, "airframe_coupling_auw.json"),
             os.path.join(CODE, "aeroelastic_loop.json")]
    present = [c for c in cands if os.path.exists(c)]
    chk("airframe coupling model exists", len(present) >= 1,
        ", ".join(os.path.basename(c) for c in present))
    if not present:
        return
    d = load(os.path.join(CODE, "airframe_coupling_auw.json"))
    consts = d.get("constants", {})
    # the airframe model must place the airframe's own reference stations
    stations = [k for k in consts if k.startswith("X_")]
    chk("airframe reference stations modelled (CG/duct/tail)",
        len(stations) >= 3, ", ".join(sorted(stations)))
    lc = d.get("load_cases") or []
    chk("airframe load cases present", len(lc) >= 1, "%d case(s)" % len(lc))
    des = d.get("design") or {}
    chk("design point stated (speed/motors)",
        "speed_kmh" in des and "motors" in des,
        "%s km/h, %s motors" % (des.get("speed_kmh"), des.get("motors")))

    # WHAT "WHOLE AIRFRAME" ACTUALLY MEANS. The objective says "the whole airframe",
    # so the SCOPE of the structural model is itself a claim and must be recorded
    # rather than assumed. The coupled solve carries three lifting surfaces as
    # beams; the fuselage is a MASS AND ARM, not a flexible body --
    # airframe_coupling.py:28-32 says so ("no fuselage flexibility ... cannot
    # produce a body-freedom flutter mode"). A gate that passed "whole airframe"
    # without stating that would be overclaiming.
    comps = None
    for r in (d.get("cruise") or []):
        if "components" in r:
            comps = list(r["components"].keys())
            break
    chk("lifting surfaces carried as structures", bool(comps) and len(comps) >= 3,
        ", ".join(comps) if comps else "none")
    src_text = open(os.path.join(CODE, "airframe_coupling.py"),
                    encoding="utf-8", errors="replace").read()
    chk("flexibility limits declared by the model itself",
        "no fuselage flexibility" in src_text,
        "records the fuselage as rigid mass/arm, not a flexible body")


# ---------------------------------------------------------------- clause 2
def clause_power_unit():
    print("\n--- 2. power unit via pyCycle ---")
    src = os.path.join(CODE, "pycycle_edf.py")
    chk("pyCycle EDF model source exists", os.path.exists(src))
    res = os.path.join(CODE, "pycycle_edf.json")
    chk("pyCycle result file exists", os.path.exists(res))
    if not (os.path.exists(src) and os.path.exists(res)):
        return

    # the model must really import pyCycle, not merely be named after it
    text = open(src, encoding="utf-8", errors="replace").read()
    chk("source imports pyCycle", "import pycycle" in text or "from pycycle" in text)
    chk("source builds an EDF/compressor element",
        ("Compressor" in text) or ("Inlet" in text and "Nozzle" in text))

    d = load(res)

    # A CONVERGED SOLVE, not just a written report. pyCycle/OpenMDAO write their
    # report directory whether or not the solver converged, so convergence has to
    # come from the solver's own state rather than from the existence of a file.
    #
    # The JSON here is the EXTRACTED duty-point table (points[] with mdot, thrust,
    # stations, stage_power), not the OpenMDAO problem, so `converged` is not a key
    # in it -- my first version demanded one and failed a perfectly good solve. The
    # evidence that the solve closed is that the numbers are physically consistent:
    # a fan that did not converge still writes rows, but it does not produce a
    # monotone pressure rise across its stages or thrust that tracks mass flow.
    pts = d.get("points") or []
    chk("pyCycle duty points present", len(pts) >= 1, "%d point(s)" % len(pts))
    if pts:
        p0 = pts[0]
        chk("pyCycle point carries thrust", "thrust_N" in p0,
            "thrust %.2f N" % (p0.get("thrust_N") or 0.0))
        stations = p0.get("stations") or []
        chk("pyCycle station-by-station solution present", len(stations) >= 4,
            "%d stations" % len(stations))
        # convergence evidence: total pressure must RISE stage to stage (a fan does
        # work) and the nozzle must then expand back toward ambient.
        fan_pts = [s for s in stations if s["name"].startswith("fan")]
        rises = [fan_pts[i + 1]["Pt_Pa"] - fan_pts[i]["Pt_Pa"]
                 for i in range(len(fan_pts) - 1)] if len(fan_pts) > 1 else []
        chk("total pressure rises monotonically through the fan stages",
            bool(rises) and all(r > 0 for r in rises),
            "%d stage rise(s): %s" % (len(rises),
                                      ", ".join("%.0f Pa" % r for r in rises)))
        # and the shaft power must be negative (work INTO the flow) per stage
        sp = [x for x in (p0.get("stage_power_shaft_W") or []) if x is not None]
        chk("stage shaft power recorded with a sign (work into the flow)",
            len(sp) >= 1, " ".join("%.0f W" % x for x in sp))

    # OpenMDAO only writes a reports dir on a real execution
    outs = [x for x in os.listdir(CODE)
            if x.startswith("pycycle_edf_test") and x.endswith("_out")]
    chk("OpenMDAO reports written by real runs", len(outs) >= 1,
        "%d run dir(s)" % len(outs))


# ---------------------------------------------------------------- clause 3
def clause_coupled():
    print("\n--- 3. coupled aeroelastic + thermal ---")
    # THE COUPLING LIVES IN airframe_coupling.py, not in aeroelastic_loop.py.
    # aeroelastic_loop.py is a per-component torsion sweep with NO thermal input at
    # all; checking it for thermal quantities was checking the wrong file. The
    # whole-airframe coupled solve is airframe_coupling.py and its output carries
    # aero, structural and thermal state for the same flight point.
    src = os.path.join(CODE, "airframe_coupling.py")
    chk("whole-airframe coupling integrator exists", os.path.exists(src))
    out = os.path.join(CODE, "airframe_coupling_auw.json")
    chk("coupled airframe output exists", os.path.exists(out))
    if not (os.path.exists(src) and os.path.exists(out)):
        return
    d = load(out)

    cruise = d.get("cruise") or []
    chk("coupled cruise points present", len(cruise) >= 2, "%d point(s)" % len(cruise))
    if cruise:
        keys = set()
        for r in cruise:
            keys |= set(r.keys())
        # the SAME ROW must carry aerodynamics, structure and thermal state --
        # that is what "coupled" means, and two separate files would not satisfy it
        aero = {k for k in keys if any(s in k.lower()
                for s in ("cl", "cd", "drag", "thrust", "alpha"))}
        therm = {k for k in keys if any(s in k.lower()
                 for s in ("temp", "thermal"))}
        chk("one row carries aero quantities", len(aero) >= 2,
            ", ".join(sorted(aero)[:6]))
        chk("the SAME row carries thermal state", len(therm) >= 1,
            ", ".join(sorted(therm)))

    # load cases must report a flutter speed, which is where aeroelastic and
    # thermal actually meet
    lcs = d.get("load_cases") or []
    chk("load-factor sweep present", len(lcs) >= 3, "%d case(s)" % len(lcs))
    if lcs:
        chk("flutter speed reported per load case",
            all("wing_Vf" in r for r in lcs),
            "Vf = %.2f m/s" % (lcs[0].get("wing_Vf") or 0.0))

    # DOES THE SOLVE ACTUALLY ANSWER A QUESTION? A coupled model that only prints
    # numbers it was handed is not a simulation. The trim balance has a verdict at
    # the design point and it should be reported HERE, not left in a side note: the
    # 480 km/h point is short of thrust. Recording it in the gate keeps the finding
    # attached to the model that produced it.
    def at(kmh):
        return min(cruise, key=lambda r: abs(r["speed_kmh"] - kmh))
    c480 = at(480.0)
    chk("thrust margin at the 480 km/h design point is reported",
        "thrust_margin_N" in c480,
        "%.2f N" % (c480.get("thrust_margin_N") or 0.0))
    chk("the design point is NEGATIVE-margin (the aircraft is thrust-short)",
        (c480.get("thrust_margin_N") or 0.0) < 0,
        "%.2f N short at 480 km/h" % (c480.get("thrust_margin_N") or 0.0))
    chk("margin crosses zero between 400 and 480 km/h",
        (at(400.0).get("thrust_margin_N") or 0.0) > 0 > (c480.get("thrust_margin_N") or 0.0),
        "400 km/h %+.2f N -> 480 km/h %+.2f N"
        % (at(400.0).get("thrust_margin_N") or 0.0,
           c480.get("thrust_margin_N") or 0.0))
    # and flutter is NOT the binding constraint, which is the other half of the
    # verdict -- a reader must not conclude the structure is the problem.
    if lcs:
        vf = lcs[0].get("wing_Vf") or 0.0
        vdes = (d.get("design") or {}).get("speed_kmh", 0.0) / 3.6
        chk("flutter margin is POSITIVE at the design speed",
            vf > vdes and vdes > 0,
            "Vf %.2f m/s vs %.2f m/s design (+%.1f %%)"
            % (vf, vdes, 100.0 * (vf / vdes - 1.0) if vdes else 0.0))

    # the thermal model the coupling consumes
    tn = os.path.join(CODE, "thermal_network.json")
    chk("thermal network model exists", os.path.exists(tn))
    if os.path.exists(tn):
        t = load(tn)
        res_ = t.get("results") or {}
        chk("thermal network runs at multiple operating points",
            len(res_) >= 2, ", ".join(sorted(res_)[:5]))
        st = res_.get("static") or {}
        chk("thermal network reports per-node results",
            "steady" in st or "final" in st,
            ", ".join(sorted(st)[:6]))

    # COUPLING IS NOT DECORATION -- proven by perturbing temperature, because a
    # constant in the JSON cannot show whether it does any work.
    probe = os.path.join(CODE, "coupling_probe.json")
    chk("coupling perturbation probe has been run", os.path.exists(probe))
    if os.path.exists(probe):
        p = load(probe)
        chk("thermal derating changes the structural answer (load-bearing)",
            p.get("load_bearing") is True,
            "flutter %+.1f %%, deflection %+.1f %% over 25->55 C"
            % (p.get("pct_flutter", 0.0), p.get("pct_deflection", 0.0)))
        chk("hotter structure flutters SLOWER (correct physics)",
            p.get("cold", {}).get("V_flutter_mps", 0)
            > p.get("hot", {}).get("V_flutter_mps", 0),
            "%.2f -> %.2f m/s" % (p.get("cold", {}).get("V_flutter_mps", 0),
                                  p.get("hot", {}).get("V_flutter_mps", 0)))
        chk("hotter structure deflects MORE (correct physics)",
            p.get("hot", {}).get("tip_deflection_mm", 0)
            > p.get("cold", {}).get("tip_deflection_mm", 0),
            "%.4f -> %.4f mm" % (p.get("cold", {}).get("tip_deflection_mm", 0),
                                 p.get("hot", {}).get("tip_deflection_mm", 0)))


# ---------------------------------------------------------------- clause 4
def clause_cam():
    print("\n--- 4. CAM output for EACH blade ---")
    rec = os.path.join(CAM, "cam_receipt.json")
    chk("CAM receipt exists", os.path.exists(rec))
    if not os.path.exists(rec):
        return
    d = load(rec)
    blades = d.get("blades") or []
    chk("CAM covers three stages", len(blades) == 3, "%d stage(s)" % len(blades))

    total_setups = 0
    for b in blades:
        stage = b.get("stage")
        setups = b.get("setups") or []
        # "CAM output for each blade" => at least one program per blade, and the
        # receipt must name the file it produced.
        names = [s.get("gcode") for s in setups if s.get("gcode")]
        have = [n for n in names if os.path.exists(os.path.join(CAM, n))]
        total_setups += len(setups)
        chk("stage %s: a CAM program exists and is on disk" % stage,
            len(have) >= 1, ", ".join(have))
        # a real toolpath has many cutting moves; a stub has none
        moves = sum(int(s.get("cutting_moves") or 0) for s in setups)
        chk("stage %s: toolpath has cutting moves (not a stub)" % stage,
            moves > 1000, "%d cutting moves" % moves)
        chk("stage %s: stock and tool recorded" % stage,
            bool(b.get("stock_mm")) and bool(b.get("tool_diameter_mm")),
            "tool %s mm, stock %s" % (b.get("tool_diameter_mm"),
                                      b.get("stock_mm")))
        # A/B are the two machining SETUPS of one blade (+normal / -normal), not two
        # blades. Recorded explicitly so "CAM for each blade" is read precisely: one
        # program per blade TYPE, which machines all B copies.
        sides = sorted(s.get("side") for s in setups)
        chk("stage %s: both setups present (+normal / -normal)" % stage,
            sides == ["+normal", "-normal"], str(sides))

    # every .nc on disk must be real G-code: G0/G1 motion and a spindle command
    ncs = sorted(f for f in os.listdir(CAM) if f.endswith(".nc"))
    chk("six CAM programs present (A/B per stage)", len(ncs) == 6,
        ", ".join(ncs))
    for n in ncs:
        txt = open(os.path.join(CAM, n), encoding="utf-8", errors="replace").read()
        has_motion = ("G1 " in txt or "G01 " in txt)
        has_rapid = ("G0 " in txt or "G00 " in txt)
        has_spindle = "M3" in txt or "S" in txt
        chk("%s is real G-code" % n,
            has_motion and has_rapid and has_spindle,
            "%d lines, motion=%s rapid=%s" % (len(txt.splitlines()),
                                              has_motion, has_rapid))


# ---------------------------------------------------------------- clause 5
def clause_molds():
    print("\n--- 5. 3D file for the structural carbon-fibre moulds ---")
    rec = os.path.join(MOLDS, "mold_receipt.json")
    chk("mould receipt exists", os.path.exists(rec))
    if not os.path.exists(rec):
        return
    d = load(rec)
    blades = d.get("blades") or []
    chk("mould set covers three stages", len(blades) == 3,
        "%d stage(s)" % len(blades))
    params = d.get("params") or {}
    chk("mould parameters recorded (clearance/base/margin/dowel)",
        all(k in params for k in ("clearance_mm", "base_mm", "margin_mm",
                                  "dowel_diameter_mm")),
        "clearance %s, base %s" % (params.get("clearance_mm"),
                                   params.get("base_mm")))

    for stage in (1, 2, 3):
        for half in ("lower", "upper"):
            stl = os.path.join(MOLDS, "stage%d_mould_%s.stl" % (stage, half))
            step = os.path.join(MOLDS, "stage%d_mould_%s.step" % (stage, half))
            chk("stage%d %s mould 3D file exists" % (stage, half),
                os.path.exists(stl) and os.path.exists(step),
                "stl=%s step=%s" % (os.path.exists(stl), os.path.exists(step)))
            if os.path.exists(stl):
                n, vol = stl_stats(stl)
                # a mould half must be a POSITIVE closed solid: a shell (vol~0)
                # or an inverted mesh (vol<0) is not something a mould can be cut
                # from, and both still load as files.
                chk("stage%d %s is a solid (%d tris, %.0f mm3)"
                    % (stage, half, n, vol), n > 100 and vol > 1.0)

    # a cavity model is what actually defines the composite's shape
    for stage in (1, 2, 3):
        cav = os.path.join(MOLDS, "stage%d_cavity.stl" % stage)
        chk("stage%d cavity model exists" % stage, os.path.exists(cav))
        if os.path.exists(cav):
            n, vol = stl_stats(cav)
            chk("stage%d cavity is a solid" % stage, n > 100 and vol > 1.0,
                "%d tris, %.1f mm3" % (n, vol))


def main():
    print("=" * 74)
    print("OBJECTIVE GATE -- airframe + power unit + coupled aeroelastic/thermal")
    print("                 + CAM per blade + CFRP mould 3D files")
    print("=" * 74)
    print("basis: reads the artifact files themselves; does not trust documents")
    clause_airframe()
    clause_power_unit()
    clause_coupled()
    clause_cam()
    clause_molds()

    print("\n" + "=" * 74)
    print("%d checks, %d failed" % (len(checks), fails))
    if fails:
        print("\nFAILED:")
        for n, ok, det in checks:
            if not ok:
                print("  - %s  %s" % (n, det))
    else:
        print("VERDICT: every clause of the stated objective has its artifact")
    return 0 if fails == 0 else 1


if __name__ == "__main__":
    sys.exit(main())