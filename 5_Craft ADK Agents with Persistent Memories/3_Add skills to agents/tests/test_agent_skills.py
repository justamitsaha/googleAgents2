"""Unit tests mapped to specs/agent-skills-toolset.md."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from skill_factory_demo import (
    build_inline_seo_skill,
    build_meta_skill_creator,
    run_skills_demo,
    synthesize_skill_with_factory,
)
from skill_toolset_engine import (
    AgentPlatformClient,
    SkillToolset,
    load_skill_from_dir,
    validate_skill_spec,
)

BASE_DIR = Path(__file__).resolve().parent.parent


class AgentSkillsTests(unittest.TestCase):
    """Validates L1/L2/L3 progressive disclosure, all 4 skill patterns, spec rules, and Registry."""

    def test_scenario_progressive_disclosure_reduces_baseline_tokens(self) -> None:
        toolset = SkillToolset(
            skills=[
                build_inline_seo_skill(),
                load_skill_from_dir(BASE_DIR / "skills" / "blog-writer"),
                build_meta_skill_creator(),
            ]
        )
        l1 = toolset.list_skills()
        self.assertEqual(len(l1), 3)
        self.assertTrue(all(set(entry.keys()) == {"name", "description"} for entry in l1))

        savings = toolset.measure_baseline_savings()
        self.assertLess(savings["l1_tokens"], savings["monolithic_tokens"])
        self.assertGreater(savings["reduction_pct"], 50.0)

        self.assertIn("references/style-guide.md", toolset.load_skill("blog-writer"))
        self.assertIn("engineer-to-engineer", toolset.load_skill_resource("blog-writer", "references/style-guide.md"))

    def test_scenario_file_based_and_external_skills_load_identically(self) -> None:
        local_skill = load_skill_from_dir(BASE_DIR / "skills" / "blog-writer")
        self.assertEqual(local_skill.frontmatter.name, "blog-writer")
        self.assertIn("style-guide.md", local_skill.resources.references)

        with tempfile.TemporaryDirectory() as tmp:
            ext_dir = Path(tmp) / "content-research-writer"
            ext_dir.mkdir()
            (ext_dir / "SKILL.md").write_text(
                "---\nname: content-research-writer\ndescription: Researches citations and drafts outlines.\n---\n1. Gather primary sources.\n",
                encoding="utf-8",
            )
            ext_skill = load_skill_from_dir(ext_dir)
            self.assertEqual(ext_skill.frontmatter.name, "content-research-writer")

    def test_scenario_meta_skill_factory_generates_reloadable_skill(self) -> None:
        toolset = SkillToolset(skills=[build_meta_skill_creator()])
        generated_md = synthesize_skill_with_factory(
            toolset,
            skill_name="blog-intro-writer",
            description="Writes technical blog introductions.",
            steps=["Hook with problem", "State relevance", "Keep under 100 words"],
        )

        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "blog-intro-writer"
            target.mkdir()
            (target / "SKILL.md").write_text(generated_md, encoding="utf-8")
            reloaded = load_skill_from_dir(target)
            self.assertEqual(reloaded.frontmatter.name, "blog-intro-writer")
            self.assertIn("Hook with problem", reloaded.instructions)

    def test_scenario_validator_rejects_non_compliant_skills(self) -> None:
        with self.assertRaises(ValueError):
            validate_skill_spec("---\nname: Not_Kebab_Case\ndescription: ok\n---\nBody")

        with self.assertRaises(ValueError):
            validate_skill_spec(f"---\nname: valid-name\ndescription: {'x' * 1025}\n---\nBody")

        long_body = "\n".join(f"line {i}" for i in range(505))
        with self.assertRaises(ValueError):
            validate_skill_spec(f"---\nname: valid-name\ndescription: ok\n---\n{long_body}")

    def test_scenario_skill_registry_revisions_and_semantic_retrieve(self) -> None:
        client = AgentPlatformClient(project="cymbal-prod", location="us-central1")
        v1 = client.skills.create(
            skill_id="blog-writer",
            display_name="Blog Writer v1",
            description="Writes technical blog posts",
            config={"local_path": str(BASE_DIR / "skills" / "blog-writer")},
        )
        v2 = client.skills.create(
            skill_id="blog-writer",
            display_name="Blog Writer v2",
            description="Writes technical blog posts with code examples",
            config={"local_path": str(BASE_DIR / "skills" / "blog-writer")},
        )
        self.assertEqual(v1.name, v2.name)
        revs = client.skills.get_revisions("blog-writer")
        self.assertEqual(len(revs), 2)
        self.assertEqual(revs[0].description, "Writes technical blog posts")
        self.assertEqual(revs[1].description, "Writes technical blog posts with code examples")

        hits = client.skills.retrieve(query="technical blog code examples", config={"top_k": 1})
        self.assertEqual(len(hits.retrieved_skills), 1)
        self.assertIn("blog-writer", hits.retrieved_skills[0].skill_name)

    def test_demo_runs_cleanly(self) -> None:
        out = run_skills_demo()
        self.assertTrue(out["generated_skill_valid"])
        self.assertEqual(out["l1_menu_names"], ["seo-checklist", "blog-writer", "skill-creator"])


if __name__ == "__main__":
    unittest.main()
