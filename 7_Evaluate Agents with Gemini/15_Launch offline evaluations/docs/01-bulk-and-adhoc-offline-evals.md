# Bulk vs. Ad-Hoc Offline Evaluations

Offline evaluation grades **captured data you already have** via two workflows:

## 1. Bulk Evaluation (`Evaluation page > New Experiment wizard`)
Scores multiple captured items together to measure quality across a version or time range:
1. Choose data source: **`Traces`** *(single turns)* or **`Sessions`** *(whole multi-turn conversations)*.
2. Filter by **Version** or **time window**, then select target IDs.
3. Provide a Cloud Storage URI in **`Output private data path`** (`gs://...`) for output artifacts.
4. Customize the **4 default core metrics** *(e.g., add multi-turn metrics when grading Sessions)* and launch.

## 2. Ad-Hoc Single Session Evaluation (`Traces > Session tab`)
Inspects and grades one specific conversation on demand without launching a full bulk run:
1. Open **Traces** and switch to the **Session** tab.
2. Select a conversation -> open its **Evaluation** sub-tab -> click **Evaluate**.
3. Use **`Agent Multi-Turn Task Success`** to expose compounding cross-turn failures hidden behind individually polite replies.
