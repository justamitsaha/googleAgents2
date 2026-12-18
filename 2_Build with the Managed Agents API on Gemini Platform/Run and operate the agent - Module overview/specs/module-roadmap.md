# Run and Operate Module Roadmap

## 1. Background
- **Purpose**: Bridge the Control Plane phase (defining an agent, mounting GCS/skill sources, and declaring tools) into Data Plane execution and production operations on the Managed Agents API.
- **Note**: This is a pure conceptual overview/roadmap lesson with no standalone runtime code or unit tests; each stage below links to its dedicated implementation lesson.

## 2. Module Progression

```mermaid
flowchart LR
    CP["Assembled Agent (Control Plane)"] --> L5["5. Execute agent & handle results (Background runs, streaming steps, typed outputs)"]
    L5 --> L6["6. State across turns & blueprints (Multi-turn persistence, reusable blueprints)"]
    L6 --> L7["7. Secure & harden for production (Operational & security hardening)"]
```
