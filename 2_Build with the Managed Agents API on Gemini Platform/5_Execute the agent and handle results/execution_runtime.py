"""Data Plane execution runtime: background runs, SSE streaming, drop fallback, and typed output."""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable, Iterator, Literal

StepType = Literal["model_output", "function_call", "function_result"]


@dataclass(frozen=True)
class StepContentPart:
    """Text part inside a model_output step."""

    text: str


@dataclass(frozen=True)
class RunStep:
    """Single step in the reason-act loop."""

    type: StepType
    content: tuple[StepContentPart, ...] = ()
    tool_name: str | None = None
    arguments: dict[str, Any] | None = None
    result: Any = None


@dataclass(frozen=True)
class UsageMetrics:
    """Token accounting attached to the streaming `completed` event."""

    input_tokens: int
    output_tokens: int
    thought_tokens: int


@dataclass(frozen=True)
class SkuDecline:
    """Typed item inside DeclineReport."""

    sku: str
    change_pct: float
    on_hand: int


@dataclass(frozen=True)
class DeclineReport:
    """Typed response_format schema for machine-readable agent output."""

    region: str
    quarter: str
    classification: Literal["STOCK_PROBLEM", "DEMAND_PROBLEM", "MIXED_PROBLEM"]
    worst_five: tuple[SkuDecline, ...]

    @classmethod
    def from_json(cls, raw_json: str) -> DeclineReport:
        data = json.loads(raw_json)
        return cls(
            region=str(data["region"]),
            quarter=str(data["quarter"]),
            classification=data["classification"],
            worst_five=tuple(
                SkuDecline(
                    sku=str(item["sku"]),
                    change_pct=float(item["change_pct"]),
                    on_hand=int(item["on_hand"]),
                )
                for item in data["worst_five"]
            ),
        )


@dataclass
class InteractionRun:
    """Asynchronous interaction run handle and stored state."""

    id: str
    agent: str
    status: Literal["in_progress", "completed"]
    stored: bool
    steps: list[RunStep] = field(default_factory=list)
    # Usage is intentionally NOT populated on polled runs (matches Lesson 5 behavior).
    usage: UsageMetrics | None = None


@dataclass(frozen=True)
class StreamEvent:
    """Server-Sent Event emitted during a streamed interaction run."""

    event_type: Literal["created", "start", "delta", "stop", "completed"]
    run_id: str
    step_type: StepType | None = None
    delta_text: str | None = None
    usage: UsageMetrics | None = None


def extract_final_answer(steps: list[RunStep]) -> str:
    """Scan backward for the last non-empty model_output step (skips trailing empty steps)."""
    for step in reversed(steps):
        if step.type == "model_output" and step.content and step.content[0].text:
            return step.content[0].text
    raise ValueError("No non-empty model_output step found in run.")


def parse_typed_output(raw_text: str, response_format: type[DeclineReport] | None) -> Any:
    """Parse raw text into a typed schema if response_format was requested."""
    if response_format is None:
        return raw_text
    if response_format is DeclineReport:
        return DeclineReport.from_json(raw_text)
    raise ValueError(f"Unsupported response_format schema: {response_format}")


