# Executing the 8-Step Hill Climbing Loop

> **Module:** 9 — Hill Climb Generative and Agentic Systems (`Introducing hill climbing and the process`)
> **Lesson:** 3 — Executing the 8-step hill climbing loop

## Purpose of This Document

Knowing that hill climbing relies on data-driven iteration is only half the battle; without an explicit operating sequence, teams either get stuck tweaking objectives mid-flight, bundle multiple changes so attribution vanishes, or chase random score noise. This guide walks through the **8-step hill climbing process**—two one-time setup steps followed by a six-step repeating optimization loop—explaining *why* each step prevents wasted effort and showing how `agents-cli` operationalizes the loop in real evaluation runs.

---

## What This Document Covers

1. **Architecture of the 8-Step Process:** How pre-climb setup (Steps 1–2) anchors the repeating optimization loop (Steps 3–8).
2. **Pre-Hill Climbing Setup (Steps 1–2):** Formalizing weighted objectives (quality, cost, latency) and recording a trustworthy baseline before changing anything.
3. **The Six-Step Repeating Loop (Steps 3–8):** Trajectory failure analysis, mechanistic hypothesis formulation, payoff prioritization, single-change isolation, noise-aware measurement, and velocity-preserving iteration.
4. **Bridging to `agents-cli` Evaluation Workflows:** Mapping all eight steps directly onto `agents-cli eval` commands, train/holdout isolation, baseline noise measurement, and stall triage.
5. **Applying These Principles From Scratch in Any New Project:** Concrete steps to establish composite targets, spec-driven contracts, experiment logging, and offline checks in a new codebase.

---

## 1. Structure of the 8-Step Hill Climbing Process

The eight steps divide cleanly into two distinct phases:
- **Pre-Hill Climbing Setup (Steps 1–2):** Performed upfront to lock down *what* you are optimizing and *where* you are starting from.
- **The Repeating Loop (Steps 3–8):** Executed iteratively until the system meets its target objectives or improvements plateau.

```mermaid
flowchart TD
    S1["Step 1: Formalize Evaluation & Objectives\n(Quality, Cost, Latency Targets)"] --> S2["Step 2: Establish a Baseline\n(Record All Tracked Metrics)"]
    S2 --> S3["Step 3: Analyze Failure Patterns\n(Inspect Metrics & Trajectories)"]
    S3 --> S4["Step 4: Formulate Hypotheses\n(If X -> Metric A improves, B/C hold, because ...)"]
    S4 --> S5["Step 5: Prioritize Hypotheses\n(Effort, Likelihood, Expected Value)"]
    S5 --> S6["Step 6: Implement Best Hypothesis\n(Smallest Isolated Single Change)"]
    S6 --> S7["Step 7: Measure & Compare\n(Check Gain vs. Run-to-Run Noise)"]
    S7 -->|"Beats Baseline Above Noise"| Keep["Keep as New Baseline"]
    S7 -->|"Flat, Regressed, or Within Noise"| Revert["Revert Change"]
    Keep --> S8{"Step 8: Iterate\n(Goal Met or Stop?)"}
    Revert --> S8
    S8 -->|"Continue Climbing"| S3
    S8 -->|"Metric Measured Wrong Thing"| S1
    S8 -->|"Target Reached / Plateau"| Done["Ship Validated System"]
```

Notice the two backward arrows out of **Step 8**: most iterations loop back to **Step 3** to test the next highest-leverage failure pattern, while discovering that your evaluation metric fails to capture real user value sends you back to **Step 1** to recalibrate objectives deliberately rather than moving goalposts ad hoc.

---

## 2. Phase 1: Pre-Hill Climbing Setup (Steps 1–2)

### Step 1: Formalize Your Evaluation and Objectives
Before touching any prompt, tool, or parameter, establish a formal evaluation plan and a clear definition of **"good enough"** anchored to organizational priorities.

Quality rarely operates in isolation. If an agent achieves 98% accuracy only by spending excessive tokens or taking 45 seconds per turn, it may still fail in production. To balance competing priorities explicitly, you can fold cost and latency directly alongside quality into a single composite optimization objective:

```text
composite_score = quality - (weight_cost * cost) - (weight_latency * latency)
```

