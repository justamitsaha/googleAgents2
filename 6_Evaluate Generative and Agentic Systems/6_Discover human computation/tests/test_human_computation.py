"""Unit tests mapped 1-to-1 to specs/human-computation-workflow.md Gherkin scenarios."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from human_computation import (  # noqa: E402
    AnnotatorProfile,
    AnnotatorScheduler,
    PostEditSample,
    bootstrap_gold_from_post_edits,
    calibrate_autorater,
    cohens_kappa,
    evaluate_sxs_vs_absolute,
    krippendorffs_alpha,
    raw_percent_agreement,
)
from human_eval_demo import run_demo  # noqa: E402


class HumanComputationTests(unittest.TestCase):
    """Offline tests covering SME routing, SxS vs Absolute, Kappa, Alpha, and calibration."""

    def test_scenario_routing_fatigue_cap_and_post_edit_bootstrapping(self) -> None:
        scheduler = AnnotatorScheduler()
        smes = [AnnotatorProfile("md1", True, "medical"), AnnotatorProfile("md2", True, "medical")]
        crowd = [AnnotatorProfile("c1", False), AnnotatorProfile("c2", False)]

        with self.assertRaises(ValueError):
            scheduler.assign_task(task_id="t1", domain_risk="high", annotators=smes, session_minutes=75)
        with self.assertRaises(PermissionError):
            scheduler.assign_task(task_id="t1", domain_risk="high", annotators=crowd, session_minutes=45)

        valid = scheduler.assign_task(task_id="t1", domain_risk="high", annotators=smes, session_minutes=45)
        self.assertEqual(len(valid.assigned_annotators), 2)

        boot = bootstrap_gold_from_post_edits(
            [
                PostEditSample("q1", "d1", "fixed d1"),
                PostEditSample("q2", "d2", "d2"),
                PostEditSample("q3", "d3", "d3"),
                PostEditSample("q4", "d4", "d4"),
            ]
        )
        self.assertEqual(boot["correction_rate"], 0.25)
        self.assertEqual(len(boot["golden_dataset"]), 4)
        self.assertEqual(boot["golden_dataset"][0]["golden_label"], "fixed d1")

    def test_scenario_absolute_vs_relative_sxs_blindspots(self) -> None:
        both_bad = evaluate_sxs_vs_absolute(score_a=2, score_b=1, min_acceptable_score=4)
        self.assertEqual(both_bad["sxs_winner"], "A")
        self.assertFalse(both_bad["absolute_pass_a"])
        self.assertTrue(both_bad["false_sxs_confidence"])

        tie_res = evaluate_sxs_vs_absolute(score_a=3, score_b=3, min_acceptable_score=4)
        self.assertTrue(tie_res["indeterminate_tie"])

    def test_scenario_skewed_prevalence_exposes_kappa_vs_percent_agreement(self) -> None:
        a = ["pass"] * 18 + ["fail", "pass"]
        b = ["pass"] * 18 + ["pass", "fail"]
        pct = raw_percent_agreement(a, b)
        kap = cohens_kappa(a, b)
        self.assertEqual(pct, 0.90)
        self.assertLess(kap, 0.0)  # Negative Kappa when failing items disagree despite 90% raw agreement!

    def test_scenario_krippendorffs_alpha_multi_rater_missing_data(self) -> None:
        noisy_matrix = [
            [1, 5, 2, None],
            [5, 1, 4, 2],
            [2, 5, None, 1],
        ]
        aligned_matrix = [
            [5, 5, 4, None],
            [1, 1, 1, 2],
            [3, 3, None, 3],
        ]
        self.assertLess(krippendorffs_alpha(noisy_matrix, metric="interval"), 0.67)
        self.assertGreaterEqual(krippendorffs_alpha(aligned_matrix, metric="interval"), 0.80)

    def test_scenario_autorater_calibration_against_human_consensus(self) -> None:
        human = ["pass", "fail", "pass", "pass", "fail", "fail", "pass", "fail"]
        unaligned = ["pass", "pass", "pass", "fail", "pass", "fail", "pass", "pass"]
        aligned = ["pass", "fail", "pass", "pass", "fail", "fail", "pass", "pass"]

        bad = calibrate_autorater(human_consensus=human, autorater_predictions=unaligned, min_kappa=0.70)
        good = calibrate_autorater(human_consensus=human, autorater_predictions=aligned, min_kappa=0.70)
        self.assertFalse(bad["calibrated"])
        self.assertTrue(good["calibrated"])

    def test_demo_runs_cleanly(self) -> None:
        summary = run_demo()
        self.assertEqual(summary["post_edit_correction_rate"], 0.5)
        self.assertTrue(summary["sxs_false_confidence_on_poor_pair"])
        self.assertEqual(summary["skewed_raw_percent"], 0.90)
        self.assertLess(summary["skewed_cohens_kappa"], 0.0)
        self.assertGreater(summary["krippendorff_alpha_aligned"], 0.80)
        self.assertFalse(summary["weak_autorater"]["calibrated"])
        self.assertTrue(summary["strong_autorater"]["calibrated"])


if __name__ == "__main__":
    unittest.main()
