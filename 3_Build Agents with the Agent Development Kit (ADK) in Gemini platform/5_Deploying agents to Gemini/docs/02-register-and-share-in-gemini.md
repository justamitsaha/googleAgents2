# Registering & Sharing Agents in Gemini

## Registration Prerequisites
- **Gemini Admin** role, **Discovery Engine API** enabled, an existing Gemini app, and the deployed `reasoningEngine` resource path.
- **Region compatibility**: `us` Gemini app requires a `us-*` deployment region; `global` app accepts any region.

## REST Registration Linkage
- Console and REST both link `displayName`, `description` (used by the platform model to decide when to invoke the agent), and `adkAgentDefinition.provisionedReasoningEngine.reasoningEngine`.
- **User-auth extension**: Add an authorization block only when acting on GCP resources on a user's behalf.
- **Cross-project rule**: If agent project ≠ Gemini app project, grant the Gemini service agent the **Discovery Engine Service Agent** role in the agent's hosting project.

## Sharing Access Model
Once registered, an admin shares the agent with scoped roles to:
- Individual users or groups by email
- Identities or pools via **Workforce Identity Federation**
- All users across the organization