**Why lock targets and weights upfront?**
Set the metric weights and target threshold **once**, alongside the project sponsor, before Round 1 begins. A target that gets renegotiated mid-climb to validate an appealing run is no longer a target—it is rationalization that masks regression on the goals you originally cared about.

### Step 2: Establish a Baseline
Run your evaluation suite against the unmodified system and record its full metric profile: output quality, cost, latency, and every secondary guardrail metric.

**Why never skip or shortcut the baseline?**
- Every future experiment is judged strictly relative to this starting line. Without a baseline, you cannot distinguish genuine progress from regressions or no-ops.
- An **incomplete baseline** corrupts downstream decisions: if you fail to record latency, token cost, or an important safety/formatting check from day one, an edit can boost your primary score while silently breaking untracked behavior.

---

## 3. Phase 2: The Repeating Hill Climbing Loop (Steps 3–8)

### Step 3: Analyze Failure Patterns
Once baseline numbers are locked in, examine evaluation scores alongside **trajectories**—the step-by-step execution trace showing every reasoning turn, tool call, argument, and response the system produced on its way to an answer.

The discipline in Step 3 is purely diagnostic: **locate and categorize failures first; do not start editing yet.** Looking at trajectories reveals *where* the agent went wrong (e.g., skipped a required lookup tool, misread a schema field, hallucinated an unsupported claim) rather than guessing from final outputs alone.

### Step 4: Formulate Hypotheses
Convert each failure pattern into an explicit, falsifiable hypothesis before making an edit:

```text
If I change X in the system,
then metric A improves while metrics B and C hold,
because <mechanism>.
```

**Why specify `<mechanism>`?**
Forcing yourself to articulate *why* change `X` should move metric `A` (without breaking `B` and `C`) turns failed experiments into reusable knowledge. When a hypothesis fails, knowing the expected mechanism was wrong tells you what *not* to try next and sharpens your diagnosis.

### Step 5: Prioritize Hypotheses
Teams always generate more ideas than evaluation budget allows. Rank candidate hypotheses across three practical dimensions:
1. **Effort and time to test** (how fast and cheap is the change + eval pass?)
2. **Likelihood of success** (how directly supported is it by trajectory evidence?)
3. **Value of predicted improvement** (how many failing cases or composite points does it unlock?)

Prioritize **fast, low-effort experiments with high expected payoff** early so early rounds rapidly knock out major error clusters.

### Step 6: Implement the Best Hypothesis (One Change at a Time)
Apply the **smallest isolated change** capable of testing the top-ranked hypothesis—and resist the temptation to bundle extra cleanups or model swaps into the same round.

If you simultaneously rewrite the system instruction, tweak two tool docstrings, and upgrade the model, a moved score teaches you **nothing** about which edit actually caused the delta (or whether one edit helped while another hurt). Single-change isolation is the only way to maintain causal attribution.

### Step 7: Take Measurements and Compare
Re-run the relevant evaluation plan and compare scores against the baseline or most recent kept iteration.

**Account for generative non-determinism:**
Because generative models and LLM-based judges are stochastic, a single evaluation run can flicker up or down purely by chance. Repeat measurements where needed so keep/revert decisions depend on improvements that **clearly rise above run-to-run noise**:
- **Improved beyond noise:** Promote the change as the new baseline.
- **Flat, regressed, or ambiguous (inside noise):** Revert immediately so bad or unverified edits never accumulate.

### Step 8: Iterate — and Protect Velocity
Return to **Step 3** to diagnose what remains and pull the next hypothesis from your queue (or return to **Step 1** only if repeated iterations uncover a flaw in what your metrics measure).

Above all, **protect iteration speed**. Fast feedback loops enable far more controlled experiments per day than slow, sprawling batch edits. Favor small, decisive rounds over slow, exhaustive rewrites.

---

## 4. Bridging the 8-Step Loop to `agents-cli` (`google-agents-cli-eval`)

The `agents-cli` hill-climbing workflow (`google-agents-cli-eval/references/hillclimb.md`) translates each of these 8 steps into concrete file layouts, CLI practices, and anti-overfitting safeguards:

