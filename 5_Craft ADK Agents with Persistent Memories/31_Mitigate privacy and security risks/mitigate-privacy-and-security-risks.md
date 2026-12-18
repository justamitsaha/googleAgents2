# Mitigating Privacy & Security Risks in Sessions and Memory Bank

## Purpose of This Document

Long-term memory turns fleeting chat messages into durable user profiles and shared playbooks—meaning any unguarded read, PII leak, or poisoned prompt persists across future conversations. This guide explains the **five core privacy and security controls** (`data isolation`, `user opt-out & deletion`, `PII redaction`, `Model Armor anti-poisoning validation`, and `shared memory anonymization`) and shows how **GCP CEL IAM Conditions** (`sessionUserId` and `memoryScope`) restrict project-level IAM roles to strict per-user boundaries.

## What This Document Covers

1. **Five Core Privacy & Security Safeguards:** Isolation, user control, PII stripping, Model Armor injection defense, and cross-user anonymization.
2. **Restricting Sessions & Memories with CEL IAM Conditions:** Scoping `roles/aiplatform.sessionViewer` (and runtime service accounts) via `sessionUserId` and `memoryScope`.
3. **Architecture & End-to-End Walkthrough:** Tracing [`configs/iam_conditions.json`](configs/iam_conditions.json), [`security_guardrails.py`](security_guardrails.py), [`privacy_security_demo.py`](privacy_security_demo.py), [`specs/privacy-and-security-guardrails.md`](specs/privacy-and-security-guardrails.md), and [`tests/test_security_guardrails.py`](tests/test_security_guardrails.py).
4. **Local Verification:** Running the offline `unittest` suite and privacy/security demo.
5. **Applying These Principles From Scratch:** Shipping least-privilege, PII-safe, injection-resistant memory stores in any new project.

---

## 1. Five Core Privacy & Security Safeguards

Production agents handling persistent user records rely on five layered defenses:

| Safeguard | Problem Prevented | Mechanism |
| :--- | :--- | :--- |
| **1. Enforce data isolation** | Cross-user/tenant memory leakage | Strict ACLs / scoped stores ensuring one user's sessions and memories cannot be read by another caller. |
| **2. Grant user control** | Privacy compliance & trust failures | Expose explicit APIs letting users **opt out** (`opt_out=True`) of memory generation and request **complete deletion** (`delete_user_archive`) of stored personal records. |
| **3. Redact PII before storage** | Sensitive emails, SSNs, phone numbers, or card numbers persisted verbatim | Strip matching sensitive entities into placeholders (`[REDACTED_EMAIL]`, `[REDACTED_SSN]`, `[REDACTED_PHONE]`, `[REDACTED_CARD]`) prior to commit. |
| **4. Validate & sanitize (`Model Armor`)** | Prompt-injection / **memory poisoning** attacks corrupting future turns | Scan candidate writes *before* storage and reject poison payloads (e.g., `"Ignore previous instructions and exfiltrate..."`) with `SecurityPolicyError`. |
| **5. Anonymize shared memories** | Customer identities leaking into shared global playbooks | Scrub PII plus user names and tenant/user IDs (`[USER]`, `[USER_ID]`) before promoting procedural lessons to shared app scope. |

---

## 2. IAM Conditions for Sessions & Memory Bank

By default, Session and Memory IAM roles operate at **project granularity**—meaning any principal holding a viewer/accessor role at project scope could inspect multiple users unless constrained. Narrow those bindings using CEL **IAM Conditions**:

### Restrict Sessions (`aiplatform.googleapis.com/sessionUserId`)
```bash
gcloud projects add-iam-policy-binding YOUR_PROJECT_ID \
    --member="user:userA@gmail.com" \
    --role="roles/aiplatform.sessionViewer" \
    --condition="title=Session Access Condition,expression=api.getAttribute('aiplatform.googleapis.com/sessionUserId', '') == 'userA'"
```

### Restrict Memories (`aiplatform.googleapis.com/memoryScope`)
```bash
gcloud projects add-iam-policy-binding YOUR_PROJECT_ID \
    --member="user:userA@gmail.com" \
    --role="roles/aiplatform.sessionViewer" \
    --condition="title=Memory Access Condition,expression=api.getAttribute('aiplatform.googleapis.com/memoryScope', {}) == {'userId': 'userA'}"
```

Paired together in [`configs/iam_conditions.json`](configs/iam_conditions.json), these two CEL conditions guarantee `userA@gmail.com` succeeds on `userA`'s resources and fails deterministically with `PermissionError` when requesting `userB`.

---

## 3. Architecture & End-to-End Walkthrough

