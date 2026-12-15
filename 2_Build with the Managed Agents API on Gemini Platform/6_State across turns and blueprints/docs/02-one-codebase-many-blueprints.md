# One Codebase, Many Blueprints

## Blueprint Composition Pattern
- Keep the core definition constant: `id`, `base_agent`, `description`, and `system_instruction`.
- Vary only **two fields** to derive specialized agents:
  1. **`sources`** (mounted data and skills)
  2. **`tools`** (built-in, MCP, local)

## Reusable Blueprint Variants
- **Data-grounded**: GCS data mount + built-in tools.
- **Single-skill**: One packaged skill mount.
- **System-integrated**: MCP server tool(s) for live external APIs.
- **Skill library**: Multiple skill mounts.
- **Composite**: Combines data, skills, and MCP servers — no special composite flag, just longer `sources` and `tools` lists.

> Design rule: *"What does this agent need to reach?"*
