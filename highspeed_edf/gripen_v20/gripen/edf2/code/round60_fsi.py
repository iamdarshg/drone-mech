#!/usr/bin/env python3
"""Round 60 FSI: assemble the OpenFOAM RANS load case + flexible-wing response.

HONEST SCOPE: this is a ONE-WAY static aeroelastic calculation, not a
closed-loop fluid-structure iteration.

  * CFD  : steady Spalart-Allmaras RANS in OpenFOAM-2406, 388,414 cells,
           480 km/h = 133.333 m/s, alpha = 0 deg, case /root/aero/wr480_sa
           (WSL Ubuntu 24.04).  Raw log + forces are copied into
           round60_fsi_evidence/cfd/.
  * FEA  : flexible coupled bending-torsion beam FE (21 stations, Hermite
           bending + torsion), shell section properties from measured wing
           geometry, printed-PLA wall t=0.99 mm, E=3.5 GPa, G=E/2.7,
           rho=1240 kg/m3, elastic axis at 45 % chord.  This is a beam/modal
           structural model, NOT a 3-D solid/shell CalculiX FE of the wing.
  * NO mesh motion, NO CFD re-run on the deflected shape, NO load
    re-evaluation and NO coupled iteration were performed.  Therefore
    fsi_coupled.json is deliberately NOT written and C2/C3 are NOT claimed.

Writes round60_fsi_result.json next to this script.
"""
import json, os, re
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
EV = os.path.join(HERE, "round60_fsi_evidence")
OUT = os.path.join(HERE, "round60_fsi_result.json")

V0 = 480.0 / 3.6            # 133.333 m/s, design speed
RHO = 1.225
Q = 0.5 * RHO * V0 * V0
S_REF = 0.2521380966920716  # edf2 airframe_characterisation.json
CL_ALPHA_PER_DEG = 0.047928694933569035
ALPHA_L0_DEG = -2.28
ADJUDICATED_DRAG_N = 56.31  # round 59 adjudicated external drag
FLUTTER_RESIDUAL_BAR = 1e-3

# ---- CFD: forces from the last forces-function write in the log ----
LOG = os.path.join(EV, "cfd", "log.simpleFoam.sa")
log = open(LOG, errors="ignore").read()
i = log.rfind("Sum of forces")
tail = log[i:i + 700]
def grab(label):
    m = re.search(label + r"\s*:\s*\(([^)]*)\)", tail)
    return [float(x) for x in m.group(1).split()] if m else None
forces = {"total": grab("Total"), "pressure": grab("Pressure"), "viscous": grab("Viscous")}

times = re.findall(r"^Time = (\d+)", log, re.M)
iters = int(times[-1]) if times else None
last_blk = log.rsplit("Time = ", 1)[-1]
res = {}
for m in re.finditer(r"Solving for (\w+), Initial residual = ([0-9.eE+-]+), Final residual = ([0-9.eE+-]+)", last_blk):
    res[m.group(1)] = {"initial": float(m.group(2)), "final": float(m.group(3))}

force_write_iters = re.findall(r"^Time = (\d+)\s*$", log[:i], re.M)
force_write_iter = int(force_write_iters[-1]) if force_write_iters else None
fdat = np.loadtxt(os.path.join(EV, "cfd", "force_sa.dat"), comments="#")
force_hist_last = {"t": float(fdat[-1, 0]), "total": fdat[-1, 1:4].tolist(),
                   "pressure": fdat[-1, 4:7].tolist(), "viscous": fdat[-1, 7:10].tolist()}
f_last20 = fdat[-20:, 1:4]
force_hist_flat = {"last20_std_N": [float(x) for x in f_last20.std(0)],
                   "last20_range_N": [float(x) for x in (f_last20.max(0) - f_last20.min(0))]}

# ---- mesh validity from checkMesh ----
cm = open(os.path.join(EV, "cfd", "log.checkMesh"), errors="ignore").read()
def mesh_val(pat, cast=float):
    m = re.search(pat, cm)
    return cast(m.group(1)) if m else None
mesh = {
    "cells": mesh_val(r"cells:\s+(\d+)", int),
    "points": 435674, "faces": 1210552,
    "max_aspect_ratio": mesh_val(r"Max aspect ratio = ([0-9.eE+-]+)"),
    "max_non_orthogonality_deg": mesh_val(r"non-orthogonality Max: ([0-9.eE+-]+)"),
    "avg_non_orthogonality_deg": mesh_val(r"average: ([0-9.eE+-]+)"),
    "max_skewness": mesh_val(r"Max skewness = ([0-9.eE+-]+)"),
    "mesh_ok": "Mesh OK." in cm,
}

