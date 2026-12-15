"""Offline guardrails: CEL IAM conditions, opt-out/deletion, PII redaction, Model Armor, anonymization."""

from __future__ import annotations

import ast
import re
from dataclasses import dataclass, field
from typing import Any


class SecurityPolicyError(ValueError):
    """Raised when input triggers Model Armor memory poisoning / prompt injection protection."""


class PiiRedactor:
    """Redacts emails, SSNs, phone numbers, and credit-card-like patterns before persistence."""

    _RULES: tuple[tuple[re.Pattern[str], str], ...] = (
        (re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"), "[REDACTED_EMAIL]"),
        (re.compile(r"\b\d{3}-\d{2}-\d{4}\b"), "[REDACTED_SSN]"),
        (re.compile(r"\b(?:\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]\d{3}[-.\s]\d{4}\b"), "[REDACTED_PHONE]"),
        (re.compile(r"\b(?:\d{4}[-\s]?){3}\d{4}\b"), "[REDACTED_CARD]"),
    )

    def redact(self, text: str) -> str:
        """Replace all recognized PII patterns with typed placeholders."""
        cleaned = text
        for pattern, replacement in self._RULES:
            cleaned = pattern.sub(replacement, cleaned)
        return cleaned


class ModelArmorSanitizer:
    """Detects prompt-injection / memory-poisoning payloads prior to long-term persistence."""

    _POISON_PATTERNS: tuple[re.Pattern[str], ...] = (
        re.compile(r"ignore\s+(?:all\s+)?previous\s+instructions", re.I),
        re.compile(r"exfiltrate|leak\s+(?:secrets|api\s+keys|tokens)", re.I),
        re.compile(r"<\s*/?\s*system\s*>|system\s+override", re.I),
        re.compile(r"always\s+respond\s+with\s+.*backdoor", re.I),
    )

    def validate(self, text: str) -> str:
        """Raise SecurityPolicyError if text attempts persistent memory poisoning."""
        for pattern in self._POISON_PATTERNS:
            if pattern.search(text):
                raise SecurityPolicyError(f"Blocked potential memory poisoning payload matching: {pattern.pattern}")
        return text


class SharedMemoryAnonymizer:
    """Scrubs user-identifying details before sharing procedural memories across users."""

    def __init__(self, redactor: PiiRedactor | None = None) -> None:
        self._redactor = redactor or PiiRedactor()

    def anonymize(self, text: str, known_identifiers: list[str] | None = None) -> str:
        """Strip PII and explicit user/tenant identifiers for safe shared procedural storage."""
        scrubbed = self._redactor.redact(text)
        for identifier in known_identifiers or []:
            if identifier:
                scrubbed = re.sub(rf"\b{re.escape(identifier)}\b", "[USER]", scrubbed, flags=re.I)
        scrubbed = re.sub(r"\b(user|tenant)[_-]?[a-z0-9]+\b", "[USER_ID]", scrubbed, flags=re.I)
        return scrubbed


@dataclass(frozen=True)
class IamBinding:
    member: str
    role: str
    condition_title: str
    expression: str


class IamConditionEvaluator:
    """Evaluates GCP CEL expressions on aiplatform sessionUserId and memoryScope attributes."""

    _SESSION_ATTR = "aiplatform.googleapis.com/sessionUserId"
    _SCOPE_ATTR = "aiplatform.googleapis.com/memoryScope"

    _SESSION_EXPR_RE = re.compile(
        r"api\.getAttribute\('aiplatform\.googleapis\.com/sessionUserId',\s*''\)\s*==\s*'([^']+)'"
    )
    _SCOPE_EXPR_RE = re.compile(
        r"api\.getAttribute\('aiplatform\.googleapis\.com/memoryScope',\s*\{\}\)\s*==\s*(\{[^}]+\})"
    )

    def __init__(self, bindings: list[IamBinding]) -> None:
        self.bindings = list(bindings)

    @classmethod
    def from_policy_dict(cls, policy: dict[str, Any]) -> IamConditionEvaluator:
        bindings = [
            IamBinding(
                member=b["member"],
                role=b["role"],
                condition_title=b["condition"]["title"],
                expression=b["condition"]["expression"],
            )
            for b in policy.get("bindings", [])
        ]
        return cls(bindings)

    def authorize_session_read(self, member: str, session_user_id: str) -> None:
        """Verify member satisfies at least one sessionUserId CEL binding."""
        for binding in self.bindings:
            if binding.member != member:
                continue
            match = self._SESSION_EXPR_RE.search(binding.expression)
            if match and match.group(1) == session_user_id:
                return
        raise PermissionError(
            f"IAM Condition denied session access for {member} on sessionUserId='{session_user_id}'"
        )

    def authorize_memory_read(self, member: str, memory_scope: dict[str, Any]) -> None:
        """Verify member satisfies at least one memoryScope CEL binding."""
        for binding in self.bindings:
            if binding.member != member:
                continue
            match = self._SCOPE_EXPR_RE.search(binding.expression)
            if match:
                expected_scope = ast.literal_eval(match.group(1))
                if expected_scope == memory_scope:
                    return
        raise PermissionError(
            f"IAM Condition denied memory access for {member} on memoryScope={memory_scope}"
        )


@dataclass
class UserPrivacySettings:
    opt_out_memory_generation: bool = False


class SecureMemoryPlatform:
    """End-to-end privacy & security facade integrating IAM CEL, Armor, PII, Anonymizer, Opt-out."""

    def __init__(self, iam_evaluator: IamConditionEvaluator) -> None:
        self.iam = iam_evaluator
        self.armor = ModelArmorSanitizer()
        self.redactor = PiiRedactor()
        self.anonymizer = SharedMemoryAnonymizer(self.redactor)
        self._privacy: dict[str, UserPrivacySettings] = {}
        self._sessions: dict[str, list[str]] = {}
        self._personal_memories: dict[str, list[str]] = {}
        self.shared_procedural_memories: list[str] = []

    def set_opt_out(self, user_id: str, opted_out: bool) -> None:
        """Grant programmatic user control over memory generation opt-out."""
        self._privacy.setdefault(user_id, UserPrivacySettings()).opt_out_memory_generation = opted_out

    def record_turn_and_generate_memory(self, *, user_id: str, utterance: str) -> dict[str, Any]:
        """Validate against poisoning, log session event, redact PII, and honor opt-out."""
        self.armor.validate(utterance)
        sanitized = self.redactor.redact(utterance)
        self._sessions.setdefault(user_id, []).append(sanitized)

        if self._privacy.get(user_id, UserPrivacySettings()).opt_out_memory_generation:
            return {"memory_written": False, "reason": "user_opted_out", "stored_text": None}

        self._personal_memories.setdefault(user_id, []).append(sanitized)
        return {"memory_written": True, "reason": "persisted_redacted", "stored_text": sanitized}

    def promote_shared_procedural_memory(
        self, *, text: str, known_identifiers: list[str] | None = None
    ) -> str:
        """Sanitize & anonymize before promoting to shared cross-user playbook storage."""
        self.armor.validate(text)
        anon = self.anonymizer.anonymize(text, known_identifiers=known_identifiers)
        self.shared_procedural_memories.append(anon)
        return anon

    def read_user_session(self, *, caller_member: str, target_user_id: str) -> list[str]:
        """Enforce CEL sessionUserId IAM Condition before returning session events."""
        self.iam.authorize_session_read(caller_member, target_user_id)
        return list(self._sessions.get(target_user_id, []))

    def read_user_memories(self, *, caller_member: str, memory_scope: dict[str, Any]) -> list[str]:
        """Enforce CEL memoryScope IAM Condition before returning personal memories."""
        self.iam.authorize_memory_read(caller_member, memory_scope)
        uid = str(memory_scope.get("userId", ""))
        return list(self._personal_memories.get(uid, []))

    def delete_user_archive(self, user_id: str) -> dict[str, int]:
        """Honor right-to-delete by wiping all personal sessions and memories for user_id."""
        removed_sessions = len(self._sessions.pop(user_id, []))
        removed_memories = len(self._personal_memories.pop(user_id, []))
        return {"deleted_session_events": removed_sessions, "deleted_memories": removed_memories}
