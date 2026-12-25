#!/usr/bin/env python3
"""Acceptance tests for round59_direction_trade.py.

Run: python test_round59_direction_trade.py
Pins the actuator-disk anchors, the geometry/ESC/thermal gates, the ranking rule
and the internal consistency of the written JSON (best direction must be the
ranked #1 and the prose must name it).
"""
import importlib.util
import json
import os
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "round59_direction_trade.py")
JSON = os.path.join(HERE, "round59_direction_trade.json")


def load_module():
    spec = importlib.util.spec_from_file_location("round59_direction_trade", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TestRound59DirectionTrade(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = load_module()
        cls.rc = cls.mod.main()
        with open(JSON, encoding="utf-8") as fh:
            cls.out = json.load(fh)
        cls.rows = {r["key"]: r for r in cls.out["rows"]}
        cls.ranked = cls.out["ranked"]

    # --- anchors -----------------------------------------------------------
    def test_script_exits_zero_and_all_checks_pass(self):
        self.assertEqual(self.rc, 0, "checks failed; see console output")
        for c in self.out["checks"]:
            self.assertTrue(c["ok"], "check failed: %s (%s)" % (c["name"], c["detail"]))

    def test_annulus_and_thrust_anchors(self):
        m = self.mod
        self.assertAlmostEqual(m.annulus_area(2, 87.6), 0.01099, places=5)
        self.assertAlmostEqual(m.annulus_area(2, 130.6), 0.025726, places=5)
        t87, _ = m.thrust_for(m.P_SH, m.annulus_area(2, 87.6), 0.90)
        self.assertAlmostEqual(t87, 81.3, delta=0.1)
        t85, _ = m.thrust_for(m.P_SH, m.annulus_area(2, 85.97), 0.90)
        self.assertAlmostEqual(t85, 81.0, delta=0.1)
        t130, _ = m.thrust_for(m.P_SH, m.annulus_area(2, 130.6), 0.90)
        self.assertAlmostEqual(t130, 87.0, delta=0.1)

    def test_stage_stack_anchors(self):
        m = self.mod
        self.assertAlmostEqual(m.STAGE_STACK_3, 108.70, places=2)
        self.assertAlmostEqual(m.STAGE_STACK_3_GAPS, 126.70, places=2)
        self.assertGreater(m.STAGE_STACK_3, m.DUCT_LEN_CURRENT)

    def test_esc_and_thermal_anchors(self):
        m = self.mod
        nom = m.esc_current(2700.0, m.V_NOM)
        sag = m.esc_current(2700.0, m.V_SAG)
        self.assertAlmostEqual(nom["phase_A"], 66.10, delta=0.05)
        self.assertAlmostEqual(sag["phase_A"], 67.06, delta=0.05)
        self.assertAlmostEqual(m.LOSS_PER_MOTOR, 395.28, delta=0.1)
        self.assertAlmostEqual(m.power_within_esc(60.0, m.V_NOM), 2450.9, delta=1.0)
        self.assertAlmostEqual(m.power_within_esc(60.0, m.V_SAG), 2415.8, delta=1.0)

    # --- geometry fit ------------------------------------------------------
    def test_fuselage_fit_claims(self):
        # compliant fuselage is 171.95 x 139.31 mm (round59_drag_basis.json)
        self.assertFalse(self.rows["2x87.6_shipped"]["geometry"]["fits_current_fuselage"])
        self.assertTrue(self.rows["2x85.97_max_fit_pair"]["geometry"]["fits_current_fuselage"])
        self.assertAlmostEqual(
            self.rows["2x87.6_shipped"]["geometry"]["airframe_delta_mm"], 3.25, delta=0.05)
        self.assertAlmostEqual(
            self.rows["2x85.97_max_fit_pair"]["geometry"]["airframe_delta_mm"], 0.0, delta=1e-9)
        self.assertAlmostEqual(
            self.rows["2x92"]["geometry"]["airframe_delta_mm"], 12.05, delta=0.05)
        self.assertAlmostEqual(
            self.rows["2x130.6_wider"]["geometry"]["airframe_delta_mm"], 89.25, delta=0.05)
        self.assertAlmostEqual(
            self.rows["1x150_taller"]["geometry"]["airframe_delta_mm"], 10.69, delta=0.05)
        self.assertAlmostEqual(
            self.rows["1x170_taller"]["geometry"]["airframe_delta_mm"], 30.69, delta=0.05)
        self.assertAlmostEqual(
            self.rows["2x92_tandem"]["geometry"]["airframe_delta_mm"], 44.69, delta=0.05)
        # max single is height-limited at 139.3 mm, so 1x139.3 fits with no change
        self.assertTrue(self.rows["1x139.3_max_single"]["geometry"]["fits_current_fuselage"])
        # every direction exceeds the 77.3 mm existing exhaust station
        for key, r in self.rows.items():
            self.assertTrue(r["geometry"]["exceeds_existing_exhaust_cap"], key)

    # --- drag basis / eta requirements ------------------------------------
    def test_eta_requirements(self):
        r = self.rows["2x87.6_shipped"]
        self.assertGreater(r["eta_required"]["79.35_scoreboard_1.596m_body"], 1.0)
        self.assertLess(r["eta_required"]["56.31_adjudicated_compliant_occlusion"], 0.9)
        self.assertLess(r["eta_required"]["67.67_compliant_closed_solid"], 0.95)

    def test_all_esc_rows_over_60a(self):
        for key, r in self.rows.items():
            self.assertFalse(r["esc"]["within_60A"], key)
            self.assertGreater(r["esc"]["phase_current_nominal_A"], 60.0, key)

    def test_gates_present_and_failing(self):
        g = self.out["gates"]
        self.assertTrue(g["esc_60A"]["status"].startswith("FAIL"))
        self.assertTrue(g["thermal"]["status"].startswith("FAIL"))
        self.assertTrue(g["stage_stack_vs_duct"]["status"].startswith("FAIL"))
        self.assertAlmostEqual(g["stage_stack_vs_duct"]["stage_stack_3_mm"], 108.70, places=2)
        self.assertAlmostEqual(
            g["stage_stack_vs_duct"]["duct_length_current_mm"], 54.08, places=2)

    # --- ranking + prose consistency --------------------------------------
    def _tier(self, key):
        row = self.rows[key]
        if row["meets_adj_90"] and row["meets_tip_mach_gate"]:
            return 0
        if row["meets_adj_90"]:
            return 1
        return 2

    def test_ranking_rule_matches_scores(self):
        # Primary = meets +20% adjudicated drag AND tip-Mach gate; second = meets
        # thrust only; third = rest.  Within a tier, score is non-increasing.
        tiers = [self._tier(r["key"]) for r in self.ranked]
        self.assertEqual(tiers, sorted(tiers),
                         "ranking must follow the documented tier order")
        for i in range(len(self.ranked) - 1):
            a, b = self.ranked[i], self.ranked[i + 1]
            if self._tier(a["key"]) == self._tier(b["key"]):
                self.assertGreaterEqual(a["score"], b["score"],
                                        "scores must be non-increasing within a tier")

    def test_best_direction_is_ranked_first(self):
        best = self.out["best_direction"]
        self.assertEqual(best["key"], self.ranked[0]["key"])
        row = self.rows[best["key"]]
        self.assertTrue(row["meets_adj_90"])
        self.assertTrue(row["meets_tip_mach_gate"])
        self.assertAlmostEqual(best["thrust_eta090_N"], row["thrust_N"]["0.90"], places=6)
        self.assertAlmostEqual(best["dmax_eta090_N"], row["dmax_N"]["0.90"], places=6)

    def test_tip_mach_gate_excludes_large_disks(self):
        # calibrated to measured 0.796 at 87.6 mm -> 49,209 rpm
        self.assertTrue(self.rows["2x85.97_max_fit_pair"]["meets_tip_mach_gate"])
        self.assertTrue(self.rows["2x87.6_shipped"]["meets_tip_mach_gate"])
        self.assertTrue(self.rows["2x92"]["meets_tip_mach_gate"])
        self.assertFalse(self.rows["2x100"]["meets_tip_mach_gate"])
        self.assertFalse(self.rows["2x130.6_wider"]["meets_tip_mach_gate"])
        self.assertFalse(self.rows["1x120"]["meets_tip_mach_gate"])
        self.assertFalse(self.rows["1x139.3_max_single"]["meets_tip_mach_gate"])
        # measured anchors are reproduced by the model
        self.assertAlmostEqual(
            self.rows["2x87.6_shipped"]["structure"]["tip_mach_at_design_rpm"],
            0.796, delta=0.002)
        self.assertAlmostEqual(
            self.rows["2x100"]["structure"]["tip_mach_at_design_rpm"],
            0.854, delta=0.03)

    def test_tip_mach_measured_anchors_recorded(self):
        anchors = self.out["gates"]["tip_mach"]["measured_anchors"]
        self.assertAlmostEqual(anchors["87.6"], 0.796, places=3)
        self.assertAlmostEqual(anchors["100.0"], 0.854, places=3)
        self.assertAlmostEqual(anchors["120.0"], 0.973, places=3)
        self.assertAlmostEqual(anchors["145.0"], 1.148, places=3)
        self.assertAlmostEqual(self.out["gates"]["tip_mach"]["design_rpm"], 49208.9, delta=1.0)

    def test_best_prose_names_the_best_direction(self):
        best = self.out["best_direction"]
        self.assertIn(best["label"], best["rationale"],
                      "rationale must name the selected direction, not a stale one")
        self.assertIn(best["label"], self.out["needs"][0],
                      "needs[0] must address the selected direction")

    def test_best_fits_without_fuselage_change_if_that_is_the_winner(self):
        best = self.out["best_direction"]
        row = self.rows[best["key"]]
        if row["geometry"]["fits_current_fuselage"]:
            joined = " ".join(self.out["needs"]).lower()
            self.assertIn("no change", joined)
            self.assertIn("171.95", " ".join(self.out["needs"]))
        else:
            self.assertIn("increased", " ".join(self.out["needs"]).lower())

    def test_drag_bases_and_limits_recorded(self):
        self.assertEqual(len(self.out["drag_basis"]), 5)
        self.assertIn("56.31", self.out["drag_basis"]["56.31_adjudicated_compliant_occlusion"]["label"])
        self.assertGreaterEqual(len(self.out["limits"]), 8)
        self.assertTrue(any("79.35" in x or "1.596" in x for x in self.out["limits"]))
        # the adjudicated basis is admissible; the scoreboard is not
        self.assertTrue(self.out["drag_basis"]["56.31_adjudicated_compliant_occlusion"]["admissible"])
        self.assertFalse(self.out["drag_basis"]["79.35_scoreboard_1.596m_body"]["admissible"])

    def test_eta_tables_match_drag_basis_anchor(self):
        # 2 x 85.97 mm at eta 0.90 = 81.8 N in ROUND59-DRAG-BASIS.md; real annulus
        # gives 81.0 N (the doc used the full disk).  The discrepancy is stated.
        m = self.mod
        t_doc_full, _ = m.thrust_for(m.P_SH, m.full_disk_area(2, 85.97), 0.90)
        self.assertAlmostEqual(t_doc_full, 81.8, delta=0.1)
        t_real = self.rows["2x85.97_max_fit_pair"]["thrust_N"]["0.90"]
        self.assertAlmostEqual(t_real, 81.0, delta=0.1)
        self.assertLess(t_real, t_doc_full)


if __name__ == "__main__":
    unittest.main(verbosity=2)
