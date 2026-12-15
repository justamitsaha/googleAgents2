# Local ADK Setup & Verification Specification

## 1. Background
- **Purpose**: Provide a repeatable, team-consistent onboarding and verification checklist for `agents-cli`, its 7 `~/.agents/skills/` files, system prerequisites, and ADK 2.0 version pinning.
- **Why automate checks**: Missing Node.js 18+, missing `~/.agents/skills/` files, or unpinned `google-adk` / `agents-cli` versions cause silent setup failures or ADK 1.x API drift during coding sessions.

## 2. Visual Flow

```mermaid
flowchart TD
    PRE["Check Prerequisites: Python 3.11+, uv, Node.js 18+"] --> AUTH{"Auth configured?"}
    AUTH -->|"Google Cloud ADC or GOOGLE_API_KEY"| SETUP["uvx google-agents-cli==1.18.0 setup"]
    AUTH -->|"Missing"| ERR_AUTH["Warn: Run gcloud auth ADC or set GOOGLE_API_KEY in .env"]
    SETUP --> VERIFY["Verify: agents-cli --version, agents-cli info, 7 skills in ~/.agents/skills/"]
    VERIFY --> READY["Run session-start prompt in Antigravity"]
```

## 3. Pinned Versions
| Tool / Package | Pinned Version | Notes |
|---|---|---|
| Python | `>=3.11` | ADK 2.0 minimum |
| `uv` | Latest stable | Runs `uvx` and `uv tool install` |
| Node.js | `>=18.0.0` | Required by skills installer (use WSL 2 on Windows) |
| `google-adk` | `==2.16.0` | Pinned in `pyproject.toml` |
| `google-agents-cli` | `==1.18.0` | Pinned via `uv tool install google-agents-cli==1.18.0` |

## 4. Gherkin Scenarios (Verification Contract)

```gherkin
Feature: ADK Toolchain Verification

  Scenario: All prerequisites and skills are present
    Given Python 3.11+, uv, Node.js 18+, agents-cli, and all 7 skill directories exist
    And either GOOGLE_API_KEY or gcloud ADC credentials are configured
    When the verification script runs
    Then it reports READY status with zero missing prerequisites or skills

  Scenario: Missing Node.js or agents-cli skills
    Given Node.js is missing or fewer than 7 skills exist in ~/.agents/skills/
    When the verification script runs
    Then it reports INCOMPLETE status and outputs the exact remediation command

  Scenario: Phase-based skill mapping
    Given a user specifies a build phase (coding, eval, or deploy)
    When the phase skill selector runs
    Then it includes google-agents-cli-workflow plus only the phase-relevant skill
```
