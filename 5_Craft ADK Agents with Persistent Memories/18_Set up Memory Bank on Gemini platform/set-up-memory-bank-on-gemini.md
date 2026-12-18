# Setting Up Memory Bank on Gemini Platform

## Purpose of This Document

While creating a Memory Bank instance on Vertex AI takes only one API call, running it safely in production depends on getting **access control (IAM)**, **model selection**, **topic filtering**, **revision consolidation**, and **TTL expiration** right from day one. This guide explains *how* a `memory_bank_config` governs every memory generated and retrieved, and *why* custom service accounts, few-shot examples, and revision windows prevent noisy or unguarded memory growth.

## What This Document Covers

1. **Provisioning a Memory Bank & Managing IAM Permissions:** Instantiating an Agent Engine with `memory_bank_config` and enforcing `aiplatform.memories.generate` / `aiplatform.memories.retrieve`.
2. **Deep Dive Into `memory_bank_config` Rules:** Model selection (`generation_config`, `similarity_search_config`), `ttl_config`, `disable_memory_revisions`, and `customization_configs`.
3. **Topic Whitelists, Perspective Formatting & Consolidation:** Filtering with managed/custom topics, first- vs. third-person phrasing, and `ADD` / `UPDATE` / `DELETE` transitions.
4. **Architecture & End-to-End Walkthrough:** Connecting the concepts to [`configs/memory_bank_config.json`](configs/memory_bank_config.json), [`memory_bank_setup.py`](memory_bank_setup.py), [`memory_bank_setup_demo.py`](memory_bank_setup_demo.py), [`specs/memory-bank-setup.md`](specs/memory-bank-setup.md), and [`tests/test_memory_bank_setup.py`](tests/test_memory_bank_setup.py).
5. **Local Verification:** Running the offline `unittest` suite and setup demo.
6. **Applying These Principles From Scratch:** Provisioning reproducible, least-privilege Memory Bank configurations in any new project.

---

## 1. Provisioning a Memory Bank & Managing IAM Permissions

A Memory Bank lives inside a Vertex AI Agent Engine resource (`context_spec.memory_bank_config`). Creating one returns a resource name whose trailing path segment serves as the `memory_bank_id`:

```python
import vertexai

client = vertexai.Client(project="PROJECT_ID", location="LOCATION")
memory_bank = client.agent_engines.create(
    config={"context_spec": {"memory_bank_config": memory_bank_config}}
)
resource_name = memory_bank.api_resource.name
memory_bank_id = resource_name.split("/")[-1]
```

### IAM Least-Privilege Rules
- **Default Agent Runtime service agent:** Pre-authorized with all required Memory Bank permissions automatically.
- **Custom service accounts:** Blocked by default until explicitly granted both permissions below:
  - `aiplatform.memories.generate` — extract, consolidate, and write memories.
  - `aiplatform.memories.retrieve` — search and read persisted memories.

Checking IAM deterministically at the boundary ensures unauthorized services fail with an explicit `PermissionError` naming the missing permission.

---

## 2. Configuration Rules Inside `memory_bank_config`

All configuration blocks are optional; explicit values override safe platform defaults:

| Config Key | Purpose | Example / Default in This Lesson |
| :--- | :--- | :--- |
| `generation_config` | LLM performing extraction and consolidation | `gemini-2.5-flash` |
| `similarity_search_config` | Embedding model used for candidate matching and search | `text-embedding-005` |
| `ttl_config` | Sets `memory_revision_default_ttl`; expired records are hidden and purged; omitted = never expires automatically | `"31536000s"` (365 days) |
| `disable_memory_revisions` | Controls whether prior `MemoryRevision` snapshots are preserved | `false` (default) |
| `customization_configs` | Array holding `memory_topics`, `generate_memories_examples`, `enable_third_person_memories`, and `consolidation_config` | Enabled with 4 managed topics in [`configs/memory_bank_config.json`](configs/memory_bank_config.json) |

---

## 3. Topic Filtering, Perspective & Revision Consolidation

Inside `customization_configs`, four settings determine *what* gets stored and *how* it evolves over time:

1. **`memory_topics` (Allowlist Filter):**
   When configured, only conversation signals matching your listed topics are saved; unrelated small talk (such as weather comments) is ignored. Four managed topics exist out of the box:
   - `USER_PERSONAL_INFO` (e.g., `"My name is Maya"`)
   - `USER_PREFERENCES` (e.g., `"I prefer a window seat"`)
   - `KEY_CONVERSATION_DETAILS` (e.g., completed booking milestones)
   - `EXPLICIT_INSTRUCTIONS` (e.g., `"Remember: ..."` or `"Forget my seat preference"`)
   You can also define custom topics (`{"custom_memory_topic": "project_stack"}`).
2. **`generate_memories_examples` (Few-Shot Guidance):**
   Pairs of sample `conversation -> extracted_memory` strings. Optional for managed topics, but strongly recommended so custom topics extract consistent structure.
3. **`enable_third_person_memories`:**
   - `false` *(default)*: first-person phrasing (`"I prefer a window seat on flights"`).
   - `true`: third-person phrasing (`"User prefers a window seat on flights"`).
4. **`consolidation_config.revisions_per_candidate_count`:**
   Sets how many historical `MemoryRevision` records *(default `1`)* the consolidator inspects when deciding whether new input triggers:
   - **`ADD`:** Brand-new memory candidate created.
   - **`UPDATE`:** Existing candidate refined (such as window seat → aisle seat), creating a new revision.
   - **`DELETE`:** Candidate tombstoned (for instance `"Forget my seat preference"`), excluding it from future `retrieve_memories()` calls.

