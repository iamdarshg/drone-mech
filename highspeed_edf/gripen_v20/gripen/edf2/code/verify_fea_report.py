#!/usr/bin/env python3
"""Re-derive every figure quoted in REPORT_FEA_COMBINED.md from its source file.

WHY. A report written from memory of the run is not evidence. This reads the actual
JSON outputs and the .dat statistics, and exits non-zero on any drift, so the document
cannot quietly become wrong the way the earlier stale-number defects in this
programme did.
"""
import json
import math
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
EDF2 = os.path.dirname(HERE)
DOC = os.path.join(HERE, "REPORT_FEA_COMBINED.md")
FEA = os.path.join(EDF2, "fea")

fails, checks = [], 0


def chk(name, ok, detail=""):
    global checks
    checks += 1
    print(("PASS " if ok else "FAIL ") + name + ("  " + detail if detail else ""))
    if not ok:
        fails.append(name)


def near(a, b, tol):
    return abs(a - b) <= tol


def main():
    doc = open(DOC, encoding="utf-8").read()

    # ---- certification -------------------------------------------------
    cert = json.load(open(os.path.join(FEA, "cert", "cert.json")))
    chk("certified flag is true", cert["certified"] is True)
    chk("mean Sxx 39.159 MPa", near(cert["mean_sxx_MPa"], 39.159, 0.01),
        "%.4f" % cert["mean_sxx_MPa"])
    chk("closed form 39.250 MPa", near(cert["closed_MPa"], 39.25, 0.001),
        "%.4f" % cert["closed_MPa"])
    chk("reaction -978.98 N", near(abs(cert["sum_rfx_N"]), 978.98, 0.5),
        "%.2f" % cert["sum_rfx_N"])
    chk("expected 981.25 N", near(cert["expected_N"], 981.25, 0.01),
        "%.2f" % cert["expected_N"])
    chk("quarter ratio 0.2500", near(cert["quarter_ratio"], 0.25, 0.001),
        "%.4f" % cert["quarter_ratio"])
    # the two 0.9977 ratios the document quotes
    r_s = cert["mean_sxx_MPa"] / cert["closed_MPa"]
    r_f = abs(cert["sum_rfx_N"]) / cert["expected_N"]
    chk("stress ratio rounds to 0.9977", round(r_s, 4) == 0.9977, "%.6f" % r_s)
    chk("force ratio rounds to 0.9977", round(r_f, 4) == 0.9977, "%.6f" % r_f)

    # ---- five-load result + control ------------------------------------
    b5 = json.load(open(os.path.join(FEA, "blade5", "blade5.json")))
    chk("mesh nodes 1568", b5["mesh"]["nodes"] == 1568, str(b5["mesh"]["nodes"]))
    chk("mesh tets 4530", b5["mesh"]["tets"] == 4530, str(b5["mesh"]["tets"]))
    chk("root nodes 170", b5["root_nodes"] == 170, str(b5["root_nodes"]))
    chk("peak VM 1630.8 MPa",
        near(b5["result"]["max_vm_MPa"], 1630.8, 0.15),
        "%.4f" % b5["result"]["max_vm_MPa"])
    chk("mean|Sxx| full 20.75 MPa",
        near(b5["result"]["mean_abs_sxx_MPa"], 20.75, 0.01),
        "%.3f" % b5["result"]["mean_abs_sxx_MPa"])
    chk("mean|Sxx| mass-free 2.23 MPa",
        near(b5["control_mass_free"]["mean_abs_sxx_MPa"], 2.23, 0.01),
        "%.3f" % b5["control_mass_free"]["mean_abs_sxx_MPa"])
    chk("body-force share 89.2 %",
        near(b5["body_force_share_pct"], 89.2, 0.15),
        "%.2f" % b5["body_force_share_pct"])
    chk("SF on peak is 0.21", near(b5["safety_factor"], 0.21, 0.005),
        "%.4f" % b5["safety_factor"])
    # the control drop is arithmetically consistent with the quoted share
    drop = 1.0 - (b5["control_mass_free"]["mean_abs_sxx_MPa"]
                  / b5["result"]["mean_abs_sxx_MPa"])
    chk("share recomputes from the two means",
        near(100 * drop, b5["body_force_share_pct"], 0.05),
        "%.2f vs %.2f" % (100 * drop, b5["body_force_share_pct"]))

    # ---- refinement ----------------------------------------------------
    part = json.load(open(os.path.join(FEA, "refine2", "partial.json")))
    chk("two refinement levels available", len(part) >= 2, str(len(part)))
    if len(part) >= 2:
        a, b = part[0], part[-1]
        chk("level0 tets 4527", a["tets"] == 4527, str(a["tets"]))
        chk("level1 tets 20378", b["tets"] == 20378, str(b["tets"]))
        chk("peak 1528.7 -> 2220.4",
            near(a["peak"], 1528.7, 0.5) and near(b["peak"], 2220.4, 0.5),
            "%.1f -> %.1f" % (a["peak"], b["peak"]))
        chk("p99 160.2 -> 149.9",
            near(a["p99"], 160.2, 0.5) and near(b["p99"], 149.9, 0.5),
            "%.1f -> %.1f" % (a["p99"], b["p99"]))
        chk("p95 77.4 -> 90.9",
            near(a["p95"], 77.4, 0.5) and near(b["p95"], 90.9, 0.5),
            "%.1f -> %.1f" % (a["p95"], b["p95"]))
        chk("median 10.7 -> 12.9",
            near(a["median"], 10.7, 0.2) and near(b["median"], 12.9, 0.2),
            "%.1f -> %.1f" % (a["median"], b["median"]))
        chk("peak rose 45 %", near(100 * (b["peak"] / a["peak"] - 1), 45.2, 1.5),
            "%.1f %%" % (100 * (b["peak"] / a["peak"] - 1)))
        chk("p99 fell ~6 %", near(100 * (b["p99"] / a["p99"] - 1), -6.4, 1.5),
            "%.1f %%" % (100 * (b["p99"] / a["p99"] - 1)))
        chk("refinement is a real 4.5x in tets",
            near(b["tets"] / a["tets"], 4.50, 0.06),
            "x%.3f" % (b["tets"] / a["tets"]))
        # the safety factors the document quotes from p99
        # BOTH ends of the p99 band are quoted, because SF depends on which mesh it
        # is read from. A single "2.2" hid that the range spans 2.19-2.33.
        sf_a = 350.0 / a["p99"]
        sf_b = 350.0 / b["p99"]
        chk("SF from p99 vs 350 MPa = 2.19-2.33",
            near(sf_a, 2.19, 0.02) and near(sf_b, 2.33, 0.02),
            "%.2f-%.2f" % (sf_a, sf_b))
        sh_a = 550.0 / a["p99"]
        sh_b = 550.0 / b["p99"]
        chk("SF from p99 vs 550 MPa = 3.44-3.67",
            near(sh_a, 3.44, 0.05) and near(sh_b, 3.67, 0.05),
            "%.2f-%.2f" % (sh_a, sh_b))
        chk("over-allowable on peak = 4.4x-6.3x",
            near(a["peak"] / 350.0, 4.37, 0.05)
            and near(b["peak"] / 350.0, 6.34, 0.05),
            "%.2fx-%.2fx" % (a["peak"] / 350.0, b["peak"] / 350.0))

    # ---- the loads the document claims ---------------------------------
    la = b5["loads_applied"]
    chk("rpm 45500", near(la["centrifugal_rpm"], 45500.0, 0.1))
    chk("gravity 9.80665", near(la["gravity_m_s2"], 9.80665, 1e-9))
    chk("aero 25 N", near(la["aero_N_total"], 25.0, 1e-9))
    chk("thermal 20 -> 29.6", la["thermal_C"] == [20.0, 29.6], str(la["thermal_C"]))
    chk("actuation declared absent",
        "actuation_hinge" in b5["loads_not_applied"])
    chk("hub conduction declared absent",
        "motor_hub_conduction" in b5["loads_not_applied"])

    # the claim "no airframe node in the thermal network" must still be true
    tn = json.load(open(os.path.join(HERE, "thermal_network.json")))
    nodes = set()
    def walk(o):
        if isinstance(o, dict):
            for k, v in o.items():
                nodes.add(k); walk(v)
        elif isinstance(o, list):
            for v in o: walk(v)
    walk(tn.get("results", {}))
    has_struct = any(s in n.lower() for n in nodes
                     for s in ("blade", "hub", "airframe", "skin"))
    chk("thermal network still has no blade/hub/airframe node", not has_struct)

    # hinge moments must still be null in the load data
    vlm = json.load(open(os.path.join(EDF2, "data", "vlm_loads_auw.json")))
    chk("hinge moments still null (actuation genuinely unavailable)",
        all(c.get("hinge_moments") is None for c in vlm["cases"]))

    # ---- the document must QUOTE the correct figures, not just the right words --
    # A prose-only check is decoration: mutating "1630.8 MPa" to "9999.9 MPa" left
    # this verifier GREEN, which a mutation test caught. So the numbers are pinned.
    def pin(label, needle, source_value, tol, expect_count=None):
        """The document must contain `needle`, `needle` must equal the source value
        within tol, AND (optionally) it must appear an exact number of times.

        WHY THE COUNT. Pinning presence alone is decoration when a number is quoted
        twice: a mutation test that replaced the FIRST "1630.8 MPa" with "9999.9 MPa"
        left the verifier GREEN because the second occurrence still satisfied the
        presence test. Counting makes every occurrence load-bearing.
        """
        try:
            got = float(needle.split()[0].rstrip("MPa%xX,").replace("\u00d7", ""))
        except (ValueError, IndexError):
            chk(label, False, "unparseable needle %r" % needle)
            return
        present = needle in doc
        count_ok = True
        n = doc.count(needle)
        if expect_count is not None:
            count_ok = (n == expect_count)
        chk(label,
            near(got, source_value, tol) and present and count_ok,
            "doc %.4g vs source %.4g, %d occurrence(s)" % (got, source_value, n))

    # 1630.8 appears twice on purpose: once as the single-solve peak, once inside the
    # withdrawal paragraph about the vacuous clmax refinement. Both must survive.
    pin("peak VM is 1630.8 in the doc AND in the source",
        "1630.8 MPa", b5["result"]["max_vm_MPa"], 0.15, expect_count=2)
    pin("mean|Sxx| 20.75 pins",
        "20.75 MPa", b5["result"]["mean_abs_sxx_MPa"], 0.01)
    pin("mass-free mean 2.23 pins",
        "2.23 MPa", b5["control_mass_free"]["mean_abs_sxx_MPa"], 0.01)
    pin("body-force share 89.2 pins",
        "89.2 %", b5["body_force_share_pct"], 0.15)
    pin("SF on peak 0.21 pins",
        "0.21", b5["safety_factor"], 0.006)
    pin("certified mean Sxx 39.159 pins",
        "39.159 MPa", cert["mean_sxx_MPa"], 0.001)
    pin("certified closed form 39.250 pins",
        "39.250 MPa", cert["closed_MPa"], 0.001)
    pin("certified reaction 978.98 pins",
        "978.98 N", abs(cert["sum_rfx_N"]), 0.5)
    pin("certified expected force 981.25 pins",
        "981.25 N", cert["expected_N"], 0.01)
    if len(part) >= 2:
        a2, b2 = part[0], part[-1]
        pin("refine level0 peak 1528.7 pins", "1528.7 MPa", a2["peak"], 0.5)
        pin("refine level1 peak 2220.4 pins", "2220.4 MPa", b2["peak"], 0.5)
        pin("refine p99 160.2 pins", "160.2 MPa", a2["p99"], 0.5)
        pin("refine p99 149.9 pins", "149.9 MPa", b2["p99"], 0.5)
        chk("level0 tets 4,527 quoted", "4,527" in doc)
        chk("level1 tets 20,378 quoted", "20,378" in doc)
        # the ranges the doc quotes must match arithmetic on the data. The low bound
        # "2.19" also appears in the parenthetical that names which mesh it came
        # from, so the count is pinned at 2 rather than left to presence alone.
        chk("SF range 2.19-2.33 quoted",
            "2.19" in doc and "2.33" in doc
            and doc.count("2.19") == 2 and doc.count("2.33") == 2
            and near(350.0 / a2["p99"], 2.19, 0.02)
            and near(350.0 / b2["p99"], 2.33, 0.02),
            "%.2f-%.2f, 2.19x%d 2.33x%d"
            % (350.0 / a2["p99"], 350.0 / b2["p99"],
               doc.count("2.19"), doc.count("2.33")))
        chk("over-allowable range 4.4x-6.3x quoted",
            "4.4" in doc and "6.3" in doc
            and near(a2["peak"] / 350.0, 4.37, 0.05)
            and near(b2["peak"] / 350.0, 6.34, 0.05),
            "%.2f-%.2f" % (a2["peak"] / 350.0, b2["peak"] / 350.0))
    chk("mesh 1,568 nodes and 4,530 tets quoted",
        "1568" in doc and "4530" in doc)
    chk("170 root nodes quoted", "170 root" in doc)

    # These two need a REGEX, not a substring: "66 %" contains "6 %", so a plain
    # substring test stayed green when the document was mutated from "6 %" to "66 %".
    # A mutation test caught that, which is the only reason it is regex here.
    chk("peak rise 45 % quoted", re.search(r"\b45\s*%", doc) is not None)
    chk("p99 fall -6 % quoted (not 66 %)", re.search(r"−6\s*%|-6\s*%", doc) is not None)

    # ---- the peak-LOCATION evidence -----------------------------------
    pl = json.load(open(os.path.join(FEA, "refine2", "peak_location.json")))
    ks = sorted(pl)
    chk("two peak-location levels", len(ks) >= 2, str(ks))
    if len(ks) >= 2:
        p0, p1 = pl[ks[0]], pl[ks[1]]
        chk("peak migrates toward the root (3.363 -> 1.347 mm)",
            near(p0["peak_at_radial_mm"], 3.363, 0.01)
            and near(p1["peak_at_radial_mm"], 1.347, 0.01),
            "%.3f -> %.3f" % (p0["peak_at_radial_mm"], p1["peak_at_radial_mm"]))
        chk("peak/p99 grows 9.5x -> 14.8x",
            near(p0["peak_over_p99"], 9.5, 0.15)
            and near(p1["peak_over_p99"], 14.8, 0.2),
            "%.1f -> %.1f" % (p0["peak_over_p99"], p1["peak_over_p99"]))
        chk("only 0.6 % / 0.4 % of elements exceed 350 MPa",
            near(p0["pct_over_allowable_all"], 0.6, 0.1)
            and near(p1["pct_over_allowable_all"], 0.4, 0.1),
            "%.2f / %.2f" % (p0["pct_over_allowable_all"],
                             p1["pct_over_allowable_all"]))
        # the document must quote those two percentages, checked numerically rather
        # than by substring (a substring test let "0.6 %" -> "9.9 %" pass).
        chk("doc quotes 0.6 % and 0.4 % exactly",
            ("%.1f %%" % p0["pct_over_allowable_all"]) in doc
            and ("%.1f %%" % p1["pct_over_allowable_all"]) in doc,
            "looked for %.1f %% and %.1f %%"
            % (p0["pct_over_allowable_all"], p1["pct_over_allowable_all"]))
        # the load-bearing claim: excluding the top 1 % NO element is over stressed
        chk("0.0 % exceed the allowable once the top 1 % is excluded",
            p0["pct_over_allowable_excluding_top1pct"] == 0.0
            and p1["pct_over_allowable_excluding_top1pct"] == 0.0,
            "%.2f / %.2f" % (p0["pct_over_allowable_excluding_top1pct"],
                             p1["pct_over_allowable_excluding_top1pct"]))
        chk("both peaks sit in the root 15 % of span",
            p0["peak_at_frac_of_span"] < 0.15 and p1["peak_at_frac_of_span"] < 0.15,
            "%.3f / %.3f" % (p0["peak_at_frac_of_span"], p1["peak_at_frac_of_span"]))
        chk("doc quotes the peak migration distances",
            "3.363" in doc and "1.347" in doc)
        chk("doc states the 0.0 % exclusion result", "0.0 %" in doc)

    # ---- document must state the withdrawal, not the retracted verdict --
    chk("document retracts the vacuous refinement verdict",
        "withdrawn" in doc.lower() and "topologically identical" in doc.lower())
    chk("document does not claim the 16x level finished",
        "had not finished" in doc.lower())
    chk("document labels material as assumed",
        "assumed" in doc.lower())

    print()
    print("%d checks, %d failed" % (checks, len(fails)))
    if fails:
        print("DRIFT:")
        for f in fails:
            print("  - " + f)
        return 1
    print("VERDICT: report matches its sources")
    return 0


if __name__ == "__main__":
    sys.exit(main())