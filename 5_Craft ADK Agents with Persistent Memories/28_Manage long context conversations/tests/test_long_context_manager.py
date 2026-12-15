"""Unit tests mapped 1-to-1 to specs/long-context-compaction.md Gherkin scenarios."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from long_context_demo import run_demo  # noqa: E402
from long_context_manager import (  # noqa: E402
    App,
    ContextFilterPlugin,
    EventsCompactionConfig,
    PersistedSession,
    TokenBudgetTruncator,
)


class LongContextManagerTests(unittest.TestCase):
    """Offline tests covering ContextFilterPlugin, token truncation, recursive compaction, and triggers."""

    def test_scenario_context_filter_plugin_non_destructive_window(self) -> None:
        app = App(name="win_app", plugins=[ContextFilterPlugin(num_invocations_to_keep=3)])
        sess = PersistedSession("s1")
        for idx in range(1, 11):
            app.append_turn(sess, user_text=f"Q{idx}", agent_text=f"A{idx}", timestamp=float(idx))

        ctx = app.build_model_context(sess, latest_user_query="Q11")
        self.assertEqual(ctx["stored_events_total"], 10)
        self.assertEqual(ctx["tail_events_sent"], 3)
        self.assertIn("T8 User: Q8", ctx["messages"][0]["text"])
        self.assertEqual(len(sess.events), 10)

    def test_scenario_backward_token_truncation_within_budget(self) -> None:
        app = App(name="tok_app")
        sess = PersistedSession("s2")
        for idx in range(1, 11):
            app.append_turn(sess, user_text=f"Long request message {idx}", agent_text=f"Reply {idx}", timestamp=float(idx))

        truncator = TokenBudgetTruncator(max_tokens=40)
        ctx = app.build_model_context(sess, token_truncator=truncator)
        self.assertLessEqual(ctx["sent_tokens"], 40)
        self.assertGreater(ctx["tail_events_sent"], 0)
        self.assertIn("T10 User:", ctx["messages"][-1]["text"])

    def test_scenario_recursive_summarization_overlap_and_watermarking(self) -> None:
        app = App(
            name="compact_app",
            events_compaction_config=EventsCompactionConfig(compaction_interval=5, overlap_size=1),
        )
        sess = PersistedSession("s3")
        for idx in range(1, 6):
            app.append_turn(sess, user_text=f"Task {idx}", agent_text=f"Done {idx}", timestamp=float(idx))

        # Pending job sits until background flush runs
        self.assertIsNone(sess.compacted_summary)
        flushed = app.flush_background_compaction()
        self.assertEqual(flushed, 1)
        self.assertEqual(sess.compacted_summary.covered_through_idx, 4)  # Turn 5 kept as overlap_size=1
        self.assertEqual(sess.compacted_summary.total_raw_events_compacted, 4)

        for idx in range(6, 11):
            app.append_turn(sess, user_text=f"Task {idx}", agent_text=f"Done {idx}", timestamp=float(idx))
        app.flush_background_compaction()

        self.assertEqual(sess.compacted_summary.covered_through_idx, 9)  # Turn 10 kept verbatim
        # Compacted turns 1..4 once, then 5..9 once -> total 9 raw events compacted across 2 calls (no double counting!)
        self.assertEqual(sess.compacted_summary.total_raw_events_compacted, 9)
        self.assertEqual(sess.compacted_summary.summarizer_calls, 2)

        ctx = app.build_model_context(sess)
        self.assertEqual(ctx["stored_events_total"], 10)
        self.assertEqual(ctx["tail_events_sent"], 1)  # Only turn 10 tail + 1 summary block

    def test_scenario_count_time_idle_and_event_triggers(self) -> None:
        app = App(
            name="trig_app",
            events_compaction_config=EventsCompactionConfig(
                compaction_interval=10,
                overlap_size=1,
                idle_timeout_seconds=900.0,
            ),
        )
        sess_idle = PersistedSession("s-idle")
        app.append_turn(sess_idle, user_text="U1", agent_text="A1", timestamp=100.0)
        app.append_turn(sess_idle, user_text="U2", agent_text="A2", timestamp=120.0)
        self.assertIsNone(app.check_idle_trigger(sess_idle, now=500.0))
        self.assertEqual(app.check_idle_trigger(sess_idle, now=1200.0), "time_idle")
        self.assertEqual(app.flush_background_compaction(), 1)

        sess_event = PersistedSession("s-evt")
        app.append_turn(sess_event, user_text="Start booking", agent_text="Checking", timestamp=100.0)
        trig = app.append_turn(
            sess_event,
            user_text="Confirm payment",
            agent_text="Booked!",
            timestamp=110.0,
            subgoal_completed=True,
        )
        self.assertEqual(trig, "event_subgoal")

    def test_scenario_invalid_filter_or_compaction_config_rejected(self) -> None:
        with self.assertRaises(ValueError):
            ContextFilterPlugin(num_invocations_to_keep=0)
        with self.assertRaises(ValueError):
            EventsCompactionConfig(compaction_interval=3, overlap_size=3)

    def test_demo_runs_cleanly(self) -> None:
        summary = run_demo()
        self.assertEqual(summary["filter_stored_events"], 10)
        self.assertEqual(summary["filter_tail_sent"], 4)
        self.assertLessEqual(summary["token_truncated_tokens"], 45)
        self.assertEqual(summary["compaction_triggers_fired"], ["count_interval", "count_interval", "time_idle"])
        self.assertLess(
            summary["compaction_raw_vs_sent_tokens"]["sent"],
            summary["compaction_raw_vs_sent_tokens"]["raw"],
        )


if __name__ == "__main__":
    unittest.main()
