# The Quality Flywheel Lap

Iterative **hill climbing** loop that turns recorded agent behavior into compounding quality gains while catching drift before users see it:

1. **Evaluate the agent**
   - Open the agent workspace in the Google Cloud console.
   - Run evaluation suites against defined metrics to capture baseline performance (`Experiment` offline or `Online monitor` live).
2. **Analyze results for issue clusters**
   - Inspect metric outcomes and session traces.
   - Group failures into **issue clusters** (recurring tool, parameter, or instruction defects) and detect unexpected behavior or drift.
3. **Optimize instructions & tools**
   - Update system instructions, prompt parameters, and tool definitions using the SDK or ADK.
   - **Re-evaluate** to close the lap—confirming quality rises over time and regressions are blocked early.
