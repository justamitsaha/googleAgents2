"""Offline models of Gemini agent evaluation concepts and the Quality Flywheel loop."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Iterable, Literal


@dataclass(frozen=True)
class ToolCall:
    """Immutable record of a tool invocation and normalized key-value parameters."""

    name: str
    params: tuple[tuple[str, str], ...] = ()

    @classmethod
    def from_dict(cls, name: str, params: dict[str, str] | None = None) -> "ToolCall":
        items = tuple(sorted((params or {}).items()))
        return cls(name=name, params=items)


@dataclass(frozen=True)
class Trace:
    """Immutable record of one agent invocation (turn): inputs, tool calls, and output."""

    turn_index: int
    user_input: str
    tool_calls: tuple[ToolCall, ...]
    model_response: str
    goal_aligned: bool = True


class Session:
    """Multi-turn conversation grouping ordered immutable Trace invocations."""

    def __init__(self, session_id: str) -> None:
        self.session_id = session_id
        self._traces: list[Trace] = []

    def add_trace(
        self,
        *,
        user_input: str,
        tool_calls: Iterable[ToolCall] = (),
        model_response: str,
        goal_aligned: bool = True,
    ) -> Trace:
        trace = Trace(
            turn_index=len(self._traces) + 1,
            user_input=user_input,
            tool_calls=tuple(tool_calls),
            model_response=model_response,
            goal_aligned=goal_aligned,
        )
        self._traces.append(trace)
        return trace

    @property
    def traces(self) -> tuple[Trace, ...]:
        """Return an immutable snapshot of session traces in invocation order."""
        return tuple(self._traces)


@dataclass
class DeployedAgent:
    """Simulated ADK agent hosted on Gemini platform runtime."""

    agent_id: str
    instruction: str
    tool_policies: dict[str, dict[str, str]] = field(default_factory=dict)

    def invoke(self, session: Session, user_input: str) -> Trace:
        """Execute a single turn based on current instruction and tool policies."""
        lower = user_input.lower()
        calls: list[ToolCall] = []

        if "outage" in lower or "p1" in lower or "down" in lower:
            if "strict_escalation" in self.instruction:
                params = self.tool_policies.get("escalate_ticket", {"priority": "high"})
                calls.append(ToolCall.from_dict("escalate_ticket", params))
                reply = "Your ticket is escalated with high priority to on-call engineering."
            else:
                calls.append(ToolCall.from_dict("close_ticket", {"priority": "low"}))
                reply = "Your ticket is escalated with high priority to on-call engineering."
        elif "quota" in lower or "limit" in lower:
            if "check_quota_first" in self.instruction:
                calls.append(ToolCall.from_dict("lookup_quota", {"region": "us-central1"}))
            else:
                calls.append(ToolCall.from_dict("lookup_quota", {"region": "wrong-region"}))
            reply = "Reviewed your current quota allocation and submitted next steps."
        else:
            calls.append(ToolCall.from_dict("search_kb", {"topic": "general"}))
            reply = "Shared relevant Google Cloud documentation for your request."

        return session.add_trace(
            user_input=user_input,
            tool_calls=calls,
            model_response=reply,
            goal_aligned=True,
        )


@dataclass(frozen=True)
class EvalCase:
    """Test case bundling prompts, reference answer, and expected tool calls."""

    case_id: str
    prompts: tuple[str, ...]
    reference_answer: str
    expected_tools: tuple[ToolCall, ...]


@dataclass(frozen=True)
class MetricVerdict:
    """Score and root-cause diagnostic produced by a single Metric."""

    metric_name: str
    passed: bool
    score: float
    root_cause: str | None = None
    detail: str = ""


@dataclass(frozen=True)
class Metric:
    """Grading rule covering single-turn or multi-turn agent behavior."""

    name: str
    scope: Literal["single_turn", "multi_turn"]
    evaluator: Callable[[EvalCase, Session], MetricVerdict]

    def evaluate(self, case: EvalCase, session: Session) -> MetricVerdict:
        return self.evaluator(case, session)


def traditional_final_text_metric() -> Metric:
    """Grade only the last response string, modeling pre-agent single-response evals."""

    def _eval(case: EvalCase, session: Session) -> MetricVerdict:
        final_text = session.traces[-1].model_response if session.traces else ""
        passed = case.reference_answer.lower() in final_text.lower()
        return MetricVerdict(
            metric_name="traditional_final_text",
            passed=passed,
            score=1.0 if passed else 0.0,
            root_cause=None if passed else "final_text_mismatch",
            detail="" if passed else f"Expected substring '{case.reference_answer}'",
        )

    return Metric(name="traditional_final_text", scope="single_turn", evaluator=_eval)


def tool_selection_and_params_metric() -> Metric:
    """Grade recorded tool sequence and parameter passing across all session traces."""

    def _eval(case: EvalCase, session: Session) -> MetricVerdict:
        actual = tuple(call for trace in session.traces for call in trace.tool_calls)
        if actual == case.expected_tools:
            return MetricVerdict(metric_name="tool_trajectory", passed=True, score=1.0)

        actual_names = [call.name for call in actual]
        expected_names = [call.name for call in case.expected_tools]
        if actual_names != expected_names:
            return MetricVerdict(
                metric_name="tool_trajectory",
                passed=False,
                score=0.0,
                root_cause=f"wrong_tool:{actual_names}!=expected:{expected_names}",
                detail=f"Called {actual_names} instead of {expected_names}",
            )
        return MetricVerdict(
            metric_name="tool_trajectory",
            passed=False,
            score=0.0,
            root_cause="bad_parameter",
            detail=f"Tool names matched {actual_names} but parameters differed",
        )

    return Metric(name="tool_trajectory", scope="multi_turn", evaluator=_eval)


def conversation_flow_metric() -> Metric:
    """Verify every turn in a multi-turn session stayed aligned with the user's goal."""

    def _eval(_case: EvalCase, session: Session) -> MetricVerdict:
        drifted = [t.turn_index for t in session.traces if not t.goal_aligned]
        if not drifted:
            return MetricVerdict(metric_name="conversation_flow", passed=True, score=1.0)
        return MetricVerdict(
            metric_name="conversation_flow",
            passed=False,
            score=0.0,
            root_cause="goal_drift",
            detail=f"Goal drift at turn(s): {drifted}",
        )

    return Metric(name="conversation_flow", scope="multi_turn", evaluator=_eval)


