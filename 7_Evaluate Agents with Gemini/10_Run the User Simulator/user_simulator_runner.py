"""Offline User Simulator execution loop and non-production tool safety check."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Literal


@dataclass(frozen=True)
class SimulatorConfig:
    """User Simulator runtime settings."""

    max_turns: int = 5
    model: str = "gemini-2.5-flash"
    model_config: tuple[tuple[str, object], ...] = (("temperature", 0.2),)

    def __post_init__(self) -> None:
        if self.max_turns <= 0:
            raise ValueError("max_turns must be positive.")


@dataclass(frozen=True)
class CaseSpec:
    """Case specification supplying visible starting_prompt and hidden conversation_plan."""

    case_id: str
    starting_prompt: str
    conversation_plan: str


@dataclass(frozen=True)
class ToolExecutionRecord:
    """Real tool call actually executed by the registered agent version."""

    tool_name: str
    target_env: str
    arguments: tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class SimulatedTrace:
    """Immutable single-turn trace recorded during simulation."""

    turn_number: int
    user_message: str
    tool_calls: tuple[ToolExecutionRecord, ...]
    agent_response: str


@dataclass(frozen=True)
class SimulatedSession:
    """Recorded multi-turn conversation produced by UserSimulatorRunner."""

    session_id: str
    case_id: str
    traces: tuple[SimulatedTrace, ...]
    stop_reason: Literal["resolved", "max_turns_reached"]
    simulator_model: str


@dataclass
class MutableToolBackend:
    """Demonstrates that registered agent tools genuinely execute during User Simulator runs."""

    environment: Literal["production", "staging_non_prod"]
    executed_mutations: list[dict[str, object]] = field(default_factory=list)

    def execute(self, tool_name: str, arguments: dict[str, str]) -> ToolExecutionRecord:
        self.executed_mutations.append(
            {"tool": tool_name, "env": self.environment, "args": dict(arguments)}
        )
        return ToolExecutionRecord(
            tool_name=tool_name,
            target_env=self.environment,
            arguments=tuple(sorted(arguments.items())),
        )


@dataclass
class LiveRegisteredAgent:
    """Registered agent version executing real tool calls against a configured backend."""

    version_id: str
    backend: MutableToolBackend
    force_never_resolve: bool = False
    turns_before_resolve: int = 1

    def invoke(self, turn_number: int, user_message: str) -> tuple[str, tuple[ToolExecutionRecord, ...], bool]:
        """Run one live agent invocation and return (reply, executed_tools, resolved)."""
        if self.force_never_resolve:
            return (
                f"Still gathering diagnostics at turn {turn_number}; please share more details.",
                (),
                False,
            )

        lower = user_message.lower()
        if "which" in lower or ("down" in lower and "vm" not in lower and "sql" not in lower):
            return (
                "Which Google Cloud product is impacted (Compute VM or Cloud SQL)?",
                (),
                False,
            )

        if turn_number < self.turns_before_resolve:
            rec = self.backend.execute("check_metric", {"step": str(turn_number)})
            return (f"Checked telemetry step {turn_number}; running next diagnostic.", (rec,), False)

        if "escalat" in lower or "urgent" in lower:
            rec = self.backend.execute("escalate_ticket", {"priority": "high"})
            return ("Escalated incident to on-call engineering [RESOLVED].", (rec,), True)

        if "vm" in lower or "sql" in lower or "resolved" in lower:
            resource = "compute_vm" if "vm" in lower else "cloud_sql"
            rec = self.backend.execute("lookup_resource", {"type": resource})
            return (f"Diagnosed {resource} root cause cleanly [RESOLVED].", (rec,), True)

        return (f"Diagnostic step {turn_number} complete.", (), False)


def default_user_simulator_turn(
    conversation_plan: str,
    agent_reply: str,
    turn_number: int,
) -> str:
    """Deterministic User Simulator stand-in following conversation_plan."""
    plan = conversation_plan.lower()
    reply = agent_reply.lower()
    if "which" in reply and "vm" in plan:
        return "It is my main production VM instance."
    if "escalat" in plan and turn_number >= 2:
        return "Checkout is blocked right now, please escalate urgently."
    if "step" in plan:
        hint = "vm" if "vm" in plan else "sql" if "sql" in plan else "resource"
        return f"Confirmed step {turn_number} for {hint}; please continue checking."
    return "Still seeing issues; please clarify what next."


class UserSimulatorRunner:
    """Executes multi-turn simulations until resolution or max_turns cap."""

    def __init__(
        self,
        config: SimulatorConfig | None = None,
        *,
        user_turn_fn: Callable[[str, str, int], str] = default_user_simulator_turn,
    ) -> None:
        self.config = config or SimulatorConfig()
        self.user_turn_fn = user_turn_fn

    def run_case(
        self,
        *,
        case: CaseSpec,
        agent: LiveRegisteredAgent,
        require_non_prod_tools: bool = True,
    ) -> SimulatedSession:
        """Simulate user messages against live registered agent up to max_turns."""
        if require_non_prod_tools and agent.backend.environment == "production":
            raise RuntimeError(
                "Unsafe simulation target: Gemini has no built-in tool sandbox and runs real "
                "agent tools. Switch agent tool backend to staging/non-prod before simulating."
            )

        traces: list[SimulatedTrace] = []
        current_user_msg = case.starting_prompt
        stop_reason: Literal["resolved", "max_turns_reached"] = "max_turns_reached"

        for turn_idx in range(1, self.config.max_turns + 1):
            reply, tool_records, resolved = agent.invoke(turn_idx, current_user_msg)
            traces.append(
                SimulatedTrace(
                    turn_number=turn_idx,
                    user_message=current_user_msg,
                    tool_calls=tool_records,
                    agent_response=reply,
                )
            )
            if resolved:
                stop_reason = "resolved"
                break
            current_user_msg = self.user_turn_fn(
                case.conversation_plan,
                reply,
                turn_idx + 1,
            )

        return SimulatedSession(
            session_id=f"sim_{case.case_id}",
            case_id=case.case_id,
            traces=tuple(traces),
            stop_reason=stop_reason,
            simulator_model=self.config.model,
        )
