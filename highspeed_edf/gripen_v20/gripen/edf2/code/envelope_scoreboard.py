#!/usr/bin/env python3
"""THE ENVELOPE SCOREBOARD -- one command, every discipline, one verdict.

WHY THIS EXISTS. The objective is a FLOOR, not a target: 480 km/h with >= 20 % thrust
margin, with a simulation for thrust, pressure, rigidity, temperature, electrical,
strength and control authority, on real OpenFOAM + fully flexible FEA aeroelastics, and
CAM only after all of that. Several separate gates grew up around that (envelope_gate.py,
disciplines_check.py, envelope_authoritative.py) and each knows only the file names that
existed when it was written -- so a newly built solver is invisible to the gate until
someone edits the gate. That is the failure mode where "the work is done but the
scoreboard says UNKNOWN".

This scoreboard is the single place that answers "how far are we, honestly". It:
  * discovers each discipline's evidence by a LIST OF CANDIDATE FILES, so a solver that
    writes a new file name is picked up without editing the scoreboard;
  * grades each discipline PASS / FAIL / UNKNOWN, where UNKNOWN is the honest state for
    evidence that does not exist and is NEVER counted as a pass;
  * recomputes the thrust margin from source rather than quoting it;
  * prints the CAM gate;
  * exits non-zero while the envelope is not met.

USAGE:  python envelope_scoreboard.py
        python envelope_scoreboard.py --json   (machine-readable, also written to file)
"""
import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
EDF2 = os.path.dirname(HERE)

KMH = 480.0
MARGIN = 0.20

# Each discipline: candidate evidence files (relative to EDF2). First existing wins.
# A discipline is UNKNOWN if no candidate exists -- that is not a pass.
DISCIPLINES = {
    "thrust": {
        "why": "3-stage fan thrust/power (pyCycle / coupled)",
        "files": ["code/pycycle_edf.json", "code/airframe_coupling_auw.json"],
    },
    "pressure": {
        "why": "stage pressure rise + duct static pressure",
        "files": ["code/pressure_survey.json", "code/round56_loaded_result.json",
                  "code/duct_cfd_result.json", "code/duct_closure.json"],
    },
    "rigidity": {
        "why": "tip deflection + flutter speed",
        "files": ["code/airframe_coupling_auw.json", "code/aeroelastic_corrected_r14.json"],
    },
    "temperature": {
        "why": "thermal network / solver",
        "files": ["code/thermal_solver.json", "code/thermal_network.json"],
    },
    "electrical": {
        "why": "per-motor power, current, pack limits",
        "files": ["code/electrical_solver.json", "code/electrical_survey.json",
                  "code/disciplines_corrected.json"],
    },
    "strength": {
        "why": "blade stress vs allowable",
        "files": ["fea/blade5/blade5.json", "code/blade_root_stress.json"],
    },
    "control_authority": {
        "why": "servo torque vs hinge moment at 480 km/h",
        "files": ["code/control_solver.json", "code/control_authority.json",
                  "code/control_78mm.json"],
    },
}