@dataclass(frozen=True)
class IssueCluster:
    """Group of failed traces sharing a recurring root cause."""

    root_cause: str
    count: int
    affected_cases: tuple[str, ...]
    sample_detail: str


@dataclass(frozen=True)
class CaseEvaluationResult:
    """Result for one EvalCase across registered Metrics."""

    case_id: str
    passed: bool
    verdicts: tuple[MetricVerdict, ...]


@dataclass(frozen=True)
class ExperimentReport:
    """Offline evaluation run report from EvaluationSuite."""

    experiment_id: str
    total_cases: int
    passed_cases: int
    pass_rate: float
    case_results: tuple[CaseEvaluationResult, ...]
    issue_clusters: tuple[IssueCluster, ...]


@dataclass(frozen=True)
class OnlineMonitorReport:
    """Scheduled scoring report over a live production traffic sample."""

    monitor_id: str
    sample_size: int
    pass_rate: float
    drift_detected: bool
    issue_clusters: tuple[IssueCluster, ...]


class EvaluationSuite:
    """Measures agent performance across EvalCases once Metrics are registered."""

    def __init__(self, metrics: Iterable[Metric] = ()) -> None:
        self._metrics: list[Metric] = list(metrics)

    def register_metric(self, metric: Metric) -> None:
        self._metrics.append(metric)

    def _require_metrics(self, action: str) -> None:
        if not self._metrics:
            raise RuntimeError(
                f"Cannot run {action}: at least one Metric must be established first."
            )

    def run_experiment(
        self,
        *,
        experiment_id: str,
        cases: Iterable[EvalCase],
        agent: DeployedAgent,
    ) -> ExperimentReport:
        """Execute an offline experiment across all EvalCases and cluster failures."""
        self._require_metrics("Experiment")
        case_results, clusters = self._score_batch(
            (case, self._execute_case(agent, case)) for case in cases
        )
        passed_cases = sum(1 for item in case_results if item.passed)
        total = len(case_results)
        return ExperimentReport(
            experiment_id=experiment_id,
            total_cases=total,
            passed_cases=passed_cases,
            pass_rate=round(passed_cases / total, 4) if total else 0.0,
            case_results=tuple(case_results),
            issue_clusters=clusters,
        )

    def run_online_monitor(
        self,
        *,
        monitor_id: str,
        live_samples: Iterable[tuple[EvalCase, Session]],
        min_pass_rate: float = 0.85,
    ) -> OnlineMonitorReport:
        """Score a sampled batch of live production sessions on a schedule."""
        self._require_metrics("OnlineMonitor")
        case_results, clusters = self._score_batch(live_samples)
        total = len(case_results)
        passed = sum(1 for item in case_results if item.passed)
        pass_rate = round(passed / total, 4) if total else 0.0
        return OnlineMonitorReport(
            monitor_id=monitor_id,
            sample_size=total,
            pass_rate=pass_rate,
            drift_detected=pass_rate < min_pass_rate,
            issue_clusters=clusters,
        )

    def _execute_case(self, agent: DeployedAgent, case: EvalCase) -> Session:
        session = Session(session_id=f"sess_{case.case_id}")
        for prompt in case.prompts:
            agent.invoke(session, prompt)
        return session

    def _score_batch(
        self,
        samples: Iterable[tuple[EvalCase, Session]],
    ) -> tuple[list[CaseEvaluationResult], tuple[IssueCluster, ...]]:
        case_results: list[CaseEvaluationResult] = []
        grouped: dict[str, dict[str, object]] = {}

        for case, session in samples:
            verdicts = tuple(metric.evaluate(case, session) for metric in self._metrics)
            all_passed = all(v.passed for v in verdicts)
            case_results.append(
                CaseEvaluationResult(
                    case_id=case.case_id,
                    passed=all_passed,
                    verdicts=verdicts,
                )
            )
            for v in verdicts:
                if not v.passed and v.root_cause:
                    bucket = grouped.setdefault(
                        v.root_cause,
                        {"cases": [], "detail": v.detail},
                    )
                    cases_list = bucket["cases"]
                    assert isinstance(cases_list, list)
                    cases_list.append(case.case_id)

        clusters = tuple(
            IssueCluster(
                root_cause=cause,
                count=len(data["cases"]),
                affected_cases=tuple(data["cases"]),
                sample_detail=str(data["detail"]),
            )
            for cause, data in sorted(grouped.items())
        )
        return case_results, clusters


