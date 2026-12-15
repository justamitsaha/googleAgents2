# Synthetic Evaluation Data: Gaps, Risks & Single-Turn Simulation

## 1. When Synthetic Data Fills Live-Data Gaps
- **Privacy & compliance barriers**: Regulations restrict direct use of live customer data.
- **Cold-start scenarios**: Pre-launch systems have zero production history.
- **Absent edge cases**: Rare bugs or extreme conditions rarely surface in routine logs.
- **Adversarial & safety testing**: Jailbreaks and hostile inputs must be simulated intentionally.

## 2. Three Risks & Why Auditing Matters
- **Model errors**: Generators produce flawed/unrealistic cases -> audit sample outputs via humans or validated autoraters before trusting results.
- **Representational gaps**: Synthetic prompts can miss how real diverse groups phrase requests.
- **Workload distribution errors**: Synthetic task mixes rarely mirror live user proportions -> **never treat scores on uncalibrated synthetic data as absolute system-level metrics**.

## 3. Single-Turn Prompt Generation Best Practices
- Pair structured **templates** *(e.g., `"Can I return [product] because [reason]?"`)* or flexible open-ended instructions with **diverse seed inputs**.
- Prevent homogeneous repetition via:
  - **Embedding/topic clustering**: Group overly similar prompts and trim over-represented clusters.
  - **Persona-based generation**: Simulate varied customer profiles *(e.g., first-time buyer, impatient user, opened-gift recipient)*.