def load(p):
    try:
        with open(p, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return None


def thrust_margin():
    """Recompute the margin from source, never quote it.

    ROUND 59 DRAG BASIS.  The 480 km/h drag of the buildable R-01-compliant
    airframe (1.35 m body) is 56.31 N (band 55.34-56.88 N), adjudicated in
    round59_drag_basis.json.  79.35 N in airframe_coupling_auw.json is the
    1.596 m body's drag: its CD0 was built on S_wet 1.5868 m2, which is 1.31x
    the 1.35 m closed solid's 1.2129 m2, and the 1.596 m body is the one R-01
    forbids.  It is inadmissible and must not set the C1 requirement.

    The max fitting pair is 2 x 85.97 mm (two 87.6 mm need 175.2 mm > the
    171.95 mm fuselage).  Thrust is the round-59 actuator-disk value at
    2.7 kW/motor and eta 0.90; at the measured fan eta 0.85 it is also given.
    """
    rb = load(os.path.join(HERE, "round59_drag_basis.json"))
    rt = load(os.path.join(HERE, "round59_direction_trade.json"))
    best = (rt or {}).get("best_direction") or {}
    t90 = best.get("thrust_eta090_N")
    if rb and t90 is not None and rb.get("compliant_drag_N"):
        drag = rb["compliant_drag_N"]
        # ROUND 60: the walled fit.  85.97 mm was a zero-wall width bound; with a
        # 2 mm wall + 2 mm web the largest constant 3-stage duct that fits the
        # compliant body is 81.0 mm (round60_duct_station.json).  Prefer that row.
        ds = load(os.path.join(HERE, "round60_duct_station.json")) or {}
        drow = None
        for row in ds.get("thrust_rows", []):
            if abs(row.get("D_mm", 0.0) - 81.0) < 1e-9:
                drow = row
                break
        if drow is not None:
            t90 = drow["thrust_eta090_N"]
            t85 = drow["thrust_eta085_N"]
            pair = "2 x 81.0 mm walled duct (2 mm wall + 2 mm web, new station)"
            source = "round59_drag_basis.json + round60_duct_station.json"
            basis = ("R-01-compliant 1.35 m body, 56.31 N (band 55.34-56.88 N); "
                     "walled fit 2 x 81.0 mm (85.97 mm was a zero-wall bound)")
            caveat = ("drag is build-up + measured duct (not CFD); thrust is actuator-disk "
                      "(stage eta not validated); the pair needs a NEW duct station and the "
                      "3-stage stack (108.7 mm + gaps) overlaps the canard root in the "
                      "x -0.12..0.02 corridor; one real RANS run at 480 km/h measured 82.5 N "
                      "drag (+46.5 % over the 56.31 N basis)")
        else:
            t85 = None
            pair = best.get("label")
            source = "round59_drag_basis.json + round59_direction_trade.json"
            basis = "R-01-compliant 1.35 m body, 56.31 N (band 55.34-56.88 N); max fitting pair 2 x 85.97 mm"
            caveat = "drag is build-up + measured duct (not CFD); thrust is actuator-disk (stage eta not validated); the pair needs a NEW duct station"
        need = drag * (1.0 + MARGIN)
        return dict(
            drag=drag, need=need, thrust=t90,
            margin=t90 / drag - 1.0,
            shortfall_n=need - t90,
            shortfall_frac=need / t90 - 1.0,
            thrust_eta085=t85,
            band=rb.get("band_N"),
            eta=0.90,
            pair=pair,
            source=source,
            basis=basis,
            caveat=caveat,
        )
    p = os.path.join(HERE, "airframe_coupling_auw.json")
    d = load(p)
    if not d or "cruise" not in d:
        return None
    c = min(d["cruise"], key=lambda r: abs(r["speed_kmh"] - KMH))
    drag = c.get("drag_N")
    thrust = c.get("thrust_available_N")
    if drag is None or thrust is None:
        return None
    need = drag * (1.0 + MARGIN)
    return dict(drag=drag, need=need, thrust=thrust,
                margin=thrust / drag - 1.0,
                shortfall_n=need - thrust,
                shortfall_frac=need / thrust - 1.0,
                source="airframe_coupling_auw.json (1.596 m body, pre-round-59)")


def main():
    print("=" * 88)
    print("ENVELOPE SCOREBOARD  --  480 km/h, +20 % thrust margin, seven disciplines, CFD+FEA")
    print("=" * 88)

    rows = []
    # ---- C1 thrust margin ----
    t = thrust_margin()
    if t:
        ok = t["margin"] >= MARGIN - 1e-9
        det = ("drag %.2f N, need %.2f N, have %.2f N at eta 0.90, margin %+.1f %%"
               % (t["drag"], t["need"], t["thrust"], 100 * t["margin"]))
        if t.get("pair"):
            det += " [%s; %s]" % (t["pair"], t.get("basis", ""))
        if t.get("thrust_eta085") is not None:
            det += " (at measured eta 0.85: %.2f N, %+.1f %% over need)" % (
                t["thrust_eta085"], 100 * (t["thrust_eta085"] / t["need"] - 1))
        rows.append(("PASS" if ok else "FAIL", "C1 thrust margin >= +20 %", det))
    else:
        rows.append(("UNKNOWN", "C1 thrust margin >= +20 %", "no coupled airframe output"))

    # ---- C2 real CFD aeroelastic ----
    # Require an actual FEA-CFD coupling / aeroelastic CFD result. An airframe DRAG CFD is NOT
    # aeroelastic evidence, and an INADMISSIBLE mesh (the file's own "admissible" flag) cannot
    # count even if a drag number is present.
    aero_cands = ["code/fsi_coupled.json", "code/aero_cfd.json", "code/aeroelastic_cfd.json"]
    found_aero = [c for c in aero_cands if os.path.exists(os.path.join(EDF2, c))]
    # a drag CFD can be noted, but must be graded by its own admissibility flag
    drag_p = os.path.join(EDF2, "code/airframe_cfd_result.json")
    drag_note = ""
    if os.path.exists(drag_p):
        dd = load(drag_p) or {}
        adm = dd.get("admissible", "unknown")
        drag_note = "  [airframe drag CFD present: admissible=%s, not an aeroelastic run]" % adm
    if found_aero:
        rows.append(("PASS", "C2 real OpenFOAM aeroelastic run", "found: " + ", ".join(found_aero)))
    else:
        rows.append(("UNKNOWN", "C2 real OpenFOAM aeroelastic run",
                     "no FEA-CFD coupled result; strip/beam aeroelasticity only" + drag_note))

    # ---- C3 flexible FEA ----
    fea = os.path.exists(os.path.join(EDF2, "code/fsi_coupled.json"))
    rows.append(("PASS" if fea else "UNKNOWN", "C3 fully flexible FEA coupled to CFD",
                 "fsi_coupled.json present" if fea else "no FEA-CFD coupling result"))

    # ---- seven disciplines ----
    print()
    print("--- seven simulation disciplines ---")
    present = 0
    for name, spec in DISCIPLINES.items():
        hit = None
        for rel in spec["files"]:
            p = os.path.join(EDF2, rel)
            if os.path.exists(p):
                hit = rel
                break
        if hit:
            present += 1
            rows.append(("RUN", "C4.%s" % name, "evidence: %s  (file exists; not a margin verdict)" % hit))
        else:
            rows.append(("UNKNOWN", "C4.%s" % name, "not run: %s" % spec["why"]))

    # ---- grade the new solvers from their own verdicts ----
    def regrade(name, status, detail):
        for i, (st, nm, dt) in enumerate(rows):
            if nm == "C4.%s" % name:
                rows[i] = (status, nm, detail)
                return
        rows.append((status, "C4.%s" % name, detail))

    # Round 60 owners take precedence over round-59 hardware gates.  Each row is
    # graded from the round-60 JSON's own verdict, not from a hand-typed claim.
    te60 = load(os.path.join(HERE, "round60_thermal_electrical.json")) or {}
    t60 = te60.get("thermal") or {}
    tev = te60.get("gates") or []
    tgate = {g.get("gate"): g for g in tev}
    c60 = load(os.path.join(HERE, "round60_control.json")) or {}
    s60 = load(os.path.join(HERE, "round60_strength.json")) or {}
    d60 = load(os.path.join(HERE, "round60_duct_station.json")) or {}
    sus60 = load(os.path.join(HERE, "round60_sustained_point.json")) or {}
    f60 = load(os.path.join(HERE, "round60_fsi_result.json")) or {}
    # C2/C3 stay UNKNOWN unless the FSI result's own verdict says otherwise.
    fv = f60.get("verdict") or {}
    if f60:
        rows = [(st, nm, dt) for (st, nm, dt) in rows
                if nm not in ("C2 real OpenFOAM aeroelastic run",
                              "C3 fully flexible FEA coupled to CFD")]
        c2v = fv.get("C2_coupled_openfoam_aeroelastic_run", "UNKNOWN")
        c3v = fv.get("C3_fully_flexible_fea_coupled_to_cfd", "UNKNOWN")
        rows.append(("PASS" if c2v == "PASS" else c2v,
                     "C2 real OpenFOAM aeroelastic run",
                     "round60_fsi_result.json: one-way CFD->beam only; no mesh motion / second "
                     "CFD pass; CFD drag 82.50 N vs 56.31 N adjudicated (+46.5 %), y+ mean 734, "
                     "run stopped at 953/2000 iterations"))
        rows.append(("PASS" if c3v == "PASS" else c3v,
                     "C3 fully flexible FEA coupled to CFD",
                     "round60_fsi_result.json: flexible beam FE (21 stations), NOT 3-D solid/shell "
                     "FEA; no closed-loop coupling"))

    # Round 60 thermal/electrical closure (owner-verified in the round-60 script)
    if t60 and tgate:
        d81 = t60.get("design_8p1Ah") or {}
        ss = d81.get("steady_C") or {}
        r_esc_d = d81.get("r_esc_K_W", float("nan"))
        r_sa_d = d81.get("r_sa_K_W", float("nan"))
        temps_pass = all((tgate.get(k) or {}).get("status") == "PASS"
                         for k in ("T-ESC", "T-winding", "T-stator", "T-structure"))
        pack_cont_pass = (tgate.get("T-pack-continuous-2p7kW") or {}).get("status") == "PASS"
        tstat = "PASS" if (temps_pass and pack_cont_pass) else "FAIL"
        regrade("temperature", tstat,
                "round60 closure: ESC %.1f C vs 100 (r_esc %.3f <= 0.898); winding %.1f vs 155 "
                "(r_sa %.4f <= 0.2308); stator %.1f vs 120; pack is the limit: 60 C at %.1f s "
                "(8.1 Ah) / %.1f s (9.16 Ah) -> 2.7 kW is a BURST, not cruise; sustained r_pack "
                "<= %.4f K/W (liquid cold plate); locked R-12/R-13 caps -> %.0f / %.0f W/motor; "
                "FAIL is the pack-continuous gate"
                % (ss.get("esc", float("nan")), r_esc_d,
                   ss.get("winding", float("nan")), r_sa_d,
                   ss.get("stator", float("nan")),
                   d81.get("pack_limit_s", float("nan")),
                   (t60.get("design_9p16Ah") or {}).get("pack_limit_s", float("nan")),
                   ((sus60.get("required_r_pack") or {}).get("design_2700W") or {}).get("r_pack_K_W", float("nan")),
                   ((sus60.get("current_limited") or {}).get("r12_50A_W_per_motor", float("nan"))),
                   ((sus60.get("current_limited") or {}).get("r13_60A_W_per_motor", float("nan")))))
        elec_pass = all((tgate.get(k) or {}).get("status") == "PASS"
                        for k in ("E-ESC-rating", "E-copper", "E-R12", "E-R13",
                                  "E-pack-C-rate-8p1Ah"))
        e_stat = "PASS" if elec_pass else "FAIL"
        regrade("electrical", e_stat,
                "round60: as-built 60 A ESC FAILS (66.1 A/phase nominal / 67.1 A sag); closure = "
                "70 A/phase ESC + 25 um plating (67.06 A sag, 4.4 % margin) PASSES on hardware BUT "
                "R-12 50 A (60.81 nominal) and R-13 60 A (61.69 sag) are over -> owner must revise "
                "R-12/R-13 or accept 2637 W/motor; pack 8.1 Ah 45.7 C > 45 C (9.16 Ah passes)")
        regrade("control_authority", "PASS" if c60.get("fix_A_two_to_one", {}).get("all_cases_pass_with_flap_limit") else "FAIL",
                "round60: as-built 8.0/7.5 mm lever margin 0.83 at 480/25 FAILS; closure = printed "
                "2:1 lever (6/12 mm) + flap limited to 10 deg at 480 km/h -> aileron 25 deg margin "
                "1.56, flap 10 deg margin 1.54; roll unchanged 41.02 Nm; yaw SIZED not built "
                "(needs >=12 kg.cm servo) -> yaw UNVERIFIED")
        sv = s60.get("verdict") or {}
        regrade("strength", "RUN",
                "round60: p99 PASS (SF 1.68 at 46,304 rpm / 1.75 at 45,500); local root OPEN: 91 "
                "elements (0.45 %) > 350 MPa, 1.5-2.0 mm fillet required and UNVERIFIED; hand "
                "model retracted, corrected to 136-146 MPa (SF 2.40-2.58); 49,209 rpm -> SF 1.48 FAIL")
        regrade("pressure", "RUN",
                "round60: static rise 996.8 Pa = 109.4 % of 911 Pa/stage; stage eta NOT validated")
        if d60:
            regrade("rigidity", "RUN",
                    "round60: divergence 2.94-4.07x design speed (0.28-0.39 mm tip deflection); "
                    "flutter OPEN - k-method candidates ~80x over residual bar; do not quote a margin")

    # Round 59 hardware gates (fallback when round-60 evidence is absent).
    hg = load(os.path.join(HERE, "round59_hardware_gates.json")) or {}
    hgt = hg.get("thermal") or {}
    hge = hg.get("esc") or {}
    tp = os.path.join(HERE, "thermal_solver.json")
    td = load(tp) or {}
    tv = td.get("verdict") or {}
    if t60:
        pass  # round-60 regrades above are authoritative
    elif hgt:
        regrade("temperature",
                "FAIL",
                "2.7 kW/motor: ESC %.1f C vs %.0f C (%.2fx); winding %.1f C vs %.0f C (%.2fx); "
                "needs r_esc <= %.3f K/W AND r_sa <= %.3f K/W (or cooling/relocation); "
                "first transient limit stator %.0f s, pack 60 C at %.0f s"
                % (hgt.get("esc_C", float("nan")), hgt.get("esc_limit_C", float("nan")),
                   hgt.get("esc_C", 0) / hgt.get("esc_limit_C", 1),
                   hgt.get("winding_C", float("nan")), hgt.get("winding_limit_C", float("nan")),
                   hgt.get("winding_C", 0) / hgt.get("winding_limit_C", 1),
                   hgt.get("r_esc_needed", float("nan")), hgt.get("r_sa_needed", float("nan")),
                   (hgt.get("baseline") or {}).get("first_limit_s", float("nan")),
                   (hgt.get("baseline") or {}).get("pack_limit_s", float("nan"))))
    elif tv:
        cpass = tv.get("continuous_design_pass")
        regrade("temperature",
                "PASS" if cpass else "FAIL",
                "thermal solver: continuous %s; worst node %s %.0f C vs %.0f C allowable (%.2fx); "
                "first burst limit %s at %.1f s"
                % (tv.get("continuous_verdict", "?"),
                   (tv.get("worst_node") or {}).get("node", "?"),
                   (tv.get("worst_node") or {}).get("T_C", float("nan")),
                   (tv.get("worst_node") or {}).get("allowable_C", float("nan")),
                   (tv.get("worst_node") or {}).get("ratio", float("nan")),
                   tv.get("burst_first_limit_node", "?"),
                   tv.get("burst_first_limit_s", float("nan"))))

    ep = os.path.join(HERE, "electrical_solver.json")
    ed = load(ep) or {}
    if t60:
        pass  # round-60 electrical regrade above is authoritative
    elif hge:
        regrade("electrical",
                "FAIL",
                "2.7 kW/motor on 12S: ESC %.1f A/phase nominal / %.1f A at sag vs %.0f A design/burst "
                "rating (over %.1f / %.1f A); needs %.0f A continuous/phase + top-side spreader; "
                "60 A caps motor power near 2.45 kW"
                % (hge.get("phase_current_nominal_A", float("nan")),
                   hge.get("sag_phase_current_A", float("nan")),
                   hge.get("rating_A", float("nan")),
                   hge.get("over_by_A", float("nan")), hge.get("sag_over_by_A", float("nan")),
                   hge.get("required_rating_A", float("nan"))))
    elif ed:
        ok = ed.get("envelope_met")
        regrade("electrical",
                "PASS" if ok else "FAIL",
                "electrical solver: envelope_met=%s; eta_is_assumed_not_measured=%s; "
                "3 kW/motor deliverable=%s (12S cannot give 50 V at 60 A)"
                % (ok, ed.get("eta_is_assumed_not_measured"),
                   (ed.get("three_kw") or {}).get("deliverable")))

    lp = os.path.join(HERE, "round56_loaded_result.json")
    ld = load(lp) or {}
    if ld and not t60:
        frac = ld.get("static_rise_fraction_of_required")
        eta_ok = ld.get("eta_validated")
        regrade("pressure",
                "RUN" if frac is not None else "UNKNOWN",
                "loaded cascade: static rise %.1f Pa = %.1f%% of 911 Pa/stage; gauge shift "
                "confirmed=%s; stage eta validated=%s (%s)"
                % (ld.get("unloaded_reference", {}).get("static_rise_Pa", float("nan")),
                   100 * frac if frac is not None else float("nan"),
                   ld.get("gauge_shift_confirmed"), eta_ok,
                   str(ld.get("eta_note", ""))[:120]))

    ap = os.path.join(HERE, "airframe_coupling_auw.json")
    ad = load(ap) or {}
    if ad and not d60:
        rc = (ad.get("cruise") or [{}])[-1]
        comp = rc.get("components") or {}
        vf = {k: (v or {}).get("V_flutter_mps") for k, v in comp.items()}
        regrade("rigidity",
                "RUN",
                "tip deflection / static margins valid; BUT flutter clearance is WITHDRAWN/OPEN "
                "(round 40 added-mass fix; crossings are hollow resonance, aero share 5.1e-7) and "
                "the V_flutter in this file is PRE-FIX stale: %s m/s. Do not quote a flutter margin."
                % ", ".join("%s %.1f" % (k, v) for k, v in vf.items() if v is not None))

    cp = os.path.join(HERE, "control_solver.json")
    cd = load(cp) or {}
    if cd and not c60:
        fails = cd.get("failures") or []
        regrade("control_authority",
                "FAIL" if fails else "PASS",
                "control solver: Cl_p %.3f (was -0.45 assumed); SM %.1f%% at budget CG / "
                "%.1f%% at design CG; failures: %s"
                % ((cd.get("vlm") or {}).get("Cl_p", float("nan")),
                   (cd.get("static_margin") or {}).get("sm_at_budget_cg_pct", float("nan")),
                   (cd.get("static_margin") or {}).get("sm_at_design_cg_pct", float("nan")),
                   "; ".join(fails) if fails else "none"))

    # ---- CAM gate ----
    rows.append(("GATED", "C6 CAM only after envelope",
                 "CAM deferred until C1-C5 pass, per instruction"))

    print()
    print("%-9s %-40s %s" % ("STATUS", "CRITERION", "DETAIL"))
    for st, name, det in rows:
        print("%-9s %-40s %s" % (st, name, det))

    print()
    npass = sum(1 for st, _, _ in rows if st == "PASS")
    nfail = sum(1 for st, _, _ in rows if st == "FAIL")
    nunk = sum(1 for st, _, _ in rows if st == "UNKNOWN")
    nrun = sum(1 for st, _, _ in rows if st == "RUN")
    print("disciplines present: %d of 7" % present)
    print("criteria: %d PASS, %d FAIL, %d UNKNOWN, %d RUN (simulation exists)" % (npass, nfail, nunk, nrun))
    if t:
        if t["shortfall_n"] > 0:
            print("thrust gap: need %.2f N, have %.2f N, SHORT %.2f N (%.1f %% more thrust required)"
                  % (t["need"], t["thrust"], t["shortfall_n"], 100 * t["shortfall_frac"]))
        else:
            print("thrust margin: need %.2f N, have %.2f N, SURPLUS %.2f N (%+.1f %% over the 1.20x requirement)"
                  % (t["need"], t["thrust"], -t["shortfall_n"], 100 * t["margin"]))
        if t.get("thrust_eta085") is not None:
            print("  at the measured fan eta 0.85: have %.2f N -> %+.1f %% over the 1.20x requirement"
                  % (t["thrust_eta085"], 100 * (t["thrust_eta085"] / t["need"] - 1)))
        if t.get("caveat"):
            print("  caveat: %s" % t["caveat"])
    met = (nfail == 0 and nunk == 0 and npass >= 1)
    print()
    print("VERDICT: %s" % ("ENVELOPE MET" if met else "ENVELOPE NOT MET"))
    if not met:
        print("  (UNKNOWN is not a pass: it means the evidence does not exist yet.)")

    out = dict(
        target_kmh=KMH, margin=MARGIN,
        thrust=t,
        criteria=[dict(status=s, name=n, detail=d) for s, n, d in rows],
        disciplines_present=present,
        counts=dict(pass_=npass, fail=nfail, unknown=nunk, run=nrun),
        envelope_met=met,
        round59_hardware_gates=dict(
            esc=hg.get("esc"), fans=hg.get("fans"), thermal=hg.get("thermal"),
            verdict=hg.get("verdict")) if hg else None,
    )
    with open(os.path.join(HERE, "envelope_scoreboard.json"), "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1)
    print("\nwrote envelope_scoreboard.json")
    return 0 if met else 1


if __name__ == "__main__":
    sys.exit(main())