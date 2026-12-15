"""Offline reference model of Gemini platform Sessions, Memory Bank, Skill Registry, and Agent Runtime."""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field
from typing import Any


_TOKEN_RE = re.compile(r"[a-z0-9]+")
_STOP_WORDS = frozenset({"a", "an", "and", "are", "for", "in", "is", "my", "of", "the", "to", "what"})


def _tokenize(text: str) -> set[str]:
    return {tok for tok in _TOKEN_RE.findall(text.lower()) if tok not in _STOP_WORDS}


@dataclass(frozen=True)
class SessionEvent:
    """Single interaction record stored inside an Agent Platform Session."""

    event_id: str
    role: str
    content: str
    event_type: str = "message"
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class Session:
    """Conversation history scoped to a user on Agent Platform Sessions."""

    session_id: str
    user_id: str
    events: list[SessionEvent] = field(default_factory=list)


@dataclass
class MemoryRecord:
    """Long-term user fact managed by Memory Bank."""

    memory_id: str
    user_id: str
    fact: str
    category: str = "extracted"
    source_session_id: str | None = None
    revision: int = 1


@dataclass(frozen=True)
class SkillPackage:
    """Self-contained skill stored in the Skill Registry."""

    name: str
    description: str
    instructions: str
    code_entry: str


@dataclass(frozen=True)
class ContainerSpec:
    """Custom container configuration with build-time installation scripts."""

    base_image: str
    build_install_script: tuple[str, ...]
    env: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class ResourceAllocation:
    """Compute and storage allocated to an Agent Runtime deployment."""

    cpu_cores: int
    memory_gb: int
    persistent_storage_gb: int
    min_instances: int = 1
    max_instances: int = 5


class SessionsService:
    """Maintains chronological SessionEvents scoped by user_id."""

    def __init__(self) -> None:
        self._sessions: dict[str, Session] = {}

    def create_session(self, user_id: str, session_id: str | None = None) -> Session:
        """Create a new session; requires non-empty user_id so memories bind cleanly."""
        if not user_id or not user_id.strip():
            raise ValueError("user_id is required to create a session")
        sid = session_id or f"sess-{uuid.uuid4().hex[:8]}"
        if sid in self._sessions:
            raise ValueError(f"Session already exists: {sid}")
        session = Session(session_id=sid, user_id=user_id.strip())
        self._sessions[sid] = session
        return session

    def get_session(self, session_id: str) -> Session:
        """Return an existing session or raise KeyError."""
        if session_id not in self._sessions:
            raise KeyError(f"Unknown session: {session_id}")
        return self._sessions[session_id]

    def has_session(self, session_id: str) -> bool:
        """Return True if session_id already exists."""
        return session_id in self._sessions

    def append_event(
        self,
        session_id: str,
        role: str,
        content: str,
        event_type: str = "message",
        metadata: dict[str, Any] | None = None,
    ) -> SessionEvent:
        """Upload a user message, agent response, or tool event into the session."""
        session = self.get_session(session_id)
        event = SessionEvent(
            event_id=f"evt-{len(session.events) + 1}",
            role=role,
            content=content,
            event_type=event_type,
            metadata=dict(metadata or {}),
        )
        session.events.append(event)
        return event

    def list_events(self, session_id: str) -> list[SessionEvent]:
        """Retrieve ordered conversation history from the session."""
        return list(self.get_session(session_id).events)