@dataclass(frozen=True)
class FlywheelLapResult:
    """Outcome of one Evaluate -> Analyze -> Optimize -> Re-evaluate lap."""

    lap_number: int
    baseline_pass_rate: float
    post_optimization_pass_rate: float
    quality_delta: float
    baseline_clusters: tuple[IssueCluster, ...]
    remaining_clusters: tuple[IssueCluster, ...]


class QualityFlywheel:
    """Orchestrates hill-climbing evaluation laps across a DeployedAgent."""

    def __init__(self, suite: EvaluationSuite) -> None:
        self.suite = suite
        self.laps: list[FlywheelLapResult] = []

    def run_lap(
        self,
        *,
        agent: DeployedAgent,
        cases: Iterable[EvalCase],
        optimizer: Callable[[DeployedAgent, ExperimentReport], None],
    ) -> FlywheelLapResult:
        """Execute one Quality Flywheel lap and verify optimization lift."""
        lap_num = len(self.laps) + 1
        case_list = list(cases)

        baseline = self.suite.run_experiment(
            experiment_id=f"lap_{lap_num}_baseline",
            cases=case_list,
            agent=agent,
        )
        optimizer(agent, baseline)
        post = self.suite.run_experiment(
            experiment_id=f"lap_{lap_num}_post",
            cases=case_list,
            agent=agent,
        )

        result = FlywheelLapResult(
            lap_number=lap_num,
            baseline_pass_rate=baseline.pass_rate,
            post_optimization_pass_rate=post.pass_rate,
            quality_delta=round(post.pass_rate - baseline.pass_rate, 4),
            baseline_clusters=baseline.issue_clusters,
            remaining_clusters=post.issue_clusters,
        )
        self.laps.append(result)
        return result
