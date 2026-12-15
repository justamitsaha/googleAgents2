# Sessions: Events & State

## 1. Session Boundaries & Isolation
- **Definition**: Self-contained record capturing immediate dialogue history and working memory for one continuous conversation, scoped to a specific `user_id`.
- **Multi-session isolation**: A single user can own multiple sessions; each session acts as an independent, disconnected log.

## 2. Two Core Components
- **Events (chronological history)**: Append-only turn records forming the dialogue log:
  - User input messages
  - Agent responses
  - Tool calls (agent's decision to invoke an external tool/API)
  - Tool outputs (returned data used for subsequent reasoning)
- **State (working memory / scratchpad)**: Mutable, structured key-value data scoped to the current conversation (e.g., items in a shopping cart) updated as agent logic executes.

## 3. Stateless Runtimes & Persistence Backends
- **Stateless production constraint**: Execution environments retain nothing after handling a request, so sessions must be persisted externally and rehydrated per turn.
- **Storage options**:
  - **Development**: In-memory store (fast, ephemeral).
  - **Production**: Persistent databases or managed services such as **Sessions on Gemini platform**.
