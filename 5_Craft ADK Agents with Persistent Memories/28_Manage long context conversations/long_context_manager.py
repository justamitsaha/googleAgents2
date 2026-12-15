"""Offline models of ADK ContextFilterPlugin, Token Truncation, and EventsCompactionConfig."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


def estimate_tokens(text: str) -> int:
    """Simple deterministic token estimator (~4 chars per token, minimum 1)."""
    return max(1, (len(text) + 3) // 4)


@dataclass(frozen=True)
class InvocationTurn:
    """One user-model invocation turn stored immutably in session storage."""

    turn_index: int
    user_text: str
    agent_text: str
    timestamp: float
    subgoal_completed: bool = False

    def format_text(self) -> str:
        return f"T{self.turn_index} User: {self.user_text} | Agent: {self.agent_text}"

    def token_count(self) -> int:
        return estimate_tokens(self.format_text())


@dataclass
class PersistedCompactionSummary:
    """Persisted recursive summary + watermark index preventing redundant re-summarization."""

    summary_text: str
    covered_through_idx: int  # 0-based count of turns covered before verbatim tail
    summarizer_calls: int = 0
    total_raw_events_compacted: int = 0


@dataclass
class PersistedSession:
    """Immutable full transcript store + persisted recursive compaction checkpoint."""

    session_id: str
    events: list[InvocationTurn] = field(default_factory=list)
    compacted_summary: PersistedCompactionSummary | None = None
    last_activity_ts: float = 0.0


class ContextFilterPlugin:
    """Mirrors google.adk.plugins.context_filter_plugin.ContextFilterPlugin (non-destructive read)."""

    def __init__(self, *, num_invocations_to_keep: int) -> None:
        if num_invocations_to_keep < 1:
            raise ValueError("num_invocations_to_keep must be >= 1")
        self.num_invocations_to_keep = num_invocations_to_keep

    def filter_events(self, events: list[InvocationTurn]) -> list[InvocationTurn]:
        """Return only the most recent N invocations without modifying session storage."""
        return list(events[-self.num_invocations_to_keep :])


class TokenBudgetTruncator:
    """Walks backward from newest turn to fit within max_tokens."""

    def __init__(self, *, max_tokens: int) -> None:
        if max_tokens < 1:
            raise ValueError("max_tokens must be >= 1")
        self.max_tokens = max_tokens

    def select_turns(self, events: list[InvocationTurn]) -> list[InvocationTurn]:
        """Keep newest turns backward while total tokens remain <= max_tokens."""
        selected: list[InvocationTurn] = []
        used = 0
        for turn in reversed(events):
            t_cost = turn.token_count()
            if used + t_cost > self.max_tokens:
                break
            selected.append(turn)
            used += t_cost
        selected.reverse()
        return selected


@dataclass
class EventsCompactionConfig:
    """Mirrors google.adk.apps.app.EventsCompactionConfig with trigger rules."""

    compaction_interval: int = 5
    overlap_size: int = 1
    idle_timeout_seconds: float | None = 900.0  # e.g. 15 minutes inactivity

    def __post_init__(self) -> None:
        if self.compaction_interval < 1:
            raise ValueError("compaction_interval must be >= 1")
        if self.overlap_size < 0 or self.overlap_size >= self.compaction_interval:
            raise ValueError("overlap_size must satisfy 0 <= overlap_size < compaction_interval")


@dataclass
class _BackgroundCompactionJob:
    session_id: str
    trigger_reason: str
    new_covered_count: int


class App:
    """Mirrors google.adk.apps.App managing long-context plugins and async background compaction."""

    def __init__(
        self,
        *,
        name: str,
        root_agent: str = "assistant",
        plugins: list[ContextFilterPlugin] | None = None,
        events_compaction_config: EventsCompactionConfig | None = None,
    ) -> None:
        self.name = name
        self.root_agent = root_agent
        self.plugins = list(plugins or [])
        self.events_compaction_config = events_compaction_config
        self._pending_jobs: list[tuple[PersistedSession, _BackgroundCompactionJob]] = []

    def append_turn(
        self,
        session: PersistedSession,
        *,
        user_text: str,
        agent_text: str,
        timestamp: float,
        subgoal_completed: bool = False,
    ) -> str | None:
        """Append turn to full storage and schedule background compaction if a trigger fires."""
        turn = InvocationTurn(
            turn_index=len(session.events) + 1,
            user_text=user_text,
            agent_text=agent_text,
            timestamp=timestamp,
            subgoal_completed=subgoal_completed,
        )
        session.events.append(turn)
        session.last_activity_ts = timestamp

        trigger_reason = self._evaluate_trigger(session, subgoal_completed=subgoal_completed)
        if trigger_reason:
            self._schedule_compaction(session, trigger_reason=trigger_reason)
        return trigger_reason

    def check_idle_trigger(self, session: PersistedSession, *, now: float) -> str | None:
        """Trigger time-based compaction in background after idle_timeout_seconds inactivity."""
        cfg = self.events_compaction_config
        if cfg is None or cfg.idle_timeout_seconds is None or not session.events:
            return None
        covered = session.compacted_summary.covered_through_idx if session.compacted_summary else 0
        if len(session.events) - covered <= cfg.overlap_size:
            return None
        if (now - session.last_activity_ts) >= cfg.idle_timeout_seconds:
            self._schedule_compaction(session, trigger_reason="time_idle")
            return "time_idle"
        return None

    def _evaluate_trigger(self, session: PersistedSession, *, subgoal_completed: bool) -> str | None:
        cfg = self.events_compaction_config
        if cfg is None:
            return None
        covered = session.compacted_summary.covered_through_idx if session.compacted_summary else 0
        uncompacted_count = len(session.events) - covered
        if subgoal_completed and uncompacted_count > cfg.overlap_size:
            return "event_subgoal"
        if uncompacted_count >= cfg.compaction_interval:
            return "count_interval"
        return None

    def _schedule_compaction(self, session: PersistedSession, *, trigger_reason: str) -> None:
        cfg = self.events_compaction_config
        assert cfg is not None
        new_covered = max(0, len(session.events) - cfg.overlap_size)
        covered_so_far = session.compacted_summary.covered_through_idx if session.compacted_summary else 0
        if new_covered <= covered_so_far:
            return
        # Deduplicate queued job for same session if already pending
        for s_ref, job in self._pending_jobs:
            if s_ref is session:
                job.new_covered_count = max(job.new_covered_count, new_covered)
                job.trigger_reason = trigger_reason
                return
        self._pending_jobs.append(
            (session, _BackgroundCompactionJob(session.session_id, trigger_reason, new_covered))
        )

    def flush_background_compaction(self) -> int:
        """Execute queued async recursive summarization jobs and persist watermarks."""
        processed = 0
        while self._pending_jobs:
            session, job = self._pending_jobs.pop(0)
            prev = session.compacted_summary
            start_idx = prev.covered_through_idx if prev else 0
            delta_turns = session.events[start_idx : job.new_covered_count]
            if not delta_turns:
                continue

            delta_gists = "; ".join(f"T{t.turn_index}:{t.user_text}" for t in delta_turns)
            if prev and prev.summary_text:
                # Recursive step: fold prior persisted summary + delta turns only (never re-reading 0..start_idx)
                combined_summary = f"{prev.summary_text} | {delta_gists}"
                calls = prev.summarizer_calls + 1
                total_compacted = prev.total_raw_events_compacted + len(delta_turns)
            else:
                combined_summary = f"[Compacted Summary] {delta_gists}"
                calls = 1
                total_compacted = len(delta_turns)

            session.compacted_summary = PersistedCompactionSummary(
                summary_text=combined_summary,
                covered_through_idx=job.new_covered_count,
                summarizer_calls=calls,
                total_raw_events_compacted=total_compacted,
            )
            processed += 1
        return processed

    def build_model_context(
        self,
        session: PersistedSession,
        *,
        latest_user_query: str | None = None,
        token_truncator: TokenBudgetTruncator | None = None,
    ) -> dict[str, Any]:
        """Build final context window payload from summary + active uncompacted/filtered tail."""
        summary_block = session.compacted_summary.summary_text if session.compacted_summary else None
        covered_idx = session.compacted_summary.covered_through_idx if session.compacted_summary else 0

        # Active tail omits events already covered by the persisted watermark
        tail = list(session.events[covered_idx:])
        for plugin in self.plugins:
            if isinstance(plugin, ContextFilterPlugin):
                tail = plugin.filter_events(tail)
        if token_truncator is not None:
            tail = token_truncator.select_turns(tail)

        messages: list[dict[str, str]] = []
        if summary_block:
            messages.append({"role": "system_summary", "text": summary_block})
        for turn in tail:
            messages.append({"role": "turn", "text": turn.format_text()})
        if latest_user_query:
            messages.append({"role": "user", "text": latest_user_query})

        sent_tokens = sum(estimate_tokens(m["text"]) for m in messages)
        raw_tokens = sum(t.token_count() for t in session.events) + (
            estimate_tokens(latest_user_query) if latest_user_query else 0
        )
        return {
            "messages": messages,
            "stored_events_total": len(session.events),
            "tail_events_sent": len(tail),
            "covered_watermark_idx": covered_idx,
            "sent_tokens": sent_tokens,
            "raw_tokens": raw_tokens,
        }
