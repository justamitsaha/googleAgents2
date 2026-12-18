# Securing and Hardening Agents for Production

## Purpose of This Document

An agent prototype that works in development with open network access (`*`) and manual inspection is not ready for production. Without strict data containment, safe update mechanics, and execution audit logs, a single misconfigured `PATCH` request can wipe mounted data sources, a failed Long-Running Operation can slip past unchecked, or an incident reviewer may be unable to explain *why* the agent reached a decision.

**The purpose of this document** is to explain the **security containment model** behind Managed Agents, how to harden `base_environment` safely using **REST `PATCH`** without falling into two common pitfalls, and what **defensive operational habits** (`.result()`, platform limits, `usage` telemetry, and parsed step audit logs) make production agents trustworthy.

### What This Document Covers
1. **Security Model & Four Containment Guarantees**: How IAM, P4SA, and an isolated sandbox eliminate standing project access.
2. **Production Hardening via REST `PATCH`**: Why `update_mask=base_environment` requires resending `sources`, plus the current-release `INVALID_ARGUMENT` gotcha.
3. **Platform Limits & Defensive Habits**: Enforcing identifier/page bounds, `.result()` error checks, `usage` logging, and decision-provenance audit trails.
4. **End-to-End Walkthrough of the Reference Implementation**: Connecting [`hardening_and_ops.py`](hardening_and_ops.py), [`cymbal_hardening_demo.py`](cymbal_hardening_demo.py), and [`tests/test_production_hardening.py`](tests/test_production_hardening.py).
5. **Local Verification**: Running the offline hardening tests and demo.
6. **Applying These Principles From Scratch in Any New Project**: A practical checklist for securing and operating production agents.

---

## 1. Security Model & Four Containment Guarantees

The foundational security rule is simple: **personal credentials never enter the sandbox where the agent executes code.**

### Three Enforcement Layers
1. **IAM:** `aiplatform.user` permits callers to run interactions; `aiplatform.admin` is required to create, update, or delete agent configurations.
2. **Platform service account (P4SA):** Reads mounted data and skills using downscoped tokens limited strictly to each configured source.
3. **Isolated sandbox:** Executes code inside a container that holds **no standing project access**.

### Four Containment Guarantees
- **No standing project access:** Code inside the sandbox cannot browse unmounted buckets, repositories, or files.
- **Per-source tokens:** Mounting `gs://cymbal-sales` issues a token scoped only to that source and grants **zero** access to `gs://cymbal-hr`.
- **Empty default allowlist:** Outbound network traffic is blocked until domains are explicitly approved.
- **Endpoint-bound MCP auth:** MCP auth headers are sent only to their declared endpoint URL.

---

## 2. Production Hardening via REST `PATCH`

```mermaid
flowchart TD
    DEV["Dev Agent (allowlist: '*')"] --> PATCH["REST PATCH ?update_mask=base_environment (Resend existing sources + new allowlist)"]
    PATCH --> CHECK{"Current release supports domain-level allowlist?"}
    CHECK -->|"No (current release)"| ERR["Returns INVALID_ARGUMENT for non-'*' domains"]
    CHECK -->|"Yes (target prod)"| PROD["Hardened Agent (*.cymbal.example)"]
    PROD --> RUN["Run + Result Accessor (.result())"]
    RUN --> AUDIT["Persist usage telemetry + parsed tool-observation steps"]
```

Updating an existing agent's environment is **REST-only** via `PATCH .../agents/<id>?update_mask=base_environment`:

```json
PATCH .../agents/cymbal-merch-analyst?update_mask=base_environment
{
  "name": "cymbal-merch-analyst",
  "base_environment": {
    "type": "remote",
    "sources": [ ... ],
    "network": {"allowlist": [{"domain": "*.cymbal.example"}]}
  }
}
```

### Two Hardening Gotchas to Watch For
1. **Always resend existing `sources`:** Under `update_mask=base_environment`, the payload **replaces** the entire `base_environment` object. If you send only the new `network.allowlist` and omit `sources`, all previously mounted buckets and skills are wiped.
2. **Current-release wildcard limitation:** Domain-level allowlisting (such as `*.cymbal.example`) is the target production pattern, **but the current platform release accepts only `{"domain": "*"}`** and rejects specific hostnames with `INVALID_ARGUMENT`. Build your config pipeline to support domain allowlists cleanly while guarding for this release constraint.

