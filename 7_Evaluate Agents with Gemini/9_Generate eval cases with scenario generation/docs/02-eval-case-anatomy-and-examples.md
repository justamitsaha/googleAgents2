# Generated Eval Case Anatomy & Triage Examples

A generated eval case is a **multi-turn specification**, editable or manually extensible on the **Configuration** page table:

- **Starting prompt *(visible to agent)***: Initial user message starting the conversation.
- **Conversation plan *(hidden from agent)***: Persona and behavioral script instructing the User Simulator how to reply across turns (clarify, probe logs, push escalation).
- **Agent data *(optional context/tool signals)***: Pre-populated trace/tool anchors when testing specific invocations.

## Canonical Support Triage Examples
1. **Vague `"instance"` *(disambiguation)*:** Prompts *"Help, my instance is down and I don't know why."* (`Agent data: None`); plan reveals main production VM only when asked.
2. **Cloud SQL error *(routing path)*:** Prompts *"My database keeps throwing errors..."* (`Agent data: None`); plan names `orders-db` and pushes log troubleshooting.
3. **Customer-facing GKE outage *(escalation path)*:** Prompts *"Customers are getting errors at checkout... urgent."* (`Agent data`: `invoke_lookup_resource`, `result_lookup_resource`, `invoke_check_status`); plan identifies `checkout-cluster` and demands an immediate status check.
