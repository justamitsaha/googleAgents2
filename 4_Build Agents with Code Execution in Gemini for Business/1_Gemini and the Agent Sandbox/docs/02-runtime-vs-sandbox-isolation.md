# Agent Runtime vs Agent Sandbox Isolation

## Scale Architecture & Modes
- **Agent Engine**: Top-level container resource created **before** sandboxes; owns sandboxes across their lifecycle.
- **Agent Sandbox**: Ephemeral isolated environment keeping state for **up to 14 days**, then cleaned up.
- **Two Sandbox Modes**:
  - **Code Execution**: Sandboxed Python (or JavaScript) interpreter for math, data analysis, and chart generation.
  - **Computer Use**: Sandboxed browser environment for web UI automation.

## Trust Boundary Comparison

| Dimension | Agent Runtime (Trusted) | Agent Sandbox (Isolated) |
|---|---|---|
| **Code origin** | Developer-authored, reviewed, deployed | Model-synthesized on the fly from user input/data |
| **Access** | Infrastructure, tools, Memory Bank, Sessions | No network, limited filesystem, no host env/services |
| **Failure impact** | Production system risk | Contained script failure; runtime stays intact |

## Three Isolation Guarantees
1. **No host/network reachability**: Attempts to read env vars, call internal services, or reach the network fail at the sandbox boundary.
2. **Cross-sandbox & tenant isolation**: Each sandbox is isolated from other sandboxes in the same project and across customers.
3. **Fixed pre-installed libraries**: Ships with **125+ fixed packages** (NumPy, Pandas, Matplotlib, scikit-learn); **no ability to install additional packages**.
