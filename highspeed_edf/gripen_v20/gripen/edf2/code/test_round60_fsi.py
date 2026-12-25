#!/usr/bin/env python3
"""Tests for round60_fsi_result.json against the raw evidence files.

Run: python test_round60_fsi.py
"""
import json, os, re, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
EV = os.path.join(HERE, "round60_fsi_evidence")
R = json.load(open(os.path.join(HERE, "round60_fsi_result.json")))

fails = []
checks = [0]
def check(name, cond, detail=""):
    checks[0] += 1
    print(("PASS " if cond else "FAIL ") + name + ((" :: " + str(detail)) if detail else ""))
    if not cond:
        fails.append(name)

# 1. honest classification: no coupled claim, no fsi_coupled.json
check("classification is one-way", R["classification"] == "ONE_WAY_STATIC_AEROELASTIC")
check("coupled flag false", R["coupled"] is False)
check("fsi_coupled.json not written",
      not os.path.exists(os.path.join(HERE, "fsi_coupled.json")))
check("C2 verdict UNKNOWN", R["verdict"]["C2_coupled_openfoam_aeroelastic_run"] == "UNKNOWN")
check("C3 verdict UNKNOWN", R["verdict"]["C3_fully_flexible_fea_coupled_to_cfd"] == "UNKNOWN")

# 2. CFD forces: forces_N from the last log write; force.dat is the 10-step history
log = open(os.path.join(EV, "cfd", "log.simpleFoam.sa"), errors="ignore").read()
last_sum = log.rfind("Sum of forces")
seg = log[last_sum:last_sum + 700]
def _g(lbl):
    m = re.search(lbl + r"\s*:\s*\(([^)]*)\)", seg)
    return [float(x) for x in m.group(1).split()]
check("force total matches log last write", np.allclose(R["cfd"]["forces_N"]["total"], _g("Total"), atol=1e-6),
      (R["cfd"]["forces_N"]["total"], _g("Total")))
check("force pressure matches log", np.allclose(R["cfd"]["forces_N"]["pressure"], _g("Pressure"), atol=1e-6))
check("force viscous matches log", np.allclose(R["cfd"]["forces_N"]["viscous"], _g("Viscous"), atol=1e-6))
f = np.loadtxt(os.path.join(EV, "cfd", "force_sa.dat"), comments="#")
check("force.dat last row t=950", abs(f[-1, 0] - 950.0) < 1e-9)
check("force.dat last row matches logged history", np.allclose(R["cfd"]["force_history_last_row"]["total"], f[-1, 1:4], atol=1e-9))
_pre = log[:last_sum]
_last_t = re.findall(r"^Time = (\d+)\s*$", _pre, re.M)
check("last force write belongs to iteration 952 (logged before Time=953)",
      _last_t and int(_last_t[-1]) == 952 and last_sum < log.rfind("Time = 953"))
check("last20 force range under 0.05 N", max(R["cfd"]["force_history_flatness"]["last20_range_N"]) < 0.05,
      R["cfd"]["force_history_flatness"]["last20_range_N"])

# 3. iterations from log
times = re.findall(r"^Time = (\d+)", log, re.M)
check("iterations match log", R["cfd"]["iterations"] == int(times[-1]) == 953)
check("log has no End marker (run cut short)", "End" not in log[-200:])
check("converged flag false", R["cfd"]["converged"] is False)
check("residual control not met", R["cfd"]["residual_control_met"] is False)
check("final Ux residual matches log", abs(R["cfd"]["final_residuals"]["Ux"]["final"] - 4.5223476e-07) < 1e-12)
check("final p residual matches log", abs(R["cfd"]["final_residuals"]["p"]["final"] - 3.0475314e-05) < 1e-12)

# 4. mesh from checkMesh
cm = open(os.path.join(EV, "cfd", "log.checkMesh"), errors="ignore").read()
check("mesh OK", R["cfd"]["mesh"]["mesh_ok"] is True and "Mesh OK." in cm)
check("cells 388414", R["cfd"]["mesh"]["cells"] == 388414)
check("max non-orth 54.68", abs(R["cfd"]["mesh"]["max_non_orthogonality_deg"] - 54.675769) < 1e-3)
check("max skew 2.35", abs(R["cfd"]["mesh"]["max_skewness"] - 2.3491072) < 1e-3)