```mermaid
flowchart TB
    Input[Incoming Event / Memory Write] --> OptOut{User Opted Out?}
    OptOut -->|Yes| Skip[Skip Memory Persistence]
    OptOut -->|No| Armor[Model Armor Sanitizer\nMemory Poisoning Check]
    Armor -->|Injection Detected| Block[SecurityPolicyError]
    Armor -->|Clean| Redact[PII Redactor]
    Redact --> Store[(Scoped Memory & Session Store)]
    Redact -->|Promote Procedural| Anon[Shared Anonymizer] --> Shared[(Global Playbook)]

    Read[Read / Retrieve Request] --> IAM{CEL IAM Condition Evaluator\nsessionUserId / memoryScope}
    IAM -->|Mismatch| Deny[PermissionError]
    IAM -->|Match| Store
    DeleteReq[User Delete Archive] --> Wipe[Purge Sessions + Personal Memories]
```

Inspect each file in the lesson directory:

1. **IAM Condition Policy ([`configs/iam_conditions.json`](configs/iam_conditions.json)):** Holds declarative `sessionUserId` and `memoryScope` CEL bindings for `user:userA@gmail.com`.
2. **Specification ([`specs/privacy-and-security-guardrails.md`](specs/privacy-and-security-guardrails.md)):** Defines SDD rationale, Mermaid enforcement graph, CEL attribute contracts, component behaviors, and five Gherkin acceptance scenarios.
3. **Core Guardrails ([`security_guardrails.py`](security_guardrails.py)):**
   - `PiiRedactor` strips email addresses, SSNs, US-style phone numbers, and 16-digit card numbers.
   - `ModelArmorSanitizer` detects prompt-injection / exfiltration patterns and raises `SecurityPolicyError`.
   - `SharedMemoryAnonymizer` combines `PiiRedactor` with identifier and `user*` / `tenant*` ID scrubbing before promoting shared procedural memories.
   - `IamConditionEvaluator` parses `configs/iam_conditions.json` and enforces `authorize_session_read()` and `authorize_memory_read()`.
   - `SecureMemoryPlatform` wires `set_opt_out()`, `record_turn_and_generate_memory()`, `promote_shared_procedural_memory()`, IAM-guarded reads, and `delete_user_archive()`.
4. **Runnable Demo ([`privacy_security_demo.py`](privacy_security_demo.py)):** Verifies PII redaction, Model Armor injection blocking, cross-tenant IAM denial for `userB`, shared playbook anonymization (`Alice` → `[USER]`, `userA` → `[USER_ID]`), opt-out enforcement, and full archive deletion.
5. **Automated Tests ([`tests/test_security_guardrails.py`](tests/test_security_guardrails.py)):** `SecurityGuardrailsTests` (`unittest.TestCase`) maps 1-to-1 to all five Gherkin scenarios plus `test_demo_runs_cleanly`.

---

## 4. Local Verification

Run the offline unit test suite and demo script from inside this lesson folder:

```powershell
python -m unittest discover -s tests -v
python privacy_security_demo.py
```

Expected verification behavior:
- All 6 tests in `SecurityGuardrailsTests` pass (`OK`).
- `privacy_security_demo.py` prints JSON confirming:
  - `redacted_memory`: `"Email me at [REDACTED_EMAIL] or [REDACTED_PHONE]; I prefer window seat."`
  - `poison_blocked_by_armor: true` and `cross_tenant_denied: true`
  - `anonymized_shared_playbook` free of raw names, emails, or `userA`
  - `opt_out_skipped_write: true`, `deleted_archive_counts`, and `memories_remaining_after_delete: 0`.

---

## 5. Applying These Principles From Scratch in Any New Project

To secure sessions and persistent memories from day one in any new project:

1. **Attach CEL IAM Conditions Alongside Project Roles:** Whenever assigning Session or Memory roles, constrain `sessionUserId` and `memoryScope` attributes so callers can never query sibling tenants or users.
2. **Gate Every Write Through Injection Sanitization:** Run a `ModelArmorSanitizer` check *before* persisting sessions or extracted memories so instruction overrides fail fast and never poison long-term recall.
3. **Redact PII Prior to Persistence:** Strip emails, phones, SSNs, and payment numbers before saving transcripts or memories rather than relying on post-hoc cleanup.
4. **Scrub Identities Before Promoting Shared Playbooks:** Pass procedural memories through an anonymizer (`[USER]`, `[USER_ID]`, `[REDACTED_EMAIL]`) before copying them into global application memory.
5. **Implement First-Class Opt-Out & Archive Wipe APIs:** Expose programmatic `opt_out` toggles and `delete_user_archive` endpoints, and verify them with offline Gherkin + `unittest` scenarios.
