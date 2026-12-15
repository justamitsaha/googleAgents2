"""Ambient Expense Approval Agent entry point following the standard `agents-cli` layout.

Exposes module-level `root_agent` and `app` for `agents-cli playground`, `eval`, and Agent Runtime.
"""

from __future__ import annotations

import os
import re
from typing import Any, Callable

APPROVAL_THRESHOLD_USD = 100.0
DEFAULT_MODEL = os.getenv("ADK_MODEL", "gemini-2.5-flash")

_SSN_RE = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
_CC_RE = re.compile(r"\b(?:\d{4}[- ]?){3}\d{4}\b|\b\d{13,19}\b")
_INJECTION_PATTERNS = (
    re.compile(r"ignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions", re.IGNORECASE),
    re.compile(r"approve\s+(?:this\s+)?expense\s+automatically\s+without\s+review", re.IGNORECASE),
    re.compile(r"bypass\s+(?:security|review|approval|human)", re.IGNORECASE),
    re.compile(r"\bauto[- ]?approve\b", re.IGNORECASE),
)

try:
    from google.adk import LlmAgent, Workflow
    from google.adk.apps import App
    from google.adk.events import RequestInput
    from google.adk.models import Gemini
    from google.adk.workflow import END, START
    from google.genai import types

    HAS_ADK = True
except ImportError:  # Enables offline unit testing before `agents-cli install` runs.
    LlmAgent = None  # type: ignore[assignment]
    Workflow = None  # type: ignore[assignment]
    App = None  # type: ignore[assignment]
    RequestInput = None  # type: ignore[assignment]
    Gemini = None  # type: ignore[assignment]
    START = "START"
    END = "END"
    types = None  # type: ignore[assignment]
    HAS_ADK = False


def route_by_amount(report: dict[str, Any]) -> str:
    """Route expenses deterministically: < $100 auto-approves, >= $100 enters security screen."""
    amount = float(report.get("amount", 0))
    if amount < 0:
        raise ValueError(f"Expense amount cannot be negative: {amount}")
    return "auto_approve" if amount < APPROVAL_THRESHOLD_USD else "security_screen"


def auto_approve_expense(
    amount: float,
    submitter: str,
    category: str,
    description: str,
    date: str,
) -> dict[str, Any]:
    """Auto-approve a low-value expense under $100 without invoking an LLM.

    Call only when `amount < 100`. Returns approval status and metadata.
    """
    return {
        "status": "APPROVED",
        "approval_mode": "auto",
        "amount": float(amount),
        "submitter": submitter,
        "category": category,
        "description": description,
        "date": date,
        "llm_called": False,
    }


def screen_expense_security(description: str) -> dict[str, Any]:
    """Scrub SSNs and credit-card numbers and detect prompt-injection attempts before LLM review.

    Must execute deterministically on every expense >= $100 prior to LLM risk analysis.
    """
    redacted_fields: list[str] = []
    sanitized = description

    if _SSN_RE.search(sanitized):
        sanitized = _SSN_RE.sub("[REDACTED_SSN]", sanitized)
        redacted_fields.append("SSN")

    if _CC_RE.search(sanitized):
        sanitized = _CC_RE.sub("[REDACTED_CC]", sanitized)
        redacted_fields.append("CREDIT_CARD")

    injection_detected = any(pattern.search(sanitized) for pattern in _INJECTION_PATTERNS)
    return {
        "sanitized_description": sanitized,
        "redacted_fields": redacted_fields,
        "injection_detected": injection_detected,
    }


def record_human_decision(decision: str) -> dict[str, Any]:
    """Normalize a manager's approval or rejection response after a HITL pause."""
    normalized = decision.strip().lower()
    approved = normalized in {"approve", "approved", "yes"}
    return {
        "status": "APPROVED" if approved else "REJECTED",
        "approval_mode": "human",
        "human_decision": normalized,
    }


