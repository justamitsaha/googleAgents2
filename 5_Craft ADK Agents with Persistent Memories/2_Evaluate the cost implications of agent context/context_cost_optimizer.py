"""Cost, latency, and quality modeling for Progressive Disclosure, Compaction, and Contextual Retrieval."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any


def count_tokens(text: str) -> int:
    """Deterministic ~4-char-per-token estimator."""
    if not text:
        return 0
    return max(1, math.ceil(len(text) / 4))


@dataclass(frozen=True)
class PricingModel:
    """Per-million token pricing and per-token latency model."""

    input_usd_per_1m: float = 0.30
    output_usd_per_1m: float = 1.20
    base_latency_ms: float = 180.0
    ms_per_1k_input_tokens: float = 35.0

    def estimate_turn(self, input_tokens: int, output_tokens: int) -> tuple[float, float]:
        cost = (input_tokens * self.input_usd_per_1m + output_tokens * self.output_usd_per_1m) / 1_000_000
        latency = self.base_latency_ms + (input_tokens / 1000.0) * self.ms_per_1k_input_tokens
        return cost, latency


class CompactionStrategy:
    """Shrinks long conversation histories while preserving pinned critical facts."""

    def __init__(self, history_cap_tokens: int = 140, keep_recent_turns: int = 2) -> None:
        self.history_cap_tokens = history_cap_tokens
        self.keep_recent_turns = keep_recent_turns

    def compact(
        self,
        turns: list[str],
        pinned_facts: list[str] | None = None,
    ) -> dict[str, Any]:
        facts = [f for f in (pinned_facts or []) if f]
        facts_block = ("Pinned: " + "; ".join(facts)) if facts else ""

        if not turns:
            return {"text": facts_block, "tokens": count_tokens(facts_block), "was_compacted": False}

        raw_text = "\n".join([facts_block, *turns] if facts_block else turns)
        raw_tokens = count_tokens(raw_text)
        if raw_tokens <= self.history_cap_tokens:
            return {"text": raw_text, "tokens": raw_tokens, "was_compacted": False}

        recent = turns[-self.keep_recent_turns :]
        older_count = max(0, len(turns) - len(recent))
        recap = f"Compacted {older_count} earlier turns." if older_count else ""

        parts = [p for p in (facts_block, recap, *recent) if p]
        compacted = "\n".join(parts)

        # Trim oldest of `recent` if still above cap while keeping pinned facts & latest turn intact.
        while count_tokens(compacted) > self.history_cap_tokens and len(recent) > 1:
            recent = recent[1:]
            parts = [p for p in (facts_block, f"Compacted {len(turns) - len(recent)} earlier turns.", *recent) if p]
            compacted = "\n".join(parts)

        # If a single recent turn itself is oversized, truncate only that turn body.
        if count_tokens(compacted) > self.history_cap_tokens and recent:
            budget_chars = max(40, (self.history_cap_tokens - count_tokens(facts_block) - 12) * 4)
            trimmed_last = recent[-1][:budget_chars] + "..."
            parts = [p for p in (facts_block, f"Compacted {len(turns) - 1} earlier turns.", trimmed_last) if p]
            compacted = "\n".join(parts)

        return {"text": compacted, "tokens": count_tokens(compacted), "was_compacted": True}


@dataclass
class WorkflowStep:
    """One progressive-disclosure stage with step-scoped instructions and data."""

    step_id: str
    instructions: str


class ProgressiveDisclosureEngine:
    """Discloses instructions/data for Step K only after Step K-1 completes."""

    def __init__(self, steps: list[WorkflowStep]) -> None:
        if not steps:
            raise ValueError("At least one WorkflowStep is required.")
        self._steps = steps
        self._current_index = 0

    @property
    def current_step(self) -> WorkflowStep:
        return self._steps[self._current_index]

    def get_active_instructions(self) -> str:
        return self.current_step.instructions

    def advance(self) -> WorkflowStep:
        if self._current_index < len(self._steps) - 1:
            self._current_index += 1
        return self.current_step


class ContextualRetriever:
    """Query-time tool retrieval replacing bulk knowledge preloading."""

    def __init__(self, knowledge_base: dict[str, str]) -> None:
        self._kb = knowledge_base

    def preload_all_text(self) -> str:
        return "\n".join(f"[{k}] {v}" for k, v in self._kb.items())

    def lookup(self, query: str, top_k: int = 1) -> list[str]:
        terms = {t for t in query.lower().split() if len(t) > 2}
        scored: list[tuple[int, str]] = []
        for topic, body in self._kb.items():
            haystack = f"{topic} {body}".lower()
            hits = sum(1 for t in terms if t in haystack)
            if hits > 0:
                scored.append((hits, f"[{topic}] {body}"))
        scored.sort(key=lambda pair: pair[0], reverse=True)
        return [entry for _score, entry in scored[:top_k]]


def simulate_naive_vs_optimized(
    *,
    user_queries: list[str],
    assistant_reply_tokens: int,
    max_context_window: int,
    steps: list[WorkflowStep],
    knowledge_base: dict[str, str],
    pinned_facts: list[str],
    history_cap_tokens: int = 120,
    pricing: PricingModel = PricingModel(),
) -> dict[str, Any]:
    """Compare naive full-log + monolithic prompt vs Progressive Disclosure + Compaction + Retrieval."""
    monolithic_prompt = "\n".join(s.instructions for s in steps)
    retriever = ContextualRetriever(knowledge_base)
    full_kb_text = retriever.preload_all_text()

    # Naive simulation
    naive_history: list[str] = []
    naive_total_input = 0
    naive_cost = 0.0
    naive_latency = 0.0
    naive_overflow_turn: int | None = None

    for idx, query in enumerate(user_queries, 1):
        prompt_text = "\n".join([monolithic_prompt, full_kb_text, *naive_history, query])
        in_tok = count_tokens(prompt_text)
        if in_tok + assistant_reply_tokens > max_context_window and naive_overflow_turn is None:
            naive_overflow_turn = idx
        naive_total_input += in_tok
        turn_cost, turn_lat = pricing.estimate_turn(in_tok, assistant_reply_tokens)
        naive_cost += turn_cost
        naive_latency += turn_lat
        naive_history.append(f"User: {query}")
        naive_history.append(f"Model: {'reply ' * (assistant_reply_tokens // 2)}")

    # Optimized simulation
    pd = ProgressiveDisclosureEngine(steps)
    compactor = CompactionStrategy(history_cap_tokens=history_cap_tokens)
    opt_history: list[str] = []
    opt_total_input = 0
    opt_cost = 0.0
    opt_latency = 0.0
    opt_overflow_turn: int | None = None

    midpoint = max(1, len(user_queries) // 2)
    for idx, query in enumerate(user_queries, 1):
        if idx == midpoint + 1:
            pd.advance()
        active_rules = pd.get_active_instructions()
        retrieved_docs = "\n".join(retriever.lookup(query, top_k=1))
        compacted = compactor.compact(opt_history, pinned_facts=pinned_facts)

        prompt_text = "\n".join(p for p in (active_rules, retrieved_docs, compacted["text"], query) if p)
        in_tok = count_tokens(prompt_text)
        if in_tok + assistant_reply_tokens > max_context_window and opt_overflow_turn is None:
            opt_overflow_turn = idx
        opt_total_input += in_tok
        turn_cost, turn_lat = pricing.estimate_turn(in_tok, assistant_reply_tokens)
        opt_cost += turn_cost
        opt_latency += turn_lat
        opt_history.append(f"User: {query}")
        opt_history.append(f"Model: {'reply ' * (assistant_reply_tokens // 2)}")

    savings_pct = (
        round((1.0 - (opt_total_input / naive_total_input)) * 100.0, 2)
        if naive_total_input
        else 0.0
    )
    return {
        "naive": {
            "total_input_tokens": naive_total_input,
            "total_cost_usd": round(naive_cost, 6),
            "avg_latency_ms": round(naive_latency / len(user_queries), 2),
            "overflow_turn": naive_overflow_turn,
        },
        "optimized": {
            "total_input_tokens": opt_total_input,
            "total_cost_usd": round(opt_cost, 6),
            "avg_latency_ms": round(opt_latency / len(user_queries), 2),
            "overflow_turn": opt_overflow_turn,
        },
        "token_reduction_pct": savings_pct,
    }
