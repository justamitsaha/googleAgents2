# Nine-Step End-to-End Evaluation Roadmap

Evaluation scales from manual exploration to continuous automated production feedback across nine ordered steps:

1. **Translate KPIs**: Map organizational KPIs into system goals and measurable hill-climbing metrics.
2. **Vibe out**: Prototype flows, run exploratory vibe checks, and draft Evaluation Plan v1 *(iterate continuously)*.
3. **Begin human annotation**: Collect human gold annotations to anchor datasets and criteria.
4. **Establish deterministic metrics**: Deploy fast, cheap programmatic filters *(token bounds, schema, regex)* as early gates.
5. **Construct structured rubrics**: Write operational rubrics refined via human agreement.
6. **Calibrate autoraters**: Verify autorater alignment against human gold consensus before scaling; shift fully from vibes to quantitative hill climbing.
7. **Analyze system internals**: Inspect trajectories, tools, skills, and subagents to pinpoint component failures.
8. **Simulate data**: Generate single-turn and multi-turn user simulation cases to cover privacy, cold-start, and rare edge gaps.
9. **Deploy and monitor**: Roll out in phases while live production telemetry feeds the continuous Quality Flywheel.