class MemoryBankService:
    """LLM-assisted memory generation plus managed storage and retrieval."""

    _DURABLE_PREFIXES = (
        "prefer ",
        "i prefer ",
        "my currency is ",
        "billing currency is ",
        "my timezone is ",
        "always use ",
        "our stack is ",
    )

    def __init__(self) -> None:
        self._by_user: dict[str, list[MemoryRecord]] = {}

    def create_memory(
        self,
        user_id: str,
        fact: str,
        category: str = "explicit_tool",
        source_session_id: str | None = None,
    ) -> MemoryRecord:
        """Write or refine a durable fact directly in Memory Bank."""
        if not user_id or not user_id.strip():
            raise ValueError("user_id is required to store a memory")
        normalized = fact.strip().rstrip(".")
        if not normalized:
            raise ValueError("fact cannot be empty")

        bucket = self._by_user.setdefault(user_id, [])
        for existing in bucket:
            if existing.fact.lower() == normalized.lower():
                existing.revision += 1
                existing.source_session_id = source_session_id or existing.source_session_id
                return existing

        record = MemoryRecord(
            memory_id=f"mem-{len(bucket) + 1}",
            user_id=user_id,
            fact=normalized,
            category=category,
            source_session_id=source_session_id,
        )
        bucket.append(record)
        return record

    def retrieve_memories(
        self,
        user_id: str,
        query: str | None = None,
        mode: str = "similarity",
        top_k: int = 5,
    ) -> list[MemoryRecord]:
        """Retrieve all stored memories or rank top matches by similarity."""
        records = list(self._by_user.get(user_id, []))
        if mode == "all":
            return records
        if mode != "similarity":
            raise ValueError(f"Unsupported retrieval mode: {mode}")
        if not query or not query.strip():
            return records[:top_k]

        query_tokens = _tokenize(query)
        scored: list[tuple[int, int, MemoryRecord]] = []
        for idx, rec in enumerate(records):
            overlap = len(query_tokens & _tokenize(rec.fact))
            if overlap > 0:
                scored.append((overlap, -idx, rec))
        scored.sort(reverse=True)
        return [item[2] for item in scored[:top_k]]

    def generate_memories(self, sessions: SessionsService, session_id: str) -> list[MemoryRecord]:
        """Extract durable user facts from stored SessionEvents into Memory Bank."""
        session = sessions.get_session(session_id)
        extracted: list[MemoryRecord] = []
        for event in session.events:
            if event.role != "user":
                continue
            for clause in self._extract_facts_from_text(event.content):
                rec = self.create_memory(
                    user_id=session.user_id,
                    fact=clause,
                    category="generated_from_session",
                    source_session_id=session.session_id,
                )
                extracted.append(rec)
        return extracted

    def _extract_facts_from_text(self, text: str) -> list[str]:
        clauses = [part.strip() for part in re.split(r"[.!?\n]+", text) if part.strip()]
        facts: list[str] = []
        for clause in clauses:
            lowered = clause.lower()
            if any(lowered.startswith(prefix) or f" {prefix}" in lowered for prefix in self._DURABLE_PREFIXES):
                facts.append(clause)
        return facts


class SkillRegistryService:
    """Private repository enabling dynamic skill discovery by user intent."""

    def __init__(self) -> None:
        self._skills: dict[str, SkillPackage] = {}

    def register_skill(self, skill: SkillPackage) -> None:
        """Store or update a self-contained skill package."""
        self._skills[skill.name] = skill

    def discover_skills(self, intent: str, top_k: int = 2) -> list[SkillPackage]:
        """Return skills matching the user's intent."""
        intent_tokens = _tokenize(intent)
        ranked: list[tuple[int, SkillPackage]] = []
        for skill in self._skills.values():
            skill_tokens = _tokenize(f"{skill.name} {skill.description}")
            overlap = len(intent_tokens & skill_tokens)
            if overlap > 0:
                ranked.append((overlap, skill))
        ranked.sort(key=lambda pair: pair[0], reverse=True)
        return [pair[1] for pair in ranked[:top_k]]


class ADKAgentApp:
    """ADK agent supporting memory-injected prompts, skill discovery, and explicit memory tool."""

    def __init__(self, name: str = "support-concierge", generate_interval_turns: int = 1) -> None:
        self.name = name
        self.generate_interval_turns = max(1, generate_interval_turns)

    def handle_turn(
        self,
        user_id: str,
        prompt: str,
        memories: list[MemoryRecord],
        history: list[SessionEvent],
        skills: list[SkillPackage],
        memory_bank: MemoryBankService,
        session_id: str,
    ) -> dict[str, Any]:
        """Produce a response using injected memories, session history, and discovered skills."""
        explicit_saved: list[str] = []
        lower_prompt = prompt.lower()
        if "remember:" in lower_prompt:
            explicit_fact = prompt.split(":", 1)[1].strip()
            rec = memory_bank.create_memory(
                user_id=user_id,
                fact=explicit_fact,
                category="explicit_tool",
                source_session_id=session_id,
            )
            explicit_saved.append(rec.fact)

        memory_context = [m.fact for m in memories]
        skill_names = [s.name for s in skills]
        reply = (
            f"[{self.name}] memories={len(memory_context)} "
            f"history_events={len(history)} skills={skill_names} | prompt={prompt}"
        )
        return {
            "reply": reply,
            "injected_memories": memory_context,
            "history_count": len(history),
            "skills_used": skill_names,
            "explicit_memories_saved": explicit_saved,
        }


@dataclass
class DeployedAgent:
    """Runtime representation of an agent hosted on Agent Runtime."""

    resource_name: str
    agent: ADKAgentApp
    container_spec: ContainerSpec
    resources: ResourceAllocation
    sessions: SessionsService
    memory_bank: MemoryBankService
    skill_registry: SkillRegistryService
    status: str = "ACTIVE"


