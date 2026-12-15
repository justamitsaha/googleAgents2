"""Offline demo of Memory Bank schemas, IngestEvents rules, scopes, and multimodal modes."""

from __future__ import annotations

import json

from memory_anatomy import AgentEngineClient, build_user_profile_schema


def run_demo() -> dict[str, object]:
    """Exercise structured profiles, triggered IngestEvents, rolling summary, scopes, and media."""
    client = AgentEngineClient()
    schema_config = {"id": "user-profile", "memory_schema": build_user_profile_schema()}
    engine = client.agent_engines.create(
        config={
            "context_spec": {
                "memory_bank_config": {
                    "structured_memory_configs": [{"schema_configs": [schema_config]}]
                }
            }
        }
    )
    engine_name = engine.api_resource.name
    scope_user = {"user_id": "123"}

    # 1. Structured profile + collections via IngestEvents with event_count=2
    batch_1 = client.agent_engines.memories.ingest_events(
        name=engine_name,
        stream_id="my-custom-stream",
        direct_contents_source={
            "events": [
                {
                    "event_id": "event-1",
                    "content": {
                        "role": "user",
                        "parts": [
                            {
                                "text": (
                                    'name="Maya" technical_stack="ADK, Python" '
                                    'primary_goal="Ship persistent agents" '
                                    'expertise_level="Senior" job_status="full_time"'
                                )
                            }
                        ],
                    },
                }
            ]
        },
        generation_trigger_config={"generation_rule": {"event_count": 2}},
        scope=scope_user,
    )
    # Second batch updates job_status to "student" + explicit remember command -> hits event_count=2
    batch_2 = client.agent_engines.memories.ingest_events(
        name=engine_name,
        stream_id="my-custom-stream",
        direct_contents_source={
            "events": [
                {
                    "event_id": "event-2",
                    "content": {
                        "role": "user",
                        "parts": [{"text": 'job_status="student" | Remember: release freeze is Friday'}],
                    },
                }
            ]
        },
        generation_trigger_config={"generation_rule": {"event_count": 2}},
        scope=scope_user,
    )

    profiles = client.agent_engines.memories.retrieve_profiles(name=engine_name, scope=scope_user)
    collections = client.agent_engines.memories.retrieve(name=engine_name, scope=scope_user)
    rolling = client.agent_engines.memories.get_rolling_summary(name=engine_name, scope=scope_user)

    # 2. Multimodal source insight vs retained multimodal content
    img_event = [
        {
            "content": {
                "role": "user",
                "parts": [
                    {"text": "This is my dog"},
                    {
                        "file_data": {
                            "file_uri": "gs://cloud-samples-data/generative-ai/image/dog.jpg",
                            "mime_type": "image/jpeg",
                        }
                    },
                ],
            }
        }
    ]
    src_res = client.agent_engines.memories.generate(
        name=engine_name, events=img_event, scope={"session_id": "s-img-1"}, multimodal_mode="source_only"
    )
    media_res = client.agent_engines.memories.generate(
        name=engine_name, events=img_event, scope={"session_id": "s-img-2"}, multimodal_mode="retain_media"
    )

    return {
        "batch1_triggered": batch_1["triggered_generation"],
        "batch2_triggered": batch_2["triggered_generation"],
        "consolidated_profile": profiles["profiles"]["user-profile"],
        "collection_derivations": [r.metadata["derivation"] for r in collections],
        "rolling_summary": rolling,
        "multimodal_source_text": src_res["records"][0].content,
        "multimodal_source_attachments": len(src_res["records"][0].media_attachments),
        "multimodal_content_attachments": len(media_res["records"][0].media_attachments),
    }


if __name__ == "__main__":
    print(json.dumps(run_demo(), indent=2))