# 5. y+ recomputed from raw patch values
ytxt = open(os.path.join(EV, "cfd", "yPlus_airframe_800.txt"), errors="ignore").read()
yv = np.array(re.search(r"\(([^()]*)\)", ytxt, re.S).group(1).split(), float)
yp = R["cfd"]["yplus"]
check("y+ n 24375", yp["n"] == yv.size == 24375)
check("y+ mean recomputed", abs(yp["mean"] - yv.mean()) < 1e-6, (yp["mean"], yv.mean()))
check("y+ median recomputed", abs(yp["median"] - np.median(yv)) < 1e-6)
check("y+ max recomputed", abs(yp["max"] - yv.max()) < 1e-6)
check("y+ frac>300 recomputed", abs(yp["frac_above_300"] - (yv > 300).mean()) < 1e-9)
check("y+ frac>1000 recomputed", abs(yp["frac_above_1000"] - (yv > 1000).mean()) < 1e-9)
check("y+ regime is wall-function", "wall-function" in yp["regime"])

# 6. structural numbers consistent with the beam JSONs
b = json.load(open(os.path.join(EV, "fsi_beam60b.json")))
a = json.load(open(os.path.join(EV, "fsi_beam60.json")))
ad = json.load(open(os.path.join(EV, "fsi_beamdiv.json")))
p = R["structure"]["primary_model"]; q = R["structure"]["alternative_model"]
check("primary modes match beam60b", np.allclose(p["modes_hz"], b["modes_hz"]))
check("primary tip deflection matches", abs(p["one_way_static"]["tip_deflection_mm"] - b["static"]["tip_w_mm"]) < 1e-9)
check("primary tip twist matches", abs(p["one_way_static"]["tip_twist_deg"] - b["static"]["tip_phi_deg"]) < 1e-9)
check("primary divergence matches", abs(p["divergence_mps"] - b["divergence_mps"]) < 1e-9)
check("alt modes match beam60", np.allclose(q["modes_hz"], a["modes_hz"]))
check("alt divergence matches beamdiv", abs(q["divergence_mps"] - ad["divergence_mps"]) < 1e-9)
check("alt tip matches beam60", abs(q["one_way_static"]["tip_deflection_mm"] - a["static"]["tip_w_mm"]) < 1e-9)
check("flutter unqualified both", p["flutter"]["qualified"] is False and q["flutter"]["qualified"] is False)
check("flutter residual above bar", p["flutter"]["k_method_residual"] > p["flutter"]["residual_bar"])
check("divergence above design speed both", p["divergence_mps"] > 133.333 and q["divergence_mps"] > 133.333)

# 7. derived aero numbers (from the logged last force write)
V0 = 480.0 / 3.6; Q = 0.5 * 1.225 * V0 * V0; S = 0.2521380966920716
Flast = _g("Total")
check("CL recomputed", abs(R["cfd"]["CL_total"] - Flast[1] / (Q * S)) < 1e-9)
check("CD recomputed", abs(R["cfd"]["CD_total"] - Flast[0] / (Q * S)) < 1e-9)
check("drag excess recomputed", abs(R["cfd"]["aero_consistency"]["drag_excess_pct"] -
                                    (100 * (Flast[0] / 56.31 - 1))) < 1e-6)
check("CFD at alpha0 is downforce", R["cfd"]["CL_total"] < 0)
check("aero inconsistency flagged", "not reconciled" in R["cfd"]["aero_consistency"]["note"])

# 8. no fabricated coupled artefacts
for bad in ("fsi_coupled.json", "aeroelastic_cfd.json", "aero_cfd.json"):
    check("no " + bad, not os.path.exists(os.path.join(HERE, bad)))

# 9. evidence files exist
for rel in ("cfd/log.simpleFoam.sa", "cfd/force_sa.dat", "cfd/log.checkMesh",
            "cfd/yPlus_airframe_800.txt", "wallextract.npz", "fsi_beam60b.json",
            "fsi_beam60.json", "fsi_beamdiv.json"):
    check("evidence " + rel, os.path.exists(os.path.join(EV, rel)))

print("\n%d checks, %d failures" % (checks[0], len(fails)))
sys.exit(1 if fails else 0)