class AgentRuntimeService:
    """Managed Agent Runtime orchestrating deployment, querying, and persistence wiring."""

    def __init__(self) -> None:
        self._deployments: dict[str, DeployedAgent] = {}

    def deploy_agent(
        self,
        project_id: str,
        location: str,
        agent_id: str,
        agent: ADKAgentApp,
        container_spec: ContainerSpec,
        resources: ResourceAllocation,
        sessions: SessionsService | None = None,
        memory_bank: MemoryBankService | None = None,
        skill_registry: SkillRegistryService | None = None,
    ) -> DeployedAgent:
        """Package and deploy an ADK agent with managed persistence bindings."""
        if resources.cpu_cores <= 0 or resources.memory_gb <= 0 or resources.persistent_storage_gb <= 0:
            raise ValueError("Allocated CPU, memory, and storage must be positive")
        resource_name = f"projects/{project_id}/locations/{location}/reasoningEngines/{agent_id}"
        deployed = DeployedAgent(
            resource_name=resource_name,
            agent=agent,
            container_spec=container_spec,
            resources=resources,
            sessions=sessions or SessionsService(),
            memory_bank=memory_bank or MemoryBankService(),
            skill_registry=skill_registry or SkillRegistryService(),
        )
        self._deployments[resource_name] = deployed
        return deployed

    def list_agents(self) -> list[DeployedAgent]:
        """List all deployed agents in Agent Runtime."""
        return list(self._deployments.values())

    def get_agent(self, resource_name: str) -> DeployedAgent:
        """Fetch a deployed agent or raise KeyError if missing/deleted."""
        if resource_name not in self._deployments:
            raise KeyError(f"Agent not found in runtime: {resource_name}")
        return self._deployments[resource_name]

    def query_agent(
        self,
        resource_name: str,
        user_id: str,
        prompt: str,
        session_id: str | None = None,
        retrieval_mode: str = "similarity",
    ) -> dict[str, Any]:
        """Execute the full 6-step persistence loop on a deployed ADK agent."""
        deployed = self.get_agent(resource_name)
        sid = session_id or f"adk-{uuid.uuid4().hex[:8]}"

        # Step 2: CreateSession if starting a new conversation
        if not deployed.sessions.has_session(sid):
            deployed.sessions.create_session(user_id=user_id, session_id=sid)

        # Step 1: RetrieveMemories (all or similarity search)
        memories = deployed.memory_bank.retrieve_memories(
            user_id=user_id,
            query=prompt,
            mode=retrieval_mode,
        )

        # Step 3: ListEvents for current conversation history
        history = deployed.sessions.list_events(sid)

        # Step 4 (user): Append user message event
        deployed.sessions.append_event(sid, role="user", content=prompt, event_type="message")

        # Skill Registry discovery + ADK execution (includes Step 6 CreateMemory tool if triggered)
        skills = deployed.skill_registry.discover_skills(prompt)
        turn_result = deployed.agent.handle_turn(
            user_id=user_id,
            prompt=prompt,
            memories=memories,
            history=history,
            skills=skills,
            memory_bank=deployed.memory_bank,
            session_id=sid,
        )
        if turn_result["skills_used"]:
            deployed.sessions.append_event(
                sid,
                role="tool",
                content=f"Invoked skills: {', '.join(turn_result['skills_used'])}",
                event_type="tool_action",
            )

        # Step 4 (agent): Append agent response event
        deployed.sessions.append_event(sid, role="agent", content=turn_result["reply"], event_type="message")

        # Step 5: Interval-based GenerateMemories
        all_events = deployed.sessions.list_events(sid)
        user_turns = sum(1 for evt in all_events if evt.role == "user")
        generated: list[MemoryRecord] = []
        if user_turns % deployed.agent.generate_interval_turns == 0:
            generated = deployed.memory_bank.generate_memories(deployed.sessions, sid)

        return {
            "session_id": sid,
            "reply": turn_result["reply"],
            "injected_memories": turn_result["injected_memories"],
            "skills_used": turn_result["skills_used"],
            "explicit_memories_saved": turn_result["explicit_memories_saved"],
            "generated_memories": [m.fact for m in generated],
        }

    def delete_agent(self, resource_name: str) -> None:
        """Delete a deployed agent from Agent Runtime."""
        if resource_name not in self._deployments:
            raise KeyError(f"Agent not found in runtime: {resource_name}")
        del self._deployments[resource_name]
