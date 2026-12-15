"""Unit tests mapped 1-to-1 to specs/memory-bank-setup.md Gherkin scenarios."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from memory_bank_setup import (  # noqa: E402
    PERM_GENERATE,
    PERM_RETRIEVE,
    ServiceIdentity,
    VertexAiClient,
)
from memory_bank_setup_demo import run_demo  # noqa: E402


class MemoryBankSetupTests(unittest.TestCase):
    """Offline tests covering Memory Bank setup, IAM, customization topics, revisions, and TTL."""

    def _load_default_config(self) -> dict[str, object]:
        return json.loads((ROOT / "configs" / "memory_bank_config.json").read_text(encoding="utf-8"))

    def test_scenario_create_memory_bank_and_extract_id(self) -> None:
        client = VertexAiClient(project="proj-demo", location="us-central1")
        mb = client.agent_engines.create(
            config={"context_spec": {"memory_bank_config": self._load_default_config()}}
        )
        self.assertTrue(mb.api_resource.name.startswith("projects/proj-demo/locations/us-central1/reasoningEngines/"))
        self.assertEqual(mb.memory_bank_id, mb.api_resource.name.split("/")[-1])
        self.assertIn("gemini-2.5-flash", mb.config.generation_model)
        self.assertIn("text-embedding-005", mb.config.embedding_model)

    def test_scenario_iam_enforced_for_custom_sa_vs_default_runtime(self) -> None:
        client = VertexAiClient(project="proj-demo", location="us-central1")
        mb = client.agent_engines.create(config={})

        no_perms = ServiceIdentity(principal="custom@sa")
        with self.assertRaises(PermissionError) as gen_err:
            mb.generate_memories(identity=no_perms, user_id="u1", utterance="I prefer a window seat")
        self.assertIn(PERM_GENERATE, str(gen_err.exception))

        with self.assertRaises(PermissionError) as ret_err:
            mb.retrieve_memories(identity=no_perms, user_id="u1")
        self.assertIn(PERM_RETRIEVE, str(ret_err.exception))

        default_agent = ServiceIdentity(principal="service-agent@runtime", is_default_runtime_agent=True)
        res = mb.generate_memories(identity=default_agent, user_id="u1", utterance="I prefer a window seat")
        self.assertEqual(len(res), 1)
        self.assertEqual(len(mb.retrieve_memories(identity=default_agent, user_id="u1")), 1)

    def test_scenario_topic_filtering_and_third_person_perspective(self) -> None:
        client = VertexAiClient(project="proj-demo", location="us-central1")
        custom_cfg = {
            "customization_configs": [
                {
                    "memory_topics": [
                        {"managed_memory_topic": "USER_PREFERENCES"},
                        {"custom_memory_topic": "project_stack"},
                    ],
                    "generate_memories_examples": [
                        {"conversation": "project_stack: ADK", "extracted_memory": "User uses ADK"}
                    ],
                    "enable_third_person_memories": True,
                }
            ]
        }
        mb = client.agent_engines.create(config={"context_spec": {"memory_bank_config": custom_cfg}})
        sa = ServiceIdentity(principal="default", is_default_runtime_agent=True)

        self.assertEqual(mb.generate_memories(identity=sa, user_id="u1", utterance="Nice weather today!"), [])
        self.assertEqual(mb.generate_memories(identity=sa, user_id="u1", utterance="My name is Maya"), [])

        mb.generate_memories(identity=sa, user_id="u1", utterance="I prefer a window seat")
        mb.generate_memories(identity=sa, user_id="u1", utterance="project_stack: ADK + Python")
        memories = mb.retrieve_memories(identity=sa, user_id="u1")
        contents = [m["content"] for m in memories]
        self.assertTrue(any(c.startswith("User ") and "window seat" in c for c in contents))
        self.assertTrue(any("ADK + Python" in c for c in contents))

    def test_scenario_consolidation_add_update_delete_and_revisions(self) -> None:
        client = VertexAiClient(project="proj-demo", location="us-central1")
        cfg = {
            "customization_configs": [
                {
                    "consolidation_config": {"revisions_per_candidate_count": 2},
                }
            ],
            "disable_memory_revisions": False,
        }
        mb = client.agent_engines.create(config={"context_spec": {"memory_bank_config": cfg}})
        sa = ServiceIdentity(principal="default", is_default_runtime_agent=True)

        op1 = mb.generate_memories(identity=sa, user_id="u1", utterance="I prefer window seat")[0]
        op2 = mb.generate_memories(identity=sa, user_id="u1", utterance="I prefer aisle seat")[0]
        self.assertEqual(op1["operation"], "ADD")
        self.assertEqual(op2["operation"], "UPDATE")
        self.assertEqual(op2["compared_revisions"], 1)
        self.assertEqual(op2["revision_count"], 2)

        op3 = mb.generate_memories(identity=sa, user_id="u1", utterance="Forget my seat preference")[0]
        self.assertEqual(op3["operation"], "DELETE")
        self.assertEqual(mb.retrieve_memories(identity=sa, user_id="u1", query="seat"), [])

    def test_scenario_ttl_expiration_vs_permanent_default(self) -> None:
        client = VertexAiClient(project="proj-demo", location="us-central1")
        sa = ServiceIdentity(principal="default", is_default_runtime_agent=True)

        mb_ttl = client.agent_engines.create(
            config={"context_spec": {"memory_bank_config": {"ttl_config": {"memory_revision_default_ttl": "3600s"}}}}
        )
        mb_no_ttl = client.agent_engines.create(config={"context_spec": {"memory_bank_config": {}}})

        mb_ttl.generate_memories(identity=sa, user_id="u1", utterance="I prefer a window seat", now=1000.0)
        mb_no_ttl.generate_memories(identity=sa, user_id="u1", utterance="I prefer a window seat", now=1000.0)

        self.assertEqual(len(mb_ttl.retrieve_memories(identity=sa, user_id="u1", now=2000.0)), 1)
        self.assertEqual(mb_ttl.retrieve_memories(identity=sa, user_id="u1", now=5000.0), [])
        self.assertEqual(len(mb_no_ttl.retrieve_memories(identity=sa, user_id="u1", now=5000.0)), 1)

    def test_demo_runs_cleanly(self) -> None:
        summary = run_demo()
        self.assertTrue(summary["unauth_sa_blocked"])
        self.assertEqual(summary["consolidation_ops"], ["ADD", "UPDATE", "DELETE"])
        self.assertEqual(summary["active_after_delete"], [])
        self.assertEqual(summary["active_after_ttl_expiry"], [])


if __name__ == "__main__":
    unittest.main()
