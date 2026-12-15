"""Demonstrates all 4 Skill patterns (Inline, File, External, Meta Skill Factory) + Registry."""

from __future__ import annotations

import json
from pathlib import Path

from skill_toolset_engine import (
    AgentPlatformClient,
    SkillToolset,
    load_skill_from_dir,
    models,
    validate_skill_spec,
)

BASE_DIR = Path(__file__).resolve().parent


def build_inline_seo_skill() -> models.Skill:
    """Pattern 1: Inline Skill."""
    return models.Skill(
        frontmatter=models.Frontmatter(
            name="seo-checklist",
            description="SEO optimization checklist for blog posts covering title tags, meta descriptions, and headings.",
        ),
        instructions=(
            "Check each item:\n"
            "1. Title: 50-60 chars with primary keyword near start.\n"
            "2. Meta description: 150-160 chars with CTA.\n"
            "3. Headings: H2/H3 hierarchy with keywords.\n"
        ),
    )


def build_meta_skill_creator() -> models.Skill:
    """Pattern 4: Meta Skill (The Skill Factory) embedding L3 spec & example references."""
    return models.Skill(
        frontmatter=models.Frontmatter(
            name="skill-creator",
            description=(
                "Creates new ADK-compatible skill definitions from requirements following "
                "the agentskills.io specification."
            ),
        ),
        instructions=(
            "Read `references/skill-spec.md` and `references/example-skill.md` via load_skill_resource.\n"
            "Generate a kebab-case SKILL.md (<500 lines, name<=64, description<1024)."
        ),
        resources=models.Resources(
            references={
                "skill-spec.md": (
                    "# Agent Skills Specification (agentskills.io)\n"
                    "- Required frontmatter: name (kebab-case, <=64 chars), description (<1024 chars)\n"
                    "- Keep SKILL.md under 500 lines; offload guides to references/\n"
                ),
                "example-skill.md": (
                    "---\nname: code-review\ndescription: Reviews Python PRs for clarity and bugs.\n---\n"
                    "1. Check correctness\n2. Check edge cases\n"
                ),
            }
        ),
    )


def synthesize_skill_with_factory(toolset: SkillToolset, skill_name: str, description: str, steps: list[str]) -> str:
    """Simulate agent activating `skill-creator` (L2) -> reading `skill-spec.md` (L3) -> generating SKILL.md."""
    _l2_instructions = toolset.load_skill("skill-creator")
    _l3_spec = toolset.load_skill_resource("skill-creator", "references/skill-spec.md")
    _l3_example = toolset.load_skill_resource("skill-creator", "references/example-skill.md")

    body_lines = "\n".join(f"{idx}. {step}" for idx, step in enumerate(steps, 1))
    generated_md = (
        "---\n"
        f"name: {skill_name}\n"
        f"description: {description}\n"
        "---\n\n"
        f"Follow these steps:\n{body_lines}\n"
    )
    validate_skill_spec(generated_md)
    return generated_md


def run_skills_demo() -> dict[str, object]:
    seo_skill = build_inline_seo_skill()
    blog_writer_skill = load_skill_from_dir(BASE_DIR / "skills" / "blog-writer")
    skill_creator = build_meta_skill_creator()

    toolset = SkillToolset(skills=[seo_skill, blog_writer_skill, skill_creator])

    l1_menu = toolset.list_skills()
    l2_blog = toolset.load_skill("blog-writer")
    l3_style = toolset.load_skill_resource("blog-writer", "references/style-guide.md")

    generated_intro_md = synthesize_skill_with_factory(
        toolset,
        skill_name="blog-intro-writer",
        description="Writes compelling technical blog introductions with a problem hook and preview.",
        steps=[
            "Open with a specific problem the reader recognizes.",
            "State why it matters now.",
            "Preview coverage in one sentence under 100 words.",
        ],
    )

    client = AgentPlatformClient(project="cymbal-prod", location="us-central1")
    published = client.skills.create(
        skill_id="blog-writer",
        display_name="Technical Blog Writer",
        description="Writes structured technical blog posts using company style guide.",
        config={"local_path": str(BASE_DIR / "skills" / "blog-writer")},
    )
    search_hits = client.skills.retrieve(query="technical blog style guide", config={"top_k": 1})

    return {
        "l1_menu_names": [item["name"] for item in l1_menu],
        "l2_loaded_chars": len(l2_blog),
        "l3_loaded_chars": len(l3_style),
        "savings": toolset.measure_baseline_savings(),
        "generated_skill_valid": True,
        "generated_skill_preview": generated_intro_md.splitlines()[:4],
        "registry_skill_name": published.name,
        "registry_retrieve_top1": search_hits.retrieved_skills[0].skill_name,
    }


if __name__ == "__main__":
    print(json.dumps(run_skills_demo(), indent=2))
