"""Offline model of placing retrieved memories at inference: System Prompt, Dialogue History, Hybrid."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any


_TOKEN_RE = re.compile(r"[a-z0-9]+")


def _tokens(text: str) -> set[str]:
    return set(_TOKEN_RE.findall(text.lower()))


@dataclass(frozen=True)
class MemoryEntry:
    """Retrieved memory ready for inference context placement."""

    fact: str
    stability: str = "stable"  # stable | transient | procedural
    perspective: str = "first_person"  # first_person | third_person
    media_part: dict[str, Any] | None = None
    always_include: bool = False


@dataclass
class InferencePrompt:
    """Final context payload handed to an LLM call."""

    system_instruction: str
    contents: list[dict[str, Any]]
    system_locked: bool = True
    warnings: list[str] = field(default_factory=list)


def render_system_memories_block(
    base_instruction: str,
    memories: list[MemoryEntry],
    *,
    user_query: str = "",
    suppress_unrelated_overinfluence: bool = False,
) -> tuple[str, list[str]]:
    """Render <MEMORIES> into system instructions, validating text-only constraint."""
    warnings: list[str] = []
    q_tokens = _tokens(user_query) if user_query else set()
    kept_lines: list[str] = []

    for mem in memories:
        if mem.media_part is not None:
            raise ValueError(
                "System instructions only accept text; multimodal memories must use conversation history"
            )
        if suppress_unrelated_overinfluence and q_tokens and not mem.always_include:
            if not (q_tokens & _tokens(mem.fact)):
                warnings.append(f"Suppressed over-influence candidate: '{mem.fact}'")
                continue
        kept_lines.append(f"* {mem.fact}")

    if not kept_lines:
        return base_instruction, warnings

    block = "\n".join(kept_lines)
    rendered = (
        f"{base_instruction.rstrip()}\n"
        f"<MEMORIES>\n"
        f"Here is some information about the user:\n"
        f"{block}\n"
        f"</MEMORIES>"
    )
    return rendered, warnings


def inject_memories_into_history(
    dialogue_history: list[dict[str, Any]],
    latest_user_message: dict[str, Any],
    memories: list[MemoryEntry],
    *,
    position: str = "before_latest_turn",  # before_history | before_latest_turn
) -> tuple[list[dict[str, Any]], list[str]]:
    """Inject transient/multimodal memories into conversation contents with framing + checks."""
    if position not in ("before_history", "before_latest_turn"):
        raise ValueError(f"Unsupported injection position: {position}")

    warnings: list[str] = []
    if not memories:
        return [*dialogue_history, latest_user_message], warnings

    injected_parts: list[dict[str, Any]] = [
        {"text": "[MEMORY CONTEXT — background reference, not spoken dialogue]"}
    ]
    for mem in memories:
        if mem.perspective != "first_person":
            warnings.append(
                f"Perspective mismatch ({mem.perspective}): rewrite user memories to first-person to avoid dialogue confusion"
            )
        injected_parts.append({"text": f"- {mem.fact}"})
        if mem.media_part is not None:
            injected_parts.append(dict(mem.media_part))

    memory_turn = {"role": "user", "parts": injected_parts, "source": "memory_injection"}
    if position == "before_history":
        return [memory_turn, *dialogue_history, latest_user_message], warnings
    return [*dialogue_history, memory_turn, latest_user_message], warnings


class LoadMemoryTool:
    """Reactive memory-as-a-tool appending results into conversation history post-system-lock."""

    def __init__(self, backed_memories: list[MemoryEntry]) -> None:
        self._store = list(backed_memories)

    def __call__(self, query: str, prompt: InferencePrompt) -> list[str]:
        """Search memories and append tool response directly into prompt.contents (not system_instruction)."""
        if not prompt.system_locked:
            raise RuntimeError("System instruction must be finalized before reactive tool execution")
        q_toks = _tokens(query)
        matched = [m for m in self._store if not q_toks or (q_toks & _tokens(m.fact))]
        facts = [m.fact for m in matched]

        parts: list[dict[str, Any]] = [{"function_response": {"name": "load_memory", "memories": facts}}]
        for mem in matched:
            if mem.media_part is not None:
                parts.append(dict(mem.media_part))
        prompt.contents.append({"role": "user", "parts": parts, "source": "load_memory_tool"})
        return facts


class HybridContextAssembler:
    """Places stable/procedural text in system instructions and transient/media in dialogue history."""

    def assemble(
        self,
        *,
        base_system_instruction: str,
        memories: list[MemoryEntry],
        dialogue_history: list[dict[str, Any]],
        latest_user_prompt: str,
        history_position: str = "before_latest_turn",
        suppress_unrelated_overinfluence: bool = True,
    ) -> InferencePrompt:
        system_candidates: list[MemoryEntry] = []
        history_candidates: list[MemoryEntry] = []

        for mem in memories:
            # Multimodal or transient episodic memories belong in dialogue history
            if mem.media_part is not None or mem.stability == "transient":
                history_candidates.append(mem)
            else:
                system_candidates.append(mem)

        sys_text, sys_warnings = render_system_memories_block(
            base_system_instruction,
            system_candidates,
            user_query=latest_user_prompt,
            suppress_unrelated_overinfluence=suppress_unrelated_overinfluence,
        )
        latest_msg = {"role": "user", "parts": [{"text": latest_user_prompt}]}
        contents, hist_warnings = inject_memories_into_history(
            dialogue_history,
            latest_msg,
            history_candidates,
            position=history_position,
        )
        return InferencePrompt(
            system_instruction=sys_text,
            contents=contents,
            system_locked=True,
            warnings=[*sys_warnings, *hist_warnings],
        )


class ProceduralAdaptableAgent:
    """Demonstrates fast online procedural prompt adaptation vs offline RLHF fine-tuning."""

    def __init__(self) -> None:
        self.model_weights_version = "base-weights-v1.0"  # Never mutates without fine-tuning
        self.procedural_memories: list[MemoryEntry] = []
        self._assembler = HybridContextAssembler()

    def learn_playbook(self, rule_text: str) -> None:
        """Record a procedural playbook injected on the very next turn."""
        self.procedural_memories.append(
            MemoryEntry(fact=rule_text, stability="procedural", always_include=True)
        )

    def infer(self, query: str) -> dict[str, Any]:
        """Respond using current in-context procedural playbooks without weight updates."""
        prompt = self._assembler.assemble(
            base_system_instruction="Respond concisely.",
            memories=self.procedural_memories,
            dialogue_history=[],
            latest_user_prompt=query,
        )
        has_json_rule = "json" in prompt.system_instruction.lower()
        answer = '{"status": "ok"}' if has_json_rule else "status is ok"
        return {
            "answer": answer,
            "is_json_compliant": has_json_rule,
            "model_weights_version": self.model_weights_version,
            "system_instruction": prompt.system_instruction,
        }
