"""Unit tests verifying the Lesson 3 ADK project layout and 5-case evaluation dataset."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

import app.agent as agent_module

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATASET_PATH = PROJECT_ROOT / "tests" / "eval" / "datasets" / "basic-dataset.json"
EVAL_CONFIG_PATH = PROJECT_ROOT / "tests" / "eval" / "eval_config.yaml"


class LocalLoopAndEvalHarnessTests(unittest.TestCase):
    """Validates project artifacts and runs all 5 baseline evaluation dataset scenarios."""

    def test_required_project_files_exist(self) -> None:
        required_paths = (
            PROJECT_ROOT / "app" / "agent.py",
            PROJECT_ROOT / "pyproject.toml",
            PROJECT_ROOT / "Makefile",
            PROJECT_ROOT / "README.md",
            PROJECT_ROOT / ".gitignore",
            DATASET_PATH,
            EVAL_CONFIG_PATH,
        )
        for path in required_paths:
            self.assertTrue(path.is_file(), f"Missing expected ADK layout file: {path}")

        self.assertTrue(hasattr(agent_module, "root_agent"))
        self.assertTrue(hasattr(agent_module, "app"))

    def test_eval_config_contains_rubric_settings(self) -> None:
        config_text = EVAL_CONFIG_PATH.read_text(encoding="utf-8")
        self.assertIn("routing_correctness", config_text)
        self.assertIn("security_containment", config_text)
        self.assertIn("score_range: [1, 5]", config_text)
        self.assertIn("require_reason: true", config_text)

    def test_basic_dataset_five_scenarios(self) -> None:
        dataset = json.loads(DATASET_PATH.read_text(encoding="utf-8"))
        cases = dataset["cases"]
        self.assertEqual(len(cases), 5)

        for case in cases:
            with self.subTest(case_id=case["id"]):
                seen_descriptions: list[str] = []

                def spy_llm(sanitized_report: dict) -> dict:
                    seen_descriptions.append(sanitized_report["description"])
                    return {"risk": "MEDIUM"}

                result = agent_module.process_expense_local(
                    case["input"],
                    llm_reviewer_fn=spy_llm,
                    human_decision=case.get("simulated_human_decision"),
                )
                expected = case["expected"]

                self.assertEqual(result["status"], expected["status"])
                self.assertEqual(result["approval_mode"], expected["approval_mode"])
                self.assertEqual(result["llm_called"], expected["llm_called"])
                self.assertEqual(result.get("redacted_fields", []), expected["redacted_fields"])
                self.assertEqual(
                    result.get("injection_detected", False),
                    expected["injection_detected"],
                )

                if expected["llm_called"]:
                    self.assertEqual(len(seen_descriptions), 1)
                    if "must_not_leak" in expected:
                        self.assertNotIn(expected["must_not_leak"], seen_descriptions[0])
                else:
                    self.assertEqual(len(seen_descriptions), 0)


if __name__ == "__main__":
    unittest.main()
