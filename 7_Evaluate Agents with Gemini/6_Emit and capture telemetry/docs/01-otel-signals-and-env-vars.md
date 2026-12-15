# Required OpenTelemetry Signals & Environment Variables

Gemini offline evaluation and online monitoring read the exact same OpenTelemetry signals. **Missing an attribute does not throw an error—it silently strips the signal and produces empty metric scores.**

## 1. Required OTel Payload
- **Invoke agent span** *(ties trace to agent & session)*:
  - `gen_ai.agent.name`
  - `gen_ai.agent.description`
  - `gen_ai.conversation.id` *(groups traces into one session)*
- **Inference events** (`gen_ai.client.inference.operation.details`, inspectable in **Logs Explorer**):
  - `gen_ai.input.messages` & `gen_ai.output.messages` *(for response-quality metrics)*
  - `gen_ai.system_instructions`
  - `gen_ai.tool.definitions` *(for tool-use metrics)*

## 2. Opt-In Environment Variables
- **Agent runtime export** *(sends spans to Cloud Trace)*:
  - `GOOGLE_CLOUD_AGENT_ENGINE_ENABLE_TELEMETRY='true'`
- **Text-only ADK content capture**:
  - `OTEL_SEMCONV_STABILITY_OPT_IN='gen_ai_latest_experimental'`
  - `OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT='EVENT_ONLY'` *(wizard warns if absent)*
- **Multimodal / large payload GCS offload** *(keeps spans under size limits by storing GCS references)*:
  - `OTEL_INSTRUMENTATION_GENAI_UPLOAD_FORMAT='jsonl'`
  - `OTEL_INSTRUMENTATION_GENAI_COMPLETION_HOOK='upload'`
  - `OTEL_INSTRUMENTATION_GENAI_UPLOAD_BASE_PATH='gs://STORAGE_BUCKET_NAME/PATH'`
