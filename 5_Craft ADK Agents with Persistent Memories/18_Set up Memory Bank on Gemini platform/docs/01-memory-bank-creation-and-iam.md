# Memory Bank Creation & Access Permissions

## 1. Create a Memory Bank Instance
- Pass an optional `memory_bank_config` rule set inside `context_spec`:
  ```python
  import vertexai

  client = vertexai.Client(project="PROJECT_ID", location="LOCATION")
  memory_bank = client.agent_engines.create(
      config={"context_spec": {"memory_bank_config": memory_bank_config}}
  )
  resource_name = memory_bank.api_resource.name
  memory_bank_id = resource_name.split("/")[-1]
  ```

## 2. Manage Access Permissions (IAM)
- **Default Agent Runtime service agent**: Pre-authorized with all required Memory Bank permissions.
- **Custom service accounts**: Must explicitly grant:
  - `aiplatform.memories.generate` — extract and store new insights.
  - `aiplatform.memories.retrieve` — search and read persisted memories.