class ExecutionDataPlane:
    """Simulates server-side background runs, polling, SSE streaming, and drop fallback."""

    def __init__(self, step_producer: Callable[[str, str, type[Any] | None], tuple[list[RunStep], UsageMetrics]]) -> None:
        self._step_producer = step_producer
        self._runs: dict[str, InteractionRun] = {}
        self._planned_steps: dict[str, tuple[list[RunStep], UsageMetrics]] = {}
        self._polls_until_done: dict[str, int] = {}

    def create(
        self,
        agent: str,
        input: str,
        *,
        background: bool = False,
        store: bool = False,
        response_format: type[DeclineReport] | None = None,
        polls_required: int = 1,
    ) -> InteractionRun:
        """Start an asynchronous agent run; rejects synchronous calls missing background=True."""
        if not background:
            raise ValueError("Agent runs require background=True; synchronous agent calls are rejected.")

        run_id = f"run-{uuid.uuid4().hex[:8]}"
        steps, usage = self._step_producer(agent, input, response_format)
        run = InteractionRun(id=run_id, agent=agent, status="in_progress", stored=store)

        self._planned_steps[run_id] = (steps, usage)
        self._polls_until_done[run_id] = max(1, polls_required)
        if store:
            self._runs[run_id] = run
        return run

    def get(self, run_id: str) -> InteractionRun:
        """Poll a stored interaction by ID; advances server-side background progress."""
        if run_id not in self._runs:
            raise KeyError(f"Interaction '{run_id}' not found (was store=True set?).")

        run = self._runs[run_id]
        if run.status == "completed":
            return run

        remaining = self._polls_until_done[run_id] - 1
        self._polls_until_done[run_id] = remaining
        if remaining <= 0:
            steps, _usage = self._planned_steps[run_id]
            run.steps = list(steps)
            run.status = "completed"
        return run

    def stream(self, run_id: str, drop_after_events: int | None = None) -> Iterator[StreamEvent]:
        """Stream SSE events for a run; simulates connection drops while server work completes."""
        steps, usage = self._planned_steps[run_id]
        emitted = 0

        def _emit(event: StreamEvent) -> StreamEvent:
            nonlocal emitted
            emitted += 1
            if drop_after_events is not None and emitted > drop_after_events:
                # Server-side run finishes independently even after client connection drops.
                if run_id in self._runs:
                    self._runs[run_id].steps = list(steps)
                    self._runs[run_id].status = "completed"
                raise ConnectionError("SSE stream disconnected mid-run.")
            return event

        yield _emit(StreamEvent(event_type="created", run_id=run_id))

        for step in steps:
            yield _emit(StreamEvent(event_type="start", run_id=run_id, step_type=step.type))
            chunk = (
                step.content[0].text
                if step.type == "model_output" and step.content
                else (step.tool_name or str(step.result or ""))
            )
            if chunk:
                yield _emit(
                    StreamEvent(
                        event_type="delta",
                        run_id=run_id,
                        step_type=step.type,
                        delta_text=chunk,
                    )
                )
            yield _emit(StreamEvent(event_type="stop", run_id=run_id, step_type=step.type))

        if run_id in self._runs:
            self._runs[run_id].steps = list(steps)
            self._runs[run_id].status = "completed"

        yield _emit(StreamEvent(event_type="completed", run_id=run_id, usage=usage))


def consume_stream_with_poll_fallback(
    client: ExecutionDataPlane,
    agent: str,
    task: str,
    *,
    response_format: type[DeclineReport] | None = None,
    drop_after_events: int | None = None,
) -> dict[str, Any]:
    """Production pattern: stream live SSE events first, fall back to polling run.id on drop."""
    run = client.create(
        agent=agent,
        input=task,
        background=True,
        store=True,
        response_format=response_format,
    )
    events_seen: list[str] = []
    captured_usage: UsageMetrics | None = None
    fell_back_to_poll = False

    try:
        for event in client.stream(run.id, drop_after_events=drop_after_events):
            events_seen.append(event.event_type)
            if event.event_type == "completed":
                captured_usage = event.usage
    except ConnectionError:
        fell_back_to_poll = True

    polled = client.get(run.id)
    while polled.status != "completed":
        polled = client.get(run.id)

    raw_answer = extract_final_answer(polled.steps)
    parsed_output = parse_typed_output(raw_answer, response_format)
    return {
        "run_id": run.id,
        "status": polled.status,
        "fell_back_to_poll": fell_back_to_poll,
        "events_seen": events_seen,
        "usage_from_stream": captured_usage,
        "usage_on_polled_run": polled.usage,
        "output": parsed_output,
    }
