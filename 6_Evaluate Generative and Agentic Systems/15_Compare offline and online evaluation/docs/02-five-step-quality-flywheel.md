# The Five-Step Quality Flywheel

Offline evaluation drives safe **hill climbing**; online evaluation discovers **what must be fixed**. The feedback flywheel links them continuously:

1. **Capture new online failures**: Production telemetry + trajectory autoraters flag anomalies *(long turn counts, low sentiment, manual agent escalations, negative feedback)*.
2. **Extract evaluation data**: Inspect and sanitize flagged traces into clean inputs/targets or targeted test cases *(respecting PII/compliance boundaries)*.
3. **Add to offline evaluation dataset**: Expand golden datasets cleanly with emerging real-world edge cases.
4. **Hill climb offline**: Tune prompts, tools, and flows in isolation until the enriched golden suite clears thresholds.
5. **Deploy fix & monitor online**: Roll out changes via A/B or shadow infrastructure and verify targeted failures drop with zero regressions.
