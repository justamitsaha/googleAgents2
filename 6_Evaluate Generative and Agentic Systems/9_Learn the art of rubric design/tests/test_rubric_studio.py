"""Unit tests mapped 1-to-1 to specs/rubric-design-and-linting.md Gherkin scenarios."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from rubric_design_demo import (  # noqa: E402
    _build_clean_operational_rubric,
    _build_intermediate_munged_rubric,
    _build_lesson_bad_rubric,
    run_demo,
)
from rubric_studio import (  # noqa: E402
    RubricDimension,
    RubricSpec,
    ScaleLevel,
    SeverityAwareAgreementAnalyzer,
    lint_rubric,
    quadratic_weighted_kappa,
    run_rubric_iteration_step,
)


class RubricStudioTests(unittest.TestCase):
    """Offline tests covering rubric linting, naive SME ownership, QWK severity, and iteration."""

    def test_scenario_static_linter_flags_anti_patterns(self) -> None:
        bad_codes = {f.code for f in lint_rubric(_build_lesson_bad_rubric())}
        self.assertEqual(
            bad_codes,
            {"binary_scale_too_rigid", "criterion_munging", "missing_concrete_anchors", "vague_subjective_wording"},
        )

        inter_codes = {f.code for f in lint_rubric(_build_intermediate_munged_rubric())}
        self.assertIn("criterion_munging", inter_codes)
        self.assertIn("cross_criterion_duplication", inter_codes)
        self.assertIn("vague_subjective_wording", inter_codes)

    def test_scenario_clean_graduated_rubric_passes_zero_lint(self) -> None:
        clean = _build_clean_operational_rubric()
        self.assertEqual(lint_rubric(clean), [])

    def test_scenario_enforces_sme_ownership_and_naive_annotators(self) -> None:
        crowd_rubric = RubricSpec(
            rubric_id="crowd-draft",
            authors=("crowd-1",),
            created_by_sme_or_pm=False,
            dimensions=(
                RubricDimension(
                    "Conciseness",
                    (
                        ScaleLevel(1, "Poor", "Uses >=4 sentences", anchor_example="Long text"),
                        ScaleLevel(3, "Ok", "Uses 3 sentences", anchor_example="Mid text"),
                        ScaleLevel(5, "Good", "Uses <=2 sentences", anchor_example="Short text"),
                    ),
                ),
            ),
        )
        self.assertIn("delegated_to_non_sme", [f.code for f in lint_rubric(crowd_rubric)])

        clean = _build_clean_operational_rubric()
        analyzer = SeverityAwareAgreementAnalyzer()
        with self.assertRaises(ValueError):
            analyzer.analyze(
                rubric=clean,
                rater_scores={"sme-priya": [5, 3, 1], "naive-bob": [5, 3, 1]},  # sme-priya was author!
            )

    def test_scenario_quadratic_kappa_penalizes_1_vs_5_far_more_than_4_vs_5(self) -> None:
        minor_qwk = quadratic_weighted_kappa([5, 3, 1, 5, 4], [5, 3, 1, 4, 5])
        severe_qwk = quadratic_weighted_kappa([5, 3, 1, 5, 1], [5, 3, 1, 1, 5])
        self.assertGreater(minor_qwk, 0.90)
        self.assertLess(severe_qwk, 0.45)

        diag = SeverityAwareAgreementAnalyzer().analyze(
            rubric=_build_clean_operational_rubric(),
            rater_scores={"naive-harsh": [1, 2, 1, 2], "naive-lenient": [5, 5, 4, 5]},
        )
        self.assertGreater(diag["rater_lenient_harsh_spread"], 2.5)

    def test_scenario_five_step_rubric_iteration_loop(self) -> None:
        clean = _build_clean_operational_rubric()
        round1 = run_rubric_iteration_step(
            rubric=clean,
            rater_scores={"naive-1": [1, 5, 2, 5, 1], "naive-2": [5, 1, 5, 1, 5]},
            min_qwk=0.75,
        )
        self.assertFalse(round1["scale_approved"])
        self.assertEqual(round1["next_step"], "step_5_refine_rubric_and_retest")

        round2 = run_rubric_iteration_step(
            rubric=clean,
            rater_scores={"naive-1": [1, 5, 3, 5, 1], "naive-2": [1, 5, 3, 4, 1]},
            min_qwk=0.75,
        )
        self.assertTrue(round2["scale_approved"])
        self.assertEqual(round2["next_step"], "step_4_scale_up_annotation")

    def test_demo_runs_cleanly(self) -> None:
        summary = run_demo()
        self.assertEqual(summary["clean_rubric_lint_count"], 0)
        self.assertEqual(summary["identical_raw_pct"], (0.6, 0.6))
        self.assertGreater(summary["minor_4_vs_5_qwk"], summary["severe_1_vs_5_qwk"])
        self.assertTrue(summary["scale_approved"])


if __name__ == "__main__":
    unittest.main()
