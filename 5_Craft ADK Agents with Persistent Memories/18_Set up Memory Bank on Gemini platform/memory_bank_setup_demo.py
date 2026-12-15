"""Offline demo loading configs/memory_bank_config.json, verifying IAM, revisions, and TTL."""

from __future__ import annotations

import json
from pathlib import Path

from memory_bank_setup import (
    PERM_GENERATE,
    PERM_RETRIEVE,
    ServiceIdentity,
    VertexAiClient,
)


def run_demo() -> dict[str, object]:
    """Create Memory Bank from config, test IAM, run ADD/UPDATE/DELETE, and verify TTL."""
    cfg_path = Path(__file__).resolve().parent / "configs" / "memory_bank_config.json"
    memory_bank_config = json.loads(cfg_path.read_text(encoding="utf-8"))

    client = VertexAiClient(project="cymbal-prod", location="us-central1")
    memory_bank = client.agent_engines.create(
        config={"context_spec": {"memory_bank_config": memory_bank_config}}
    )

    unauth_sa = ServiceIdentity(principal="custom-sa@cymbal.iam", permissions=frozenset())
    try:
        memory_bank.generate_memories(identity=unauth_sa, user_id="u1", utterance="I prefer a window seat")
        unauth_blocked = False
    except PermissionError:
        unauth_blocked = True

    authorized_sa = ServiceIdentity(
        principal="custom-sa@cymbal.iam",
        permissions=frozenset({PERM_GENERATE, PERM_RETRIEVE}),
    )

    add_res = memory_bank.generate_memories(
        identity=authorized_sa, user_id="u1", utterance="I prefer a window seat", now=1000.0
    )
    upd_res = memory_bank.generate_memories(
        identity=authorized_sa, user_id="u1", utterance="Actually prefer aisle seat", now=1100.0
    )
    active_before_ttl = memory_bank.retrieve_memories(identity=authorized_sa, user_id="u1", query="seat", now=1200.0)
    del_res = memory_bank.generate_memories(
        identity=authorized_sa, user_id="u1", utterance="Please forget my seat preference", now=1300.0
    )
    active_after_delete = memory_bank.retrieve_memories(identity=authorized_sa, user_id="u1", query="seat", now=1350.0)

    # Non-deleted memory tested against 365-day TTL expiration
    memory_bank.generate_memories(identity=authorized_sa, user_id="u1", utterance="My name is Maya", now=1000.0)
    after_ttl = memory_bank.retrieve_memories(
        identity=authorized_sa,
        user_id="u1",
        query="Maya",
        now=1000.0 + (365 * 24 * 60 * 60) + 1.0,
    )

    return {
        "resource_name": memory_bank.api_resource.name,
        "memory_bank_id": memory_bank.memory_bank_id,
        "generation_model": memory_bank.config.generation_model,
        "embedding_model": memory_bank.config.embedding_model,
        "unauth_sa_blocked": unauth_blocked,
        "consolidation_ops": [add_res[0]["operation"], upd_res[0]["operation"], del_res[0]["operation"]],
        "active_before_ttl": active_before_ttl,
        "active_after_delete": active_after_delete,
        "active_after_ttl_expiry": after_ttl,
    }


if __name__ == "__main__":
    print(json.dumps(run_demo(), indent=2))