---

## 3. Platform Limits & Defensive Operations

Production reliability depends on four defensive engineering habits:

- **Design within platform bounds:** Validate agent identifier length (`<= 63` characters, lowercase alphanumeric/hyphens) and paginate `list` calls within max `page_size` (`<= 100`).
- **Always use the result accessor (`.result()`):** On asynchronous creation/update handles, call `.result()` so failures raise an exception immediately instead of handing downstream code a half-formed object.
- **Log `usage` on every run:** Record `input_tokens`, `output_tokens`, `thought_tokens`, and latency for cost attribution and latency alerting.
- **Persist parsed step streams for auditability:** Save tool observations (`function_result`) alongside the final answer so compliance or debugging teams can always answer *"Why did the agent decide this?"*

---

## 4. End-to-End Walkthrough of the Reference Implementation

This lesson folder models containment, REST `PATCH` edge cases, platform limits, and audit records offline:

1. **Hardening & Operations Module ([`hardening_and_ops.py`](hardening_and_ops.py)):**
   - `SourceScopedReader` issues per-source tokens strictly for mounted `gcs` buckets and raises `ContainmentError` on any unmounted bucket (e.g., `gs://cymbal-hr`).
   - `HardenedAgentService` enforces `MAX_AGENT_ID_LENGTH = 63` and `MAX_LIST_PAGE_SIZE = 100`, models `patch_base_environment()` wiping omitted `sources`, and toggles `allow_specific_domains` (`False` raises `InvalidArgumentError` with `INVALID_ARGUMENT` on `*.cymbal.example`; `True` allows it).
   - `OperationHandle.result()` raises `OperationFailedError` when an operation finishes `done=True` with an error.
   - `build_audit_record()` extracts `function_result` observations, reverse-scans `model_output` for `final_answer`, and bundles `usage` + `latency_ms` into `AuditRecord`.
2. **Hardening Demo ([`cymbal_hardening_demo.py`](cymbal_hardening_demo.py)):**
   - Contrasts `allow_specific_domains=False` (current-release `INVALID_ARGUMENT`) against `allow_specific_domains=True` (hardened `*.cymbal.example` preserving `sources`), reads `gs://cymbal-sales` via a scoped token, and builds an `AuditRecord`.
3. **1-to-1 Gherkin Verification ([`tests/test_production_hardening.py`](tests/test_production_hardening.py) & [`specs/production-hardening.md`](specs/production-hardening.md)):**
   - Tests per-source containment, `PATCH` source preservation, `INVALID_ARGUMENT` domain behavior, `id` length + `list` pagination limits, `.result()` error handling, and `AuditRecord` provenance.

---

## 5. Local Verification

From this lesson directory, run the offline unit tests and hardening demo:
- **Run all 6 tests:** `python -m unittest discover -s tests -v`
- **Run the hardening & audit demo:** `python cymbal_hardening_demo.py`

---

## 6. Applying These Principles From Scratch in Any New Project

Before promoting any agent project from dev to production, put these five safeguards in place:

1. **Wrap `PATCH` updates in a read-modify-write helper:** Never send a partial `base_environment` update directly—read the current `sources` first (or load the full canonical config file) so `update_mask=base_environment` never wipes mounts.
2. **Keep a pre-flight validator for platform limits:** Validate `agent_id` format/length (`<= 63`), `page_size` (`<= 100`), and environment allowlist support in CI before touching live APIs.
3. **Enforce `.result()` (never ignore LRO errors):** Standardize all control-plane calls on a wrapper that raises on operation errors instead of returning `None` or partial records.
4. **Emit one structured `AuditRecord` per production run:** Persist `run_id`, latency, token `usage`, `tool_observations`, and `final_answer` to your logging/audit store so every decision has full provenance.
5. **Verify containment rules with negative tests:** Write offline unit tests proving that unmounted buckets, unauthorized roles, and oversized identifiers fail cleanly with explicit security/validation errors.