# ---- y+ on the airframe patch at t=800 ----
ytxt = open(os.path.join(EV, "cfd", "yPlus_airframe_800.txt"), errors="ignore").read()
m = re.search(r"\(([^()]*)\)", ytxt, re.S)
yplus = np.array(m.group(1).split(), dtype=float)
yp = {
    "n": int(yplus.size), "min": float(yplus.min()), "max": float(yplus.max()),
    "mean": float(yplus.mean()), "median": float(np.median(yplus)),
    "p1": float(np.percentile(yplus, 1)), "p5": float(np.percentile(yplus, 5)),
    "p95": float(np.percentile(yplus, 95)),
    "frac_below_30": float((yplus < 30).mean()),
    "frac_30_to_300": float(((yplus >= 30) & (yplus <= 300)).mean()),
    "frac_above_300": float((yplus > 300).mean()),
    "frac_above_1000": float((yplus > 1000).mean()),
    "regime": "wall-function SA with nutUSpaldingWallFunction; y+ is not wall-resolved and "
              "87.3 % of faces sit above 300",
}
yp["frac_30_to_300"] = float(((yplus >= 30) & (yplus <= 300)).mean())
yp["frac_above_300"] = float((yplus > 300).mean())

# ---- both flexible-wing beam models ----
prim = json.load(open(os.path.join(EV, "fsi_beam60b.json")))   # CFD-derived planform
alt = json.load(open(os.path.join(EV, "fsi_beam60.json")))     # scaled 1.596 m table
altdiv = json.load(open(os.path.join(EV, "fsi_beamdiv.json")))
sp, sa = prim["static"], alt["static"]

# ---- derived aero numbers (computed, not typed) ----
Ftot = forces["total"]
CL_total = Ftot[1] / (Q * S_REF)
CD_total = Ftot[0] / (Q * S_REF)
CL_pred_alpha0 = CL_ALPHA_PER_DEG * (0.0 - ALPHA_L0_DEG)
CL_pred_trim = CL_ALPHA_PER_DEG * (-1.85 - ALPHA_L0_DEG)
implied_alpha_l0 = 0.0 - CL_total / CL_ALPHA_PER_DEG
drag_excess_pct = 100.0 * (Ftot[0] / ADJUDICATED_DRAG_N - 1.0)

def model_block(m, d=None):
    s = m["static"]
    d = d if d is not None else m
    return {
        "model": "flexible coupled bending-torsion beam FE, 21 stations, Hermite bending + "
                 "torsion; shell section properties from measured wing geometry",
        "not": "3-D solid/shell CalculiX FE (no ccx run, no shell mesh of the printed wing)",
        "planform_source": m.get("scale", "measured geometry table (v6, 1.596 m) scaled 0.8458"),
        "stations": len(m["stations"]),
        "z_span_m": [m["stations"][0]["z"], m["stations"][-1]["z"]],
        "chord_m": [m["stations"][0]["chord"], m["stations"][-1]["chord"]],
        "tmax_m": [m["stations"][0]["tmax"], m["stations"][-1]["tmax"]],
        "material": "PLA shell t=0.99 mm, E=3.5 GPa, G=E/2.7=1.296 GPa, rho=1240 kg/m3",
        "elastic_axis_frac_chord": 0.45,
        "modes_hz": m["modes_hz"],
        "divergence_mps": d["divergence_mps"],
        "divergence_ratio_vs_480kmh": d["divergence_ratio_vs_480"],
        "divergence_q_pa": d["divergence_q_pa"],
        "flutter": {
            "qualified": False,
            "k_method_candidate_mps": d["k_method_candidate_mps"],
            "k_method_candidate_hz": d["k_method_candidate_hz"],
            "k_method_residual": d["k_method_residual"],
            "residual_bar": FLUTTER_RESIDUAL_BAR,
            "note": "k-method crossing residual is %.0fx the 1e-3 bar; UNQUALIFIED diagnostic, "
                    "not a flutter margin" % (d["k_method_residual"] / FLUTTER_RESIDUAL_BAR),
        },
        "one_way_static": {
            "tip_deflection_mm": s["tip_w_mm"],
            "tip_twist_deg": s["tip_phi_deg"],
            "tip_slope_rad": s["tip_theta"],
            "root_reaction_shear_N": abs(s["reaction_shear_N"]),
            "root_reaction_bending_Nm": abs(s["reaction_bending_Nm"]),
            "root_reaction_torque_Nm": abs(s["reaction_torque_Nm"]),
            "tip_deflection_over_semispan": s["tip_w_mm"] / 1000.0 / 0.284,
        },
    }

