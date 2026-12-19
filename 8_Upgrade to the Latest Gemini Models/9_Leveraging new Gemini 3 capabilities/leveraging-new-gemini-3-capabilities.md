# Leveraging New Gemini 3 Capabilities

## Purpose of This Document

Upgrading to Gemini 3 is not only a safety and regression exercise—it unlocks new API primitives for controlling multimodal token cost (`media_resolution`), returning images/PDFs natively inside tool responses (**Multimodal Function Calling**), streaming tool arguments incrementally (**`stream_function_call_arguments`**), and routing workloads across **Pro**, **Flash**, and **Flash-Lite** tiers. This guide explains *how and why* to use each capability, highlights subtle API traps (such as strict `FunctionResponse` matching and thought leakage), and provides a consolidated **Gemini 2.5 → Gemini 3 migration checklist**.

## What This Document Covers

1. **Media Resolution Controls (`media_resolution`):** Balancing token budget vs. visual fidelity across `Low`, `Medium`, and `High` resolutions globally or per part.
2. **Advanced Tool Calling Features:** Enforcing strict `FunctionResponse` matching, embedding multimodal parts inside tool responses cleanly, combining built-in/custom tools, and streaming partial tool arguments.
3. **Choosing the Right Gemini 3 Tier:** Routing cognitive work across **Pro**, **Flash**, and **Flash-Lite**.
4. **Consolidated Migration Notes (`Gemini 2.5 -> Gemini 3`):** Ten actionable rules covering sampling, thinking, media tokens, signatures, and tool-overuse tuning.
5. **Applying These Principles From Scratch in Any New Project:** Blueprint for fast, cost-efficient Gemini 3+ agent design.

---

## 1. Media Resolution Controls (`media_resolution`)

Processing every image, PDF page, or video frame at full fidelity inflates token cost and latency unnecessarily. Gemini 3 lets you pass `media_resolution` **globally** in `GenerateContentConfig` or **per individual media part** (`low`, `medium`, or `high`; omitted uses media-specific defaults):

| Setting | Token & Fidelity Tradeoff | Recommended Use Case |
| :--- | :--- | :--- |
| **`LOW`** (`MEDIA_RESOLUTION_LOW`) | Downscales media to a **flat `258` tokens per image**, cutting cost and latency significantly. | Sufficient for most classification, routing, and high-volume visual tasks without tiny text. |
| **`MEDIUM`** | Balances layout/OCR fidelity against token footprint. | **Document understanding (PDFs)**—OCR and structured layout parsing. |
| **`HIGH`** | Preserves or upscales fine detail; scales dynamically into **thousands of tokens per image**, increasing latency. | Fine-grained image inspection (for example, reading tiny invoice text). |

```python
# Set resolution for multimodal inputs globally
config = types.GenerateContentConfig(
    media_resolution=types.MediaResolution.MEDIA_RESOLUTION_LOW
)
```

> **PDF vs. Video Upgrade Watchout:** In Gemini 3, higher default PDF resolution may **increase** document token consumption while video token consumption may **decrease**—always benchmark document workloads explicitly and lower `media_resolution` if requests approach context limits.

---

## 2. Advanced Tool Calling in Gemini 3

```mermaid
flowchart TB
    Model["Gemini 3 Model"] -->|"stream_function_call_arguments=True"| Stream["Stream Partial Args Live\n(Lower Perceived Latency)"]
    Model --> Match{"Strict FunctionResponse Check\n1. Include Call id\n2. Exact Name Match\n3. 1-to-1 Count Parity"}
    Match -->|"Mismatch"| Empty["Silent Empty Reply\n(finish_reason: STOP)"]
    Match -->|"Valid"| MM{"Multimodal or Text Result?"}
    MM -->|"Put Image / PDF INSIDE\nfrom_function_response Parts"| Clean["Clean Reasoning Context\n(png/jpeg/webp, pdf/txt)"]
    MM -->|"Put Media Outside Tool Part"| Leak["Thought Leakage &\nLower Quality"]
```

### A. Strict `FunctionResponse` Matching
Mismatched responses silently cause empty outputs (`finish_reason: STOP`) in most cases. Always obey three invariants:
- **Include `id`:** Every `FunctionResponse` must return the exact `id` from its matching `FunctionCall`.
- **Match `name`:** Exact function name equality between call and response.
- **Match counts:** Emit one `FunctionResponse` for every `FunctionCall` received.

### B. Multimodal Function Calling
Tools in Gemini 3 can return **Images** (`image/png`, `image/jpeg`, `image/webp`) and **Documents** (`application/pdf`, `text/plain`) natively—and Google Search, URL context, code execution, and custom functions can all coexist inside the same request.