| Loop Step | Concrete Practice in `agents-cli` |
| :--- | :--- |
| **Step 1: Formalize Objectives** | Agree upfront with the user on the target metric (`mean_score`, token reduction, or latency floor), the **minimum actionable delta** (e.g., `+0.05` `mean_score` or `20%` fewer tokens), and which surfaces may be edited (instructions, tool descriptions, thinking config, or agent code—changing the model only with agreement). Split datasets into `train` (e.g., `tests/eval/datasets/basic-dataset.json`) and held-back `holdout` (`tests/eval/datasets/holdout-dataset.json`, ~20% / at least 3 cases). |
| **Step 2: Establish Baseline** | Measure **noise before Round 1**: run `agents-cli eval run --dataset <train file>` twice (and a third time if `mean_score` shifts by more than the minimum actionable delta). Record the `mean_score` spread and which cases flip, plus a baseline run on the `holdout` set. |
| **Step 3: Analyze Trajectories** | Inspect the latest `artifacts/grade_results/results_<timestamp>.json` (from `train` only—never read per-case explanations from `test/` so holdout stays uncontaminated). Read judge `explanation` fields alongside turns and tool calls inside `evaluation_dataset[0].eval_cases[].agent_data`. |
| **Step 4–6: Hypothesize, Prioritize & Isolate** | Pick one root cause and apply one targeted fix in general terms—never leak case inputs, transcripts, judge rationales, or reference answers into agent instructions or readable files. |
| **Step 7: Measure, Compare & Keep/Revert** | Run `train` once; only if `train` beats baseline noise (or holds within noise on a cost/latency goal), grade `holdout` in separate trace/grade directories (`agents-cli eval generate --dataset <test file> --output artifacts/traces/test/` followed by `agents-cli eval grade --traces ... --output artifacts/grade_results/test`). **Keep only if both `train` and `holdout` rise beyond noise**; otherwise revert cleanly. Verify no runs dropped cases (`Inference summary: N/M succeeded`). |
| **Step 8: Iterate & Stall Triage** | After 2–3 unkept rounds, stop editing the agent and classify remaining failures: **agent bug** (keep climbing), **ambiguous case** (rewrite with user agreement), **broken grader** (fix metric), or **harness/infra error** (timeouts/quota/missing traces). For cost/latency goals, measure tokens and warm latency across 3 fixed runs before/after applying levers (model tier, thinking budget, instruction/tool trimming, caching, fewer turns). Run `agents-cli eval optimize` (GEPA) only when explicitly requested, keeping `holdout` untouched for final verification. |

---

## 5. Applying These Principles From Scratch in Any New Project

When starting a brand-new generative or agentic application, embed the 8-step discipline before writing your first optimization prompt:

1. **Write Behavioral Specs First (Spec-Driven Development & Gherkin):**
   - Capture what "good" looks like in explicit `Given / When / Then` acceptance scenarios and metric thresholds before iterating on agent code.
   - Lock composite weights (`quality`, `cost`, `latency`) with stakeholders upfront so trade-offs stay objective.
2. **Enforce Deterministic Dataset & Trace Boundaries:**
   - Partition evaluation cases immediately into `train` (for trajectory diagnosis) and `holdout` (touched only by final summary scores) and keep rubrics, reference answers, and eval datasets outside agent-readable paths.
   - Ensure each eval case runs with isolated session state so earlier runs cannot leak context into later cases.
3. **Calibrate Variance Before Round 1:**
   - Run your unmodified baseline 2–3 times and record score spread and per-case flip rate. Never treat an improvement smaller than baseline noise as real progress.
4. **Maintain an Experiment Log & Reversible Commits:**
   - Record every round in a lightweight table: *Hypothesis (`If X -> A, because ...`) → Changed File/Commit → Train Delta → Holdout Delta → Decision (`Keep` / `Revert`)*.
   - Keep each hypothesis small enough to revert in seconds if holdout scores stagnate or regress.
5. **Pair Hill Climbing With Offline Deterministic Verification:**
   - Keep fast, offline deterministic unit tests (tool contract checks, schema validation, state invariants) running in local CI alongside evaluation runs so structural bugs are caught immediately without burning LLM eval cycles.
