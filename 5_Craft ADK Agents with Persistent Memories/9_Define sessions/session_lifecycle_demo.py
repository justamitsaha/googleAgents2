"""Offline demo showing Events + State, Gemini contents replay, and stateless persistence."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from session_model import (
    InMemorySessionStore,
    JsonFileSessionStore,
    MockGeminiClient,
    StatelessAgentRunner,
)


def run_demo() -> dict[str, object]:
    """Demonstrate isolated sessions, cart working memory, and cross-worker persistence."""
    # 1. Persistent store surviving worker restarts
    with tempfile.TemporaryDirectory() as tmp:
        store_path = Path(tmp) / "sessions.json"
        persistent_store_w1 = JsonFileSessionStore(store_path)
        persistent_store_w1.create_session(user_id="user-1", session_id="sess-france")
        persistent_store_w1.create_session(user_id="user-1", session_id="sess-shop")

        client = MockGeminiClient()
        worker1 = StatelessAgentRunner(persistent_store_w1, client=client)
        turn1 = worker1.run_turn("sess-france", "What is the capital of France?")

        # Worker 1 stops; brand-new worker 2 hydrates from persistent store
        persistent_store_w2 = JsonFileSessionStore(store_path)
        worker2 = StatelessAgentRunner(persistent_store_w2, client=client)
        turn2 = worker2.run_turn("sess-france", "And its population?")

        # Isolated shopping session under same user mutates cart state + logs tool events
        cart_turn = worker2.run_turn("sess-shop", "add espresso-beans")

        # 2. Dev InMemorySessionStore loses state if a fresh instance is initialized
        dev_a = InMemorySessionStore()
        dev_a.create_session("user-1", "dev-1")
        dev_b = InMemorySessionStore()
        try:
            dev_b.load_session("dev-1")
            in_memory_survived_restart = True
        except KeyError:
            in_memory_survived_restart = False

        return {
            "turn1_sent_contents": turn1["sent_contents_count"],
            "turn2_sent_contents": turn2["sent_contents_count"],
            "turn2_reply": turn2["reply"],
            "cart_session_state": cart_turn["state"],
            "cart_session_event_count": cart_turn["total_events"],
            "france_session_state": persistent_store_w2.load_session("sess-france").state,
            "in_memory_survived_restart": in_memory_survived_restart,
        }


if __name__ == "__main__":
    print(json.dumps(run_demo(), indent=2))
