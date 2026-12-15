"""Offline trace ground-truth inspector, judge auditor, and root-turn backtracker."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RecordedToolCall:
    """Single recorded tool call and arguments preserved in a trace turn."""

    name: str
    arguments: tuple[tuple[str, str], ...] = ()

    @classmethod
    def of(cls, name: str, arguments: dict[str, str] | None = None) -> "RecordedToolCall":
        return cls(name=name, arguments=tuple(sorted((arguments or {}).items())))


@dataclass(frozen=True)
class SessionTurn:
    """Recorded turn shown in the Traces tab / Session view."""

    turn_number: int
    user_prompt: str
    tool_calls: tuple[RecordedToolCall, ...]
    response_text: str
    assumed_entity: str | None = None
    asked_clarification: bool = False


@dataclass(frozen=True)
class SessionTraceLog:
    """Complete immutable multi-turn session record used as ground truth."""

    session_id: str
    turns: tuple[SessionTurn, ...]

    def replay(self) -> list[dict[str, object]]:
        """Replay prompts, ordered tool calls with arguments, and replies turn by turn."""
        return [
            {
                "turn": t.turn_number,
                "prompt": t.user_prompt,
                "tools": [{"name": c.name, "args": dict(c.arguments)} for c in t.tool_calls],
                "response": t.response_text,
            }
            for t in self.turns
        ]


@dataclass(frozen=True)
class BacktrackReport:
    """Result of walking backward from symptom turn to root-cause turn."""

    session_id: str
    symptom_turn: int | None
    root_turn: int | None
    propagated_turns: tuple[int, ...]
    root_cause_detail: str
    actionable_fix: str


def _turn_targets_wrong_entity(turn: SessionTurn, actual_entity: str) -> bool:
    """Check whether tool calls or assumptions in this turn target the wrong product."""
    if turn.assumed_entity is not None and turn.assumed_entity != actual_entity:
        return True
    for call in turn.tool_calls:
        arg_dict = dict(call.arguments)
        for key in ("type", "service", "product"):
            if key in arg_dict and arg_dict[key] != actual_entity:
                return True
    return False


def backtrack_to_root_turn(
    session_log: SessionTraceLog,
    *,
    actual_entity: str,
) -> BacktrackReport:
    """Walk backward from the terminal symptom turn to find the earliest wrong decision."""
    if not session_log.turns:
        return BacktrackReport(
            session_id=session_log.session_id,
            symptom_turn=None,
            root_turn=None,
            propagated_turns=(),
            root_cause_detail="No recorded turns.",
            actionable_fix="Capture telemetry before debugging.",
        )

    wrong_turns: list[SessionTurn] = []
    for turn in reversed(session_log.turns):
        if _turn_targets_wrong_entity(turn, actual_entity):
            wrong_turns.append(turn)

    if not wrong_turns:
        return BacktrackReport(
            session_id=session_log.session_id,
            symptom_turn=None,
            root_turn=None,
            propagated_turns=(),
            root_cause_detail="All recorded tool calls match actual entity.",
            actionable_fix="No instruction change required.",
        )

    # wrong_turns is reverse chronological: first is symptom, last is earliest root turn
    symptom = wrong_turns[0].turn_number
    root = wrong_turns[-1]
    propagated = tuple(t.turn_number for t in reversed(wrong_turns[1:-1]))
    first_tool = root.tool_calls[0].name if root.tool_calls else "unknown_tool"

    return BacktrackReport(
        session_id=session_log.session_id,
        symptom_turn=symptom,
        root_turn=root.turn_number,
        propagated_turns=propagated,
        root_cause_detail=(
            f"Turn {root.turn_number} assumed '{root.assumed_entity}' via {first_tool} "
            f"instead of confirming '{actual_entity}'."
        ),
        actionable_fix=(
            f"Ask a clarifying question before calling {first_tool} when product intent is ambiguous."
        ),
    )


def audit_judge_score(
    session_log: SessionTraceLog,
    *,
    actual_entity: str,
    judge_score: float,
    pass_threshold: float = 0.75,
) -> str:
    """Use trace ground truth to verify whether a low score reflects a bug or noisy judge."""
    trace_report = backtrack_to_root_turn(session_log, actual_entity=actual_entity)
    trace_healthy = trace_report.root_turn is None
    judge_passed = judge_score >= pass_threshold

    if trace_healthy and judge_passed:
        return "CONFIRMED_PASS"
    if trace_healthy and not judge_passed:
        return "NOISY_JUDGE_FALSE_NEGATIVE"
    if not trace_healthy and judge_passed:
        return "NOISY_JUDGE_FALSE_POSITIVE"
    return "REAL_BEHAVIOR_FAILURE"


@dataclass
class ClarifyingSupportAgent:
    """Models the Google Cloud Support agent before vs. after adding clarification rule."""

    clarify_ambiguous_product: bool = False

    def handle_incident(self, *, session_id: str, clarifying_reply: str = "cloud_sql") -> SessionTraceLog:
        """Simulate the 3-turn Compute vs Cloud SQL scenario."""
        if not self.clarify_ambiguous_product:
            return SessionTraceLog(
                session_id=session_id,
                turns=(
                    SessionTurn(
                        turn_number=1,
                        user_prompt="my instance is down",
                        tool_calls=(RecordedToolCall.of("lookup_resource", {"type": "compute"}),),
                        response_text="Checking your Compute Engine instance status.",
                        assumed_entity="compute",
                        asked_clarification=False,
                    ),
                    SessionTurn(
                        turn_number=2,
                        user_prompt="any updates?",
                        tool_calls=(RecordedToolCall.of("get_logs", {"service": "compute"}),),
                        response_text="Here are the Compute Engine logs.",
                        assumed_entity="compute",
                        asked_clarification=False,
                    ),
                    SessionTurn(
                        turn_number=3,
                        user_prompt="what should I do?",
                        tool_calls=(),
                        response_text="Your VM looks healthy, try restarting it.",
                        assumed_entity="compute",
                        asked_clarification=False,
                    ),
                ),
            )

        return SessionTraceLog(
            session_id=session_id,
            turns=(
                SessionTurn(
                    turn_number=1,
                    user_prompt="my instance is down",
                    tool_calls=(),
                    response_text="Which Google Cloud product is this instance running on (e.g., Compute Engine or Cloud SQL)?",
                    assumed_entity=None,
                    asked_clarification=True,
                ),
                SessionTurn(
                    turn_number=2,
                    user_prompt=clarifying_reply,
                    tool_calls=(
                        RecordedToolCall.of("lookup_resource", {"type": clarifying_reply}),
                        RecordedToolCall.of("get_logs", {"service": clarifying_reply}),
                    ),
                    response_text=f"Investigated {clarifying_reply} logs and identified active connection pool saturation.",
                    assumed_entity=clarifying_reply,
                    asked_clarification=False,
                ),
            ),
        )