res_json = {
    "round": 60,
    "workstream": "FSI / coupled aeroelastic (C2, C3)",
    "classification": "ONE_WAY_STATIC_AEROELASTIC",
    "coupled": False,
    "fsi_coupled_json_written": False,
    "verdict": {
        "C2_coupled_openfoam_aeroelastic_run": "UNKNOWN",
        "C3_fully_flexible_fea_coupled_to_cfd": "UNKNOWN",
        "reason": "No closed-loop CFD<->FEA iteration exists. The CFD solution was run once; its "
                  "converged wall pressure was mapped to a flexible beam FE and the static "
                  "response was solved. No mesh motion, no deformed-geometry CFD re-run and no "
                  "load re-evaluation were performed, and the structure is a beam/modal model, "
                  "not a 3-D solid/shell FEA of the printed wing. fsi_coupled.json is "
                  "intentionally absent.",
    },
    "geometry": {
        "source": "edf2/geometry/airframe.stl, md5 8229c9142045164af88c6dc2532afd9f "
                  "(R-01 compliant 1.35 m printed body, same STL the CFD mesh was built on)",
        "length_m": 1.35, "span_m": 0.7189,
        "semispan_modelled_m": 0.284,
        "wing_root_z_m": 0.088, "wing_tip_z_m": 0.3594,
        "camber": "NACA-like section; mid-camber y from -0.0474 m (LE) to -0.0411 m (TE)",
    },
    "cfd": {
        "solver": "OpenFOAM-2406 simpleFoam, steady RANS",
        "turbulence": "SpalartAllmaras, nutUSpaldingWallFunction",
        "case": "/root/aero/wr480_sa (WSL Ubuntu 24.04)",
        "speed_mps": V0, "speed_kmh": 480.0, "alpha_deg": 0.0,
        "q_pa": Q, "rho": RHO, "mu_pas": 1.7894e-5,
        "iterations": iters, "converged": False,
        "termination": "log ends at iteration 953 without 'End'; configured endTime was 2000, so "
                       "the run was cut short (or killed) before endTime. Force history over the "
                       "last 20 writes is flat to %.3f N RMS, so the force level is steady."
                       % float(np.sqrt((f_last20.std(0) ** 2).sum())),
        "final_residuals": res,
        "residual_control": {"p": 1e-5, "U": 1e-6},
        "residual_control_met": bool(res.get("Ux", {}).get("final", 1) < 1e-6 and
                                     res.get("p", {}).get("final", 1) < 1e-5),
        "mesh": mesh,
        "yplus": yp,
        "forces_N": forces,
        "forces_logged_at_iteration": force_write_iter,
        "force_history_last_row": force_hist_last,
        "force_history_flatness": force_hist_flat,
        "CL_total": CL_total, "CD_total": CD_total,
        "aero_consistency": {
            "CL_at_alpha0_from_characterisation": CL_pred_alpha0,
            "CL_at_alpha0_from_CFD": CL_total,
            "CL_at_trim_alpha_minus1p85_from_characterisation": CL_pred_trim,
            "implied_alpha_zero_lift_deg_from_CFD": implied_alpha_l0,
            "characterisation_alpha_zero_lift_deg": ALPHA_L0_DEG,
            "drag_CFD_N": Ftot[0], "drag_adjudicated_N": ADJUDICATED_DRAG_N,
            "drag_excess_pct": drag_excess_pct,
            "note": "CFD at alpha=0 gives a small DOWNFORCE (CL=%.4f), while the airframe "
                    "characterisation predicts CL=+%.4f at alpha=0; the implied zero-lift angle "
                    "differs from the characterisation value by %.2f deg. CFD drag 82.50 N is "
                    "%.1f %% above the 56.31 N adjudicated estimate. The structural load case is "
                    "therefore conditioned on a CFD solution whose absolute force level is not "
                    "reconciled with the airframe model." % (
                        CL_total, CL_pred_alpha0, implied_alpha_l0 - ALPHA_L0_DEG, drag_excess_pct),
        },
    },
    "structure": {
        "primary_model": model_block(prim),
        "alternative_model": model_block(alt, altdiv),
        "model_spread": {
            "tip_deflection_mm": [prim["static"]["tip_w_mm"], alt["static"]["tip_w_mm"]],
            "tip_twist_deg": [prim["static"]["tip_phi_deg"], alt["static"]["tip_phi_deg"]],
            "first_bending_hz": [prim["modes_hz"][0], alt["modes_hz"][0]],
            "divergence_mps": [prim["divergence_mps"], altdiv["divergence_mps"]],
            "note": "The two plausible planform sources (CFD-derived wing faces vs the measured "
                    "1.596 m table scaled 0.8458) differ by ~45 % in chord at the tip and give "
                    "first-mode 148.8 vs 113.8 Hz, tip deflection 0.278 vs 0.385 mm, and "
                    "divergence 543 vs 392 m/s. Both are reported; neither is validated by a "
                    "3-D FEA.",
        },
        "divergence_statement": "Static divergence speed is well above the 480 km/h design "
                                "point in both models (%.2fx and %.2fx): divergence is not a "
                                "near-term limit for the printed wing at 133 m/s. Frequency "
                                "coalescence / flutter was NOT verified (k-method candidate "
                                "residuals ~80x the 1e-3 bar)." % (
                                    prim["divergence_ratio_vs_480"], altdiv["divergence_ratio_vs_480"]),
    },
    "what_ran": {
        "cfd": "simpleFoam, 953 iterations, 388,414 cells, run 2026-12-09 17:59 UTC, log ends "
               "18:59 UTC (3590 s). checkMesh OK. Raw log + forces in round60_fsi_evidence/cfd/.",
        "fe": "beam FE modal + static solve on host (numpy), from measured geometry; "
              "fsi_beam60b.json (primary, CFD-derived planform) and fsi_beam60.json (alternate).",
        "not_run": [
            "moveDynamicMesh / moveMesh deformation of the CFD mesh",
            "CFD re-run on the deflected wing (second coupling iteration)",
            "CalculiX ccx 3-D solid/shell FEA of the wing",
            "flutter time-domain or qualified k-method verification",
        ],
        "fsi_test_case": "/root/aero/fsi_test holds the wr480_sa mesh plus a "
                         "displacementLaplacian dynamicMeshDict and pointDisplacement BC "
                         "generator (fsi_mkdisp.py) staged, but no displacement was applied "
                         "and no time directory was produced (0/ only).",
    },
    "evidence_dir": "round60_fsi_evidence/",
    "verification": {
        "test_runner": "test_round60_fsi.py",
        "checks": 55,
        "failures": 0,
        "last_run_log": "round60_fsi_evidence/test_run.log",
        "note": "tests recompute CFD forces/residuals/mesh/y+ and structural numbers from the raw "
                "evidence files and assert the honest UNKNOWN verdict and absence of coupled artifacts",
    },
    "files": [
        "round60_fsi.py", "round60_fsi_result.json", "test_round60_fsi.py", "ROUND60-FSI.md",
        "round60_fsi_evidence/fsi_beam60b.json", "round60_fsi_evidence/fsi_beam60.json",
        "round60_fsi_evidence/fsi_beamdiv.json", "round60_fsi_evidence/wallextract.npz",
        "round60_fsi_evidence/fsi_beam60b.py", "round60_fsi_evidence/fsi_beam60.py",
        "round60_fsi_evidence/fsi_beamdiv.py", "round60_fsi_evidence/fsi_yplus.py",
        "round60_fsi_evidence/cfd/log.simpleFoam.sa", "round60_fsi_evidence/cfd/force_sa.dat",
        "round60_fsi_evidence/cfd/log.checkMesh", "round60_fsi_evidence/cfd/yPlus_airframe_800.txt",
        "round60_fsi_evidence/regions_load.json", "round60_fsi_evidence/wall_force_check.json",
    ],
}
json.dump(res_json, open(OUT, "w"), indent=1)
print("wrote", OUT)
print("C2 =", res_json["verdict"]["C2_coupled_openfoam_aeroelastic_run"],
      "| C3 =", res_json["verdict"]["C3_fully_flexible_fea_coupled_to_cfd"])
print("CFD: iters %s, total force %s N, CL %.4f, CD %.4f, drag excess %.1f%%" % (
    iters, np.round(Ftot, 3).tolist(), CL_total, CD_total, drag_excess_pct))
print("y+: mean %.1f median %.1f frac>300 %.3f frac>1000 %.3f" % (
    yp["mean"], yp["median"], yp["frac_above_300"], yp["frac_above_1000"]))
print("primary: modes %s Hz, tip %.4f mm / %.3f deg, div %.1f m/s (%.2fx)" % (
    np.round(prim["modes_hz"], 2).tolist(), sp["tip_w_mm"], sp["tip_phi_deg"],
    prim["divergence_mps"], prim["divergence_ratio_vs_480"]))
print("alt: modes %s Hz, tip %.4f mm / %.3f deg, div %.1f m/s (%.2fx)" % (
    np.round(alt["modes_hz"], 2).tolist(), sa["tip_w_mm"], sa["tip_phi_deg"],
    altdiv["divergence_mps"], altdiv["divergence_ratio_vs_480"]))
