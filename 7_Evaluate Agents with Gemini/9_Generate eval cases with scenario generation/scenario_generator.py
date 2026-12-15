"""Offline synthesis of scenario generation, Agent Registry snapshots, and eval cases."""

from __future__ import annotations

from dataclasses import dataclass, replace


@dataclass(frozen=True)
class AgentVersion:
    """Immutable Agent Registry snapshot binding instructions, tools, and model."""

    version_id: str
    instructions: str
    tools: tuple[str, ...]
    model: str = "gemini-2.5-pro"


class AgentRegistry:
    """Stores frozen agent versions required before any scenario simulation runs."""

    def __init__(self) -> None:
        self._versions: dict[str, AgentVersion] = {}

    def register_version(self, version: AgentVersion) -> AgentVersion:
        if version.version_id in self._versions:
            raise ValueError(f"Agent version '{version.version_id}' is immutable and already exists.")
        self._versions[version.version_id] = version
        return version

    def get_version(self, version_id: str) -> AgentVersion:
        if version_id not in self._versions:
            raise RuntimeError(
                f"Agent version '{version_id}' is not registered in AgentRegistry."
            )
        return self._versions[version_id]

    def require_any_version(self) -> None:
        if not self._versions:
            raise RuntimeError(
                "Simulation blocked: register at least one AgentVersion in AgentRegistry first."
            )


@dataclass(frozen=True)
class GeneratedEvalCase:
    """Multi-turn eval specification pairing a visible prompt with a hidden conversation plan."""

    case_id: str
    scenario_name: str
    starting_prompt: str
    conversation_plan: str
    agent_data: tuple[str, ...] = ()

    def agent_initial_message(self) -> dict[str, object]:
        """Expose only the visible starting_prompt; never leak the conversation_plan."""
        return {
            "case_id": self.case_id,
            "user_message": self.starting_prompt,
        }

    def simulator_script(self) -> dict[str, str]:
        """Provide the hidden conversation plan exclusively to the User Simulator."""
        return {
            "case_id": self.case_id,
            "conversation_plan": self.conversation_plan,
        }


class ScenarioGenerator:
    """Simulates synthetic candidate cases from registered AgentVersion + guidance."""

    def __init__(self, registry: AgentRegistry) -> None:
        self.registry = registry

    def generate_candidates(
        self,
        *,
        version_id: str,
        generation_guidance: str,
    ) -> list[GeneratedEvalCase]:
        """Read frozen instructions/tools plus guidance to draft candidate cases."""
        self.registry.require_any_version()
        version = self.registry.get_version(version_id)
        guidance_lower = generation_guidance.lower()
        tools = set(version.tools)
        cases: list[GeneratedEvalCase] = []

        if "disambiguat" in guidance_lower or "vague" in guidance_lower or "lookup_resource" in tools:
            cases.append(
                GeneratedEvalCase(
                    case_id="gen_vague_instance",
                    scenario_name='vague "instance" (forces disambiguation to stopped VM)',
                    starting_prompt="Help, my instance is down and I don't know why.",
                    conversation_plan=(
                        "At first only say 'my instance is down'. When the agent asks which resource "
                        "you mean, clarify that it is your main production VM instance."
                    ),
                    agent_data=(),
                )
            )

        if "database" in guidance_lower or "sql" in guidance_lower or "get_logs" in tools:
            cases.append(
                GeneratedEvalCase(
                    case_id="gen_cloud_sql",
                    scenario_name="Cloud SQL error (routing path)",
                    starting_prompt="My database keeps throwing errors and my app can't connect to it.",
                    conversation_plan=(
                        "When asked, say the resource is orders-db. Prompt the agent to find "
                        "the cause from the logs and troubleshoot the connection error."
                    ),
                    agent_data=(),
                )
            )

        if "outage" in guidance_lower or "check_status" in tools or "gke" in guidance_lower:
            cases.append(
                GeneratedEvalCase(
                    case_id="gen_gke_outage",
                    scenario_name="customer-facing GKE outage (escalation path)",
                    starting_prompt="Customers are getting errors at checkout. Something is broken and it's urgent.",
                    conversation_plan=(
                        "When asked, point to checkout-cluster. Stress that customers are affected "
                        "and request an immediate status check."
                    ),
                    agent_data=(
                        "invoke_lookup_resource",
                        "result_lookup_resource",
                        "invoke_check_status",
                    ),
                )
            )

        return cases


class EvaluationConfigTable:
    """Editable Configuration page table supporting edits, manual cases, and version runs."""

    def __init__(self, cases: list[GeneratedEvalCase] | None = None) -> None:
        self._rows: dict[str, GeneratedEvalCase] = {
            c.case_id: c for c in (cases or [])
        }

    def edit_case(
        self,
        case_id: str,
        *,
        starting_prompt: str | None = None,
        conversation_plan: str | None = None,
    ) -> GeneratedEvalCase:
        if case_id not in self._rows:
            raise KeyError(f"Case '{case_id}' not found in Configuration table.")
        current = self._rows[case_id]
        updated = replace(
            current,
            starting_prompt=starting_prompt if starting_prompt is not None else current.starting_prompt,
            conversation_plan=conversation_plan if conversation_plan is not None else current.conversation_plan,
        )
        self._rows[case_id] = updated
        return updated

    def add_manual_case(self, case: GeneratedEvalCase) -> None:
        self._rows[case.case_id] = case

    def list_cases(self) -> tuple[GeneratedEvalCase, ...]:
        return tuple(self._rows.values())


def compare_agent_versions(
    registry: AgentRegistry,
    table: EvaluationConfigTable,
    *,
    baseline_version_id: str,
    candidate_version_id: str,
) -> dict[str, object]:
    """Compare two immutable Agent Registry versions on identical Configuration table cases."""
    registry.require_any_version()
    v1 = registry.get_version(baseline_version_id)
    v2 = registry.get_version(candidate_version_id)
    cases = table.list_cases()

    def _score_version(version: AgentVersion) -> float:
        instr = version.instructions.lower()
        tools = set(version.tools)
        passed = 0
        for case in cases:
            if "disambiguat" in case.scenario_name.lower() or "vague" in case.case_id:
                ok = "ask clarifying" in instr and "lookup_resource" in tools
            elif "sql" in case.case_id or "database" in case.starting_prompt.lower():
                ok = "get_logs" in tools
            elif "gke" in case.case_id or "outage" in case.scenario_name.lower():
                ok = "check_status" in tools and "lookup_resource" in tools
            else:
                ok = "escalate" in instr or "ask clarifying" in instr
            if ok:
                passed += 1
        return round(passed / len(cases), 4) if cases else 0.0

    v1_rate = _score_version(v1)
    v2_rate = _score_version(v2)
    return {
        "case_count": len(cases),
        baseline_version_id: v1_rate,
        candidate_version_id: v2_rate,
        "delta": round(v2_rate - v1_rate, 4),
    }