---

## 4. Architecture & End-to-End Walkthrough

```mermaid
flowchart TB
    Cfg[configs/memory_bank_config.json\ngeneration + similarity + ttl + customization] --> Create[vertexai.Client.agent_engines.create]
    Create --> MB[Memory Bank Instance\nresource name + memory_bank_id]

    Caller[Caller Identity\nDefault Runtime Agent OR Custom SA] --> IAM{IAM Check\ngenerate / retrieve}
    IAM -->|missing permission| Deny[PermissionError]
    IAM -->|authorized| Filter[Topic Filter + Few-Shots\n& First/Third-Person Format]
    Filter -->|topic mismatch| Drop[Ignore Unmatched Content]
    Filter -->|topic match| Cons{Consolidate against\nrevisions_per_candidate_count}
    Cons -->|new topic| Add[ADD MemoryRevision]
    Cons -->|refined fact| Upd[UPDATE MemoryRevision]
    Cons -->|forget / invalidated| Del[DELETE / Tombstone]
    Add & Upd --> TTL{TTL Expired?}
    TTL -->|yes| Purge[Hidden & Purged]
    TTL -->|no| Ret[Similarity Search Retrieve]
```

Walk through the lesson files alongside the flow diagram:

1. **Configuration Asset ([`configs/memory_bank_config.json`](configs/memory_bank_config.json)):** Declarative JSON pinning `gemini-2.5-flash`, `text-embedding-005`, `"31536000s"` TTL, all four managed topics, `revisions_per_candidate_count: 1`, `enable_third_person_memories: false`, and `disable_memory_revisions: false`.
2. **Specification ([`specs/memory-bank-setup.md`](specs/memory-bank-setup.md)):** Defines the SDD background, Mermaid diagram, pinned defaults, component contracts, and five Gherkin scenarios.
3. **Core Implementation ([`memory_bank_setup.py`](memory_bank_setup.py)):**
   - `ServiceIdentity` enforces `PERM_GENERATE` (`aiplatform.memories.generate`) and `PERM_RETRIEVE` (`aiplatform.memories.retrieve`), allowing `is_default_runtime_agent=True` automatically.
   - `MemoryBankConfig.from_dict()` resolves `{PROJECT}` / `{LOCATION}`, validates `MANAGED_MEMORY_TOPICS`, parses `<int>s` TTL strings via `parse_ttl_seconds()`, and enforces `revisions_per_candidate_count >= 1`.
   - `MemoryBankInstance` implements topic-filtered extraction, first-/third-person formatting, revisioned `ADD -> UPDATE -> DELETE` consolidation, deletion filtering, and deterministic timestamp expiration (`_purge_expired()`).
   - `VertexAiClient.agent_engines.create()` mirrors the real Vertex AI setup API offline.
4. **Runnable Demo ([`memory_bank_setup_demo.py`](memory_bank_setup_demo.py)):** Loads [`configs/memory_bank_config.json`](configs/memory_bank_config.json), verifies an unpermitted custom service account is blocked while an authorized account executes `ADD -> UPDATE -> DELETE`, and confirms 365-day TTL expiration purges old records.
5. **Automated Tests ([`tests/test_memory_bank_setup.py`](tests/test_memory_bank_setup.py)):** `MemoryBankSetupTests` (`unittest.TestCase`) maps 1-to-1 to all five Gherkin scenarios plus `test_demo_runs_cleanly`.

---

## 5. Local Verification

Run the offline unit test suite and setup demo from inside this lesson directory:

```powershell
python -m unittest discover -s tests -v
python memory_bank_setup_demo.py
```

Expected verification behavior:
- All 6 tests in `MemoryBankSetupTests` pass (`OK`).
- `memory_bank_setup_demo.py` outputs JSON showing:
  - `resource_name` and trailing `memory_bank_id`
  - `generation_model` (`gemini-2.5-flash`) and `embedding_model` (`text-embedding-005`)
  - `unauth_sa_blocked: true`
  - `consolidation_ops: ["ADD", "UPDATE", "DELETE"]`
  - `active_before_ttl` containing `"I prefer a aisle seat on flights"` (`revisions: 2`) while `active_after_delete: []` and `active_after_ttl_expiry: []`.

---

## 6. Applying These Principles From Scratch in Any New Project

When configuring Memory Bank for any new Vertex AI / ADK agent project:

1. **Externalize Settings in `configs/memory_bank_config.json`:** Keep generation model, embedding model, TTL, and topic lists in version-controlled config rather than inline code dictionaries.
2. **Scope Custom Service Accounts Strictly:** Use the default runtime service agent where appropriate, and grant only `aiplatform.memories.generate` and `aiplatform.memories.retrieve` to custom workers.
3. **Restrict Noise Early with `memory_topics`:** Choose only the managed topics you actually retrieve plus custom topics accompanied by `generate_memories_examples` few-shots.
4. **Decide Upfront on Retention & Perspective:** Set `memory_revision_default_ttl` intentionally for compliance/hygiene (or document omission for eternal memories), and pick `enable_third_person_memories` consistently across prompts.
5. **Verify Config Parsing, IAM, and Expiration Offline:** Add Gherkin + `unittest` scenarios validating missing permissions, allowlist rejections, `ADD`/`UPDATE`/`DELETE` transitions, and boundary timestamps before deploying to GCP.
