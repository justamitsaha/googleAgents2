# Multi-Turn User Interaction Simulation

Single-turn prompts miss state changes across dialogue turns. **User simulation** deploys a specialized virtual user agent to converse dynamically with the target system and test context tracking.

## 1. Three Configuration Pillars for Simulated User Agents
1. **Define a persona**: Assign behavioral traits *(e.g., an increasingly frustrated customer)*.
2. **Set a conversational goal**: Anchor the simulated user on an objective *(e.g., returning an item)*.
3. **Introduce conversational shifts**: Inject mid-dialogue pivots *(e.g., returning `A17` -> `"Actually, I changed my mind. Keep A17 and return B12"`)* to verify that the target chatbot updates internal state cleanly.

## 2. Monitoring Requirement
- Free-form multi-turn simulation carries higher risk of nonsensical/off-policy user turns than fixed templates—always monitor and audit simulated conversation logs.
