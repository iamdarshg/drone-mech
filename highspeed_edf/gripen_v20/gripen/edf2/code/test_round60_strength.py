#!/usr/bin/env python3
"""Pinned checks for round60_strength.json (round 60 blade-root strength).

Run:  python test_round60_strength.py
Exit 0 only if every assertion passes.

Two kinds of checks:
  (1) internal consistency of round60_strength.json (verdict logic, SF arithmetic,
      the rpm cases, the retraction);
  (2) traceability: every pinned number in the JSON must equal the number in the
      artefact it came from (refine2_validate/validate.json, round60_reconcile.json,
      round60_designstress.json, round60_clamp.json, round60_beamcheck.json,
      round60_rpm.json, blade_root_stress.json, staged_duct.json, power_closure.json).
That way the summary cannot drift from the FEA/hand-model artefacts.
"""
import json
import math
import os

HERE = os.path.dirname(os.path.abspath(__file__))
EDF2 = os.path.dirname(HERE)
J = os.path.join(HERE, "round60_strength.json")

CHECKS = []


def check(name, ok, detail=""):
    CHECKS.append((name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + name + (("  -- " + detail) if detail else ""))


def load(name, base=HERE):
    with open(os.path.join(base, name)) as f:
        return json.load(f)


def main():
    check("round60_strength.json exists", os.path.exists(J))
    if not os.path.exists(J):
        return 1
    d = load("round60_strength.json")
    val = load("validate.json", os.path.join(EDF2, "fea", "refine2_validate"))
    rec = load("round60_reconcile.json")
    ds = load("round60_designstress.json")
    cl = load("round60_clamp.json")
    bc = load("round60_beamcheck.json")
    rpm = load("round60_rpm.json")
    hand = load("blade_root_stress.json")
    staged = load("staged_duct.json")
    pc = load("power_closure.json")

    # ---------------- 1. adjudication: what owns the strength status ------------
    adj = d["adjudication"]
    check("owning statistic is p99, not the peak",
          adj["owning_statistic"].lower().startswith("p99"),
          adj["owning_statistic"])
    check("peak is declared inadmissible as a design stress",
          adj["peak_admissible"] is False)

    # ---------------- 2. corrected-axis FEA numbers -----------------------------
    corr = {r["level"]: r for r in val["corrected"]}
    s0, s1 = corr["s0"], corr["s1"]
    check("validate.json validated flag is true", val["validated"] is True)
    check("s1 mesh has 20378 tets", s1["tets"] == 20378, str(s1["tets"]))
    check("s0 peak is 1562.3 MPa", abs(s0["peak"] - 1562.32) < 0.1, str(s0["peak"]))
    check("s1 peak is 3086.6 MPa", abs(s1["peak"] - 3086.64) < 0.1, str(s1["peak"]))
    check("peak grows s0->s1 by ~1.98x",
          abs(s1["peak"] / s0["peak"] - 1.9757) < 0.01,
          "%.3fx" % (s1["peak"] / s0["peak"]))
    check("p99 is stable s0->s1 within 3%",
          abs(s1["p99"] / s0["p99"] - 1.0) < 0.03,
          "%.2f -> %.2f MPa" % (s0["p99"], s1["p99"]))
    check("s1 p99 is 200.54 MPa", abs(s1["p99"] - 200.54) < 0.05, str(s1["p99"]))
    check("SF(p99) at s1 is 1.75", abs(350.0 / s1["p99"] - 1.745) < 0.002,
          "%.3f" % (350.0 / s1["p99"]))
    check("SF(p99) at s0 is 1.71", abs(350.0 / s0["p99"] - 1.712) < 0.002,
          "%.3f" % (350.0 / s0["p99"]))
    check("s0/s1 p99 range quoted in JSON matches validate.sf_range",
          abs(d["fea"]["sf_p99_range"][0] - val["sf_range"][0]) < 1e-6
          and abs(d["fea"]["sf_p99_range"][1] - val["sf_range"][1]) < 1e-6,
          str(d["fea"]["sf_p99_range"]))

    # ---------------- 3. the singularity evidence -------------------------------
    ev = adj["evidence"]
    # peak doubles while element size halves -> p_implied ~ 1.0
    conv = ds["convergence"]
    check("peak/element-size exponent p_implied ~ 1.0 (diverging field)",
          abs(conv["p_implied"] - 1.018) < 0.01, "%.3f" % conv["p_implied"])
    check("element size halves s0->s1",
          conv["el_ratio"] > 1.9, "%.2fx" % conv["el_ratio"])
    # clamp-depth sweep: only the clamp moves the peak
    cases = cl["cases"]
    check("clamp sweep has 6 depths", len(cases) == 6, str(sorted(cases)))
    check("peak moves with clamp depth (3087 -> 5102 -> 11375 -> 691)",
          abs(cases["0.6"]["peak"] - 3086.64) < 0.1
          and abs(cases["1.0"]["peak"] - 5102.21) < 0.1
          and abs(cases["1.5"]["peak"] - 11375.42) < 0.1
          and abs(cases["2.0"]["peak"] - 691.17) < 0.1)
    check("1.5 mm clamp peak sits at the clamp edge (xroot 1.497)",
          abs(cases["1.5"]["peak_xroot"] - 1.4974) < 0.002,
          str(cases["1.5"]["peak_xroot"]))
    check("baseline 0.6 mm clamp peak sits inside the hub (r<13 mm)",
          abs(cl["xmin_mm"] + cases["0.6"]["peak_xroot"] - 12.8475) < 0.002,
          "r=%.3f mm" % (cl["xmin_mm"] + cases["0.6"]["peak_xroot"]))
    check("hub radius quoted is 13.0 mm", abs(cl["hub_r_mm"] - 13.0) < 1e-9)
    # the >350 MPa cluster
    ot = load("round60_over350.json")
    check("91 elements exceed 350 MPa (0.45% of 20378)", ot["n_over"] == 91,
          str(ot["n_over"]))
    check("79 of the 91 are at the TE corner",
          ot["pos_counts"]["TE-corner"] == 79, str(ot["pos_counts"]))
    check("0.45% > 350 MPa is the quoted fraction",
          abs(100.0 * 91 / 20378 - 0.4466) < 0.001,
          "%.2f%%" % (100.0 * 91 / 20378))
    # the TE wedge
    te = load("round60_te.json")
    w = te["te"]["12.85"]["wedge_deg"]
    check("TE wedge at the root is ~12 deg", abs(w - 11.99) < 0.1, "%.2f deg" % w)
    # away from the TE line the max is still 2321 at one root-transition element:
    # the JSON must NOT claim the peak zone is TE-only.
    ex15 = ds["runs"]["s1_corrected"]["excl"]["d>=1.5"]
    check("excl d>=1.5 still leaves max 2320.8", abs(ex15["max"] - 2320.8) < 0.2,
          str(ex15["max"]))
    check("JSON admits the >350 cluster is 79 TE + 11 midspan + 1 LE",
          ev["over350_cluster"]["te"] == 79
          and ev["over350_cluster"]["midspan"] == 11
          and ev["over350_cluster"]["le"] == 1,
          str(ev["over350_cluster"]))

    # ---------------- 4. rpm sensitivity (the crux) ------------------------------
    r = d["design_case"]["rpm_sensitivity"]
    check("45,500 rpm baseline SF(p99) = 1.75",
          abs(r["45500"]["sf_p99"] - rpm["r45500"]["sf_p99"]) < 1e-6)
    check("46,304 rpm SF(p99) = 1.68 (PASS)",
          abs(r["46304"]["sf_p99"] - rpm["r46304"]["sf_p99"]) < 1e-6
          and r["46304"]["sf_p99"] >= 1.5,
          "%.3f" % r["46304"]["sf_p99"])
    check("49,209 rpm SF(p99) = 1.48 (FAIL)",
          abs(r["49209"]["sf_p99"] - rpm["r49209"]["sf_p99"]) < 1e-6
          and r["49209"]["sf_p99"] < 1.5,
          "%.3f" % r["49209"]["sf_p99"])
    check("every rpm row in the JSON matches round60_rpm.json",
          all(abs(r[k.lstrip("r")]["p99"] - rpm[k]["p99"]) < 1e-6 for k in rpm),
          str(sorted(rpm)))
    check("design rpm owning the 2.7 kW 480 km/h case is 46,304",
          abs(d["design_case"]["rpm"] - 46304.0) < 5.0,
          str(d["design_case"]["rpm"]))
    check("45,500 rpm is the FEA/bench baseline, not the design point",
          abs(d["design_case"]["fea_baseline_rpm"] - 45500.0) < 1e-9)
    # 49,209 derivation: the 0.796 measured tip Mach is reproduced at 46,304
    # with the continuity-solved stage-1 inflow, not at 49,209 with Va=149.771.
    check("staged_duct 480 km/h stage-1 rpm is 46,304",
          abs([s for s in staged["sweep"] if abs(s["kmh"] - 480) < 1][0]
              ["per_stage"]["1"]["rpm"] - 46303.74) < 0.5)
    check("power_closure 480 km/h stage-1 rpm is 46,299",
          abs(pc["points"]["480 km/h"]["rpm"]["1"] - 46299.36) < 0.5)
    check("round59 49,209 rpm is kept as the conservative upper bound",
          abs(d["design_case"]["rpm_upper_bound"] - 49208.9) < 0.2)

    # ---------------- 5. hand model: retraction + corrected numbers -------------
    hm = d["hand_model"]
    check("old 203.5 MPa hand model is retracted",
          abs(hm["retracted"]["combined_MPa"] - 203.46) < 0.01
          and hm["retracted"]["status"].upper().startswith("RETRACT"),
          hm["retracted"]["status"])
    check("retracted section was 21.9 x 2.01 mm (mid-span chord)",
          abs(hand["root_section"]["chord_mm"] - 21.9) < 0.01
          and abs(hand["root_section"]["thickness_mm"] - 2.015) < 0.01)
    check("retracted root platform >=3.02 mm is retracted too",
          abs(hm["retracted"]["platform_t_req_mm"] - 3.02) < 0.01,
          str(hm["retracted"]["platform_t_req_mm"]))
    # corrected root-cut beam: 135.6 .. 146 MPa over the root cuts
    cuts = bc["cuts"]
    lo = min(cuts[k]["max_abs_MPa"] for k in ("12.00", "12.50", "12.85", "13.00"))
    hi = max(cuts[k]["max_abs_MPa"] for k in ("12.00", "12.50", "12.85", "13.00"))
    check("corrected root-cut beam range is 135.6-145.6 MPa",
          abs(lo - 135.64) < 0.2 and abs(hi - 145.6) < 0.3,
          "%.1f-%.1f" % (lo, hi))
    check("corrected root-cut max (x=12.85) is 145.6 MPa",
          abs(cuts["12.85"]["max_abs_MPa"] - 145.6) < 0.3,
          str(cuts["12.85"]["max_abs_MPa"]))
    check("JSON hand_model corrected range matches beamcheck",
          abs(hm["corrected"]["root_cut_max_MPa"] - hi) < 1e-6
          and abs(hm["corrected"]["root_cut_min_MPa"] - lo) < 1e-6)
    check("corrected section is the real root loop (A ~10.5 mm2, not 44.1)",
          abs(cuts["12.00"]["A"] - 10.57) < 0.05,
          "A=%.2f mm2" % cuts["12.00"]["A"])
    check("old hand model's 44.1 mm2 section is called out",
          abs(hand["root_section"]["area_mm2"] - 44.12) < 0.05)
    check("root-cut beam SF vs 350 is 2.40 (146 MPa)",
          abs(350.0 / hi - 2.40) < 0.02, "%.2f" % (350.0 / hi))

    # ---------------- 6. the fix: quantified, UNVERIFIED ------------------------
    fx = d["fix"]
    check("fix status is UNVERIFIED", fx["status"] == "UNVERIFIED")
    check("recommended fillet radius 1.5-2.0 mm",
          fx["fillet_radius_mm"] == [1.5, 2.0], str(fx["fillet_radius_mm"]))
    check("required SF is 1.5 against 350 MPa",
          d["allowable_MPa"] == 350.0 and d["sf_required"] == 1.5)
    # Kt budget referenced to the corrected root-cut beam stress
    kt_budget = (350.0 / 1.5) / hi
    check("Kt budget referenced to the corrected beam is 1.60",
          abs(fx["kt_budget"] - kt_budget) < 0.01,
          "%.3f vs %.3f" % (fx["kt_budget"], kt_budget))
    check("allowable local peak for SF 1.5 is 233.3 MPa",
          abs(fx["allowable_local_peak_MPa"] - 233.33) < 0.05,
          str(fx["allowable_local_peak_MPa"]))
    check("a 1.5-2.0 mm fillet is expected to land Kt 1.1-1.3",
          fx["expected_kt_range_mm"] == [1.1, 1.3])
    check("JSON states the fillet submodel did not run / converge",
          "converg" in fx["why_unverified"].lower()
          and "submodel" in fx["why_unverified"].lower())

    # ---------------- 7. verdict consistency ------------------------------------
    v = d["verdict"]
    check("overall verdict is RUN-with-caveat (not a clean PASS)",
          v["status"].upper() == "RUN-WITH-CAVEAT", v["status"])
    check("p99 basis is PASS at the design rpm",
          v["p99_basis"] == "PASS", v["p99_basis"])
    check("local root stress is FAIL / needs the fillet",
          v["local_root_stress"] in ("FAIL", "OPEN"), v["local_root_stress"])
    check("strength is NOT signed off as PASS",
          v["signed_off"] is False)
    check("the 49,209 rpm case is flagged as failing if that rpm owns",
          "49,209" in v["rpm_caveat"] or "49209" in v["rpm_caveat"],
          v["rpm_caveat"][:60])

    # ---------------- 8. provenance ---------------------------------------------
    check("provenance names the solver (CalculiX) and the ccx runs",
          "CalculiX" in d["provenance"] and "ccx" in d["provenance"].lower())
    check("limits list is non-empty", len(d["limits"]) >= 3, str(len(d["limits"])))

    n_pass = sum(1 for _, ok, _ in CHECKS if ok)
    print("\n%d/%d checks passed" % (n_pass, len(CHECKS)))
    return 0 if n_pass == len(CHECKS) else 1


if __name__ == "__main__":
    raise SystemExit(main())
