"""Unit tests mapped to the Gherkin scenarios in specs/setup-and-skills.md."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from verify_setup import (
    REQUIRED_SKILLS,
    check_auth,
    check_skills_dir,
    evaluate_environment,
    parse_semver,
    skills_for_phase,
)


class SetupVerificationTests(unittest.TestCase):
    """Validates Lesson 2 setup diagnostics, auth checks, and phase skill selection."""

    def test_scenario_all_prerequisites_and_skills_present(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            skills_dir = Path(tmp) / "skills"
            skills_dir.mkdir()
            for skill in REQUIRED_SKILLS:
                (skills_dir / skill).mkdir()

            adc_file = Path(tmp) / "adc.json"
            adc_file.write_text("{}", encoding="utf-8")

            skills = check_skills_dir(skills_dir)
            auth = check_auth({}, adc_file)
            prereqs = {
                "python": {"ok": True},
                "uv": {"ok": True},
                "node": {"ok": True},
                "agents_cli": {"ok": True},
            }
            result = evaluate_environment(prereqs, skills, auth)

            self.assertEqual(result["status"], "READY")
            self.assertEqual(result["remediations"], [])
            self.assertEqual(auth["method"], "gcloud_adc")

    def test_scenario_missing_node_or_skills_reports_remediation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            skills_dir = Path(tmp) / "skills"
            skills_dir.mkdir()
            (skills_dir / "google-agents-cli-workflow").mkdir()

            skills = check_skills_dir(skills_dir)
            auth = check_auth({"GOOGLE_API_KEY": "real-api-key"}, Path(tmp) / "missing_adc.json")
            prereqs = {
                "python": {"ok": True},
                "uv": {"ok": True},
                "node": {"ok": False},
                "agents_cli": {"ok": False},
            }
            result = evaluate_environment(prereqs, skills, auth)

            self.assertEqual(result["status"], "INCOMPLETE")
            self.assertEqual(len(skills["missing"]), 6)
            self.assertTrue(auth["ok"])
            self.assertEqual(auth["method"], "api_key")
            joined = " ".join(result["remediations"])
            self.assertIn("Node.js 18+", joined)
            self.assertIn("uvx google-agents-cli==1.18.0 setup", joined)

    def test_scenario_phase_based_skill_mapping(self) -> None:
        self.assertEqual(
            skills_for_phase("code"),
            ("google-agents-cli-workflow", "google-agents-cli-adk-code"),
        )
        self.assertEqual(
            skills_for_phase("eval"),
            ("google-agents-cli-workflow", "google-agents-cli-eval"),
        )
        self.assertEqual(
            skills_for_phase("deploy"),
            ("google-agents-cli-workflow", "google-agents-cli-deploy"),
        )
        with self.assertRaises(ValueError):
            skills_for_phase("unknown")

    def test_semver_parser(self) -> None:
        self.assertEqual(parse_semver("v20.11.1"), (20, 11, 1))
        self.assertEqual(parse_semver("uv 0.5.14"), (0, 5, 14))
        self.assertIsNone(parse_semver("not-a-version"))


if __name__ == "__main__":
    unittest.main()