**Crucial API rules:**
- Place multimodal payloads **inside** the function response parts (`types.Part.from_function_response(...)`), **never** beside them as sibling parts—attaching media outside the function response causes **thought leakage** and lower quality.
- Similarly, if attaching inline instructions to a tool result, append them to the function response text separated by **two newlines (`\n\n`)** rather than adding separate parts.

```python
# Include multimodal content directly inside the function response
final_response = client.models.generate_content(
    model="gemini-3.5-flash",
    config=config,
    contents=[
        *previous_contents,
        response.candidates[0].content,
        types.Content(
            role="user",
            parts=[
                types.Part.from_function_response(
                    name=tool_call.name,
                    response={
                        "result": "instrument.jpg",
                        "image": base64_image_data,
                    },
                    id=tool_call.id,
                )
            ],
        ),
    ],
)
```

### C. Function Calling Streaming
Enable **`stream_function_call_arguments=True`** inside `types.FunctionCallingConfig` with `generate_content_stream(...)` so partial tool-call arguments stream incrementally (`chunk.function_calls[0]`, `will_continue`) instead of blocking the client until full JSON arguments complete:

```python
for chunk in client.models.generate_content_stream(
    model="gemini-3.1-pro-preview",
    contents="What's the weather in London and New York?",
    config=types.GenerateContentConfig(
        tools=[get_weather_tool],
        tool_config=types.ToolConfig(
            function_calling_config=types.FunctionCallingConfig(
                mode=types.FunctionCallingConfigMode.AUTO,
                stream_function_call_arguments=True,
            )
        ),
    ),
):
    function_call = chunk.function_calls[0]
    if function_call and function_call.name:
        print(f"{function_call.name}")
        print(f"will_continue={function_call.will_continue}")
```

---

## 3. Tiered Model Selection Across the Gemini 3 Family

Move away from defaulting to `Pro` for complex prompts and `Flash` solely for cheap scripts—instead assign **tiered roles** across your agent workflow:

| Model Tier | Role in Agentic Architecture | Typical Workloads |
| :--- | :--- | :--- |
| **Gemini Pro** | Deep cognitive reasoning | Root planning, intricate coding, hard problem-solving, critical decisions. |
| **Gemini Flash** | Primary execution **"workhorse"** | Tool calling, execution workflows, and intermediate multi-step reasoning balancing speed and cost. |
| **Gemini Flash-Lite** | High-volume structural speed | Intent routing, fast extraction, tagging, and high-throughput classification. |

---

## 4. Consolidated Checklist: Migrating to Gemini 3+

Keep these ten rules handy whenever upgrading an existing application:
1. Remove `temperature`, `top_p`, and `top_k` overrides (rely on defaults + schemas).
2. Replace `thinking_budget` with `thinking_level` (`"minimal"`, `"low"`, `"medium"`, `"high"`).
3. Simplify prompts—replace verbose chain-of-thought scaffolding with cleaner instructions and `thinking_level="medium"` or `"high"`.
4. Benchmark PDF and video token usage explicitly; dial down `media_resolution` when needed.
5. Pass `thought_signature` cleanly back on every required turn (missing signatures now raise an error rather than a warning).
6. Expect default **thought preservation** in **Gemini 3.5 Flash** (stronger multi-turn continuity at higher token usage).
7. Curbing **unnecessary tool calls**: lower `thinking_level` (`"medium"`, `"low"`, `"minimal"`) first before tightening system instructions.
8. Combine built-in tools (Google Search, URL context, code execution) with custom functions in one request where useful.
9. Nest multimodal bytes inside `FunctionResponse` parts—not outside as separate parts.
10. Append inline tool-response instructions with two newlines inside response text rather than extra parts.

---

## 5. Applying These Principles From Scratch in Any New Project

To build fast, cost-optimized Gemini 3+ agents right from project kickoff:

1. **Assign Model Tiers Per Sub-Task:** Use **Flash-Lite** for intent routing/tagging, **Flash** as your default tool-calling workhorse, and reserve **Pro** strictly for high-stakes root planning or complex synthesis.
2. **Default `media_resolution` Deliberately (`LOW` / `MEDIUM` / `HIGH`):** Set `LOW` for high-volume images (`258` tokens), `MEDIUM` for PDFs, and `HIGH` only when fine OCR inspection demands it.
3. **Keep `FunctionResponse` Payloads Self-Contained & Strict:** Always attach `id`, exact `name`, 1-to-1 response counts, and any returned image/PDF/inline guidance inside the `FunctionResponse` itself.
4. **Enable Tool Argument Streaming for Interactive UIs:** Turn on `stream_function_call_arguments=True` to keep latency low during heavy tool payloads.
5. **Tune Tool Over-Calling via `thinking_level` Before Adding Prompt Bloat:** Step `thinking_level` down cleanly before piling constraint rules into system instructions.