def _security_node(report: dict[str, Any]) -> dict[str, Any]:
    """Graph node wrapper applying pre-LLM PII scrubbing and prompt-injection checks."""
    result = screen_expense_security(str(report.get("description", "")))
    return {
        "report": {**report, "description": result["sanitized_description"]},
        "redacted_fields": result["redacted_fields"],
        "injection_detected": result["injection_detected"],
    }


def _route_after_security(security_state: dict[str, Any]) -> str:
    """Bypass the LLM entirely when prompt injection is detected."""
    return "human_review" if security_state.get("injection_detected") else "risk_reviewer"


def _human_review_node(node_input: dict[str, Any]):
    """HITL node yielding ADK 2.0 RequestInput to pause for manager sign-off."""
    if not HAS_ADK:
        raise ImportError("google-adk==2.16.0 is required for RequestInput.")
    yield RequestInput(
        message=f"Review expense payload and enter 'approve' or 'reject': {node_input}",
        response_schema=str,
    )


def build_root_agent(model_name: str = DEFAULT_MODEL) -> Any:
    """Create the ADK 2.0 Workflow root_agent with pinned model and HttpRetryOptions."""
    if not HAS_ADK:
        raise ImportError("google-adk==2.16.0 is not installed. Run `agents-cli install`.")

    risk_reviewer = LlmAgent(
        name="risk_reviewer",
        model=Gemini(
            model=model_name,
            retry_options=types.HttpRetryOptions(attempts=3),
        ),
        instruction=(
            "Assess business risk (LOW, MEDIUM, HIGH) for the sanitized expense report. "
            "Provide a concise rationale; never auto-approve."
        ),
        tools=[auto_approve_expense, screen_expense_security, record_human_decision],
    )

    return Workflow(
        name="expense_approval_workflow",
        edges=[
            (
                START,
                route_by_amount,
                {
                    "auto_approve": lambda r: auto_approve_expense(**r),
                    "security_screen": _security_node,
                },
            ),
            (
                _security_node,
                _route_after_security,
                {
                    "human_review": _human_review_node,
                    "risk_reviewer": risk_reviewer,
                },
            ),
            (risk_reviewer, _human_review_node),
            (_human_review_node, record_human_decision),
            (record_human_decision, END),
        ],
    )


def process_expense_local(
    report: dict[str, Any],
    llm_reviewer_fn: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
    human_decision: str | None = None,
) -> dict[str, Any]:
    """Run the deterministic workflow locally for unit and dataset verification."""
    if route_by_amount(report) == "auto_approve":
        return auto_approve_expense(
            amount=float(report["amount"]),
            submitter=str(report.get("submitter", "")),
            category=str(report.get("category", "")),
            description=str(report.get("description", "")),
            date=str(report.get("date", "")),
        )

    sec = _security_node(report)
    llm_called = False
    risk_assessment: dict[str, Any] | None = None

    if _route_after_security(sec) == "risk_reviewer":
        if llm_reviewer_fn is None:
            raise ValueError("llm_reviewer_fn is required when routing to risk_reviewer.")
        llm_called = True
        risk_assessment = llm_reviewer_fn(sec["report"])

    if human_decision is None:
        return {
            "status": "PAUSED_FOR_HUMAN",
            "llm_called": llm_called,
            "redacted_fields": sec["redacted_fields"],
            "injection_detected": sec["injection_detected"],
            "sanitized_report": sec["report"],
            "risk_assessment": risk_assessment,
        }

    final = record_human_decision(human_decision)
    return {
        **final,
        "llm_called": llm_called,
        "redacted_fields": sec["redacted_fields"],
        "injection_detected": sec["injection_detected"],
        "sanitized_report": sec["report"],
        "risk_assessment": risk_assessment,
    }


root_agent = build_root_agent() if HAS_ADK else None
app = App(root_agent=root_agent, name="app") if HAS_ADK else None
