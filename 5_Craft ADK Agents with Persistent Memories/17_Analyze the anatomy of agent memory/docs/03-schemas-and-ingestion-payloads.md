# Schemas, Event Ingestion & Multimodal Payloads

## 1. Structured Profile Schema Setup & Lookup
```python
class UserProfile(BaseModel):
    name: str = Field(description="Name of the user.")
    technical_stack: str = Field(description="Comma-separated tools/languages.")
    primary_goal: str = Field(description="Main objective pursued.")
    expertise_level: str = Field(description="Junior, Senior, etc.")
    job_status: Literal["unemployed", "part_time", "full_time", "student"]

schema_config = {"id": "user-profile", "memory_schema": UserProfile.model_json_schema()}
agent_engine = client.agent_engines.create(
    config={"context_spec": {"memory_bank_config": {"structured_memory_configs": [{"schema_configs": [schema_config]}]}}}
)
result = client.agent_engines.memories.retrieve_profiles(name=agent_engine.api_resource.name, scope={"user_id": "123"})
```

## 2. `ingest_events` & Multimodal Parts
```python
client.agent_engines.memories.ingest_events(
    name=agent_engine.api_resource.name,
    stream_id="my-custom-stream",
    direct_contents_source={"events": [{"content": {"role": "user", "parts": [{"text": "My favorite color is blue."}]}, "event_id": "event-1"}]},
    generation_trigger_config={"generation_rule": {"event_count": 10}},
    scope={"user_id": "123"},
)
# Multimodal parts inside events: {"inline_data": {"mime_type": "image/jpeg", "data": ...}} or {"file_data": {"file_uri": "gs://...", "mime_type": "image/jpeg"}}
```
