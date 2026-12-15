"""Offline demo of System Prompt, History Injection, Hybrid placement, Constraints, and Procedural adaptation."""

from __future__ import annotations

import json

from inference_placement import (
    HybridContextAssembler,
    LoadMemoryTool,
    MemoryEntry,
    ProceduralAdaptableAgent,
    render_system_memories_block,
)


def run_demo() -> dict[str, object]:
    """Run all lesson patterns including multimodal rejection, over-influence, reactive tool, and playbook."""
    # 1. Text-only system prompt enforcement rejects multimodal memory
    img_mem = MemoryEntry(
        fact="My company logo",
        stability="stable",
        media_part={"file_data": {"file_uri": "gs://bucket/logo.png", "mime_type": "image/png"}},
    )
    try:
        render_system_memories_block("Assistant.", [img_mem])
        multimodal_sys_blocked = False
    except ValueError:
        multimodal_sys_blocked = True

    # 2. Hybrid placement across stable text, unrelated over-influence check, transient & media
    assembler = HybridContextAssembler()
    prompt = assembler.assemble(
        base_system_instruction="You are an engineering assistant.",
        memories=[
            MemoryEntry(fact="Primary coding language is Python.", stability="stable", always_include=True),
            MemoryEntry(fact="Enjoys marathon running on weekends.", stability="stable"),
            MemoryEntry(fact="I need JSON error trace formatted cleanly.", stability="transient", perspective="first_person"),
            img_mem,
        ],
        dialogue_history=[{"role": "user", "parts": [{"text": "Let's inspect logs."}]}],
        latest_user_prompt="Fix my Python stack trace",
        history_position="before_latest_turn",
        suppress_unrelated_overinfluence=True,
    )

    # 3. Reactive load_memory appends to contents AFTER system_instruction is locked
    tool = LoadMemoryTool([MemoryEntry(fact="Prefers concise markdown diff output.", stability="transient")])
    tool_facts = tool("diff output preference", prompt)

    # 4. Online procedural memory vs fine-tuning
    agent = ProceduralAdaptableAgent()
    before_adapt = agent.infer("Return service health")
    agent.learn_playbook("Always format service health responses as valid JSON.")
    after_adapt = agent.infer("Return service health")

    return {
        "multimodal_blocked_in_system": multimodal_sys_blocked,
        "system_instruction_has_python": "Primary coding language is Python." in prompt.system_instruction,
        "marathon_suppressed_overinfluence": "marathon" not in prompt.system_instruction.lower(),
        "history_contents_count": len(prompt.contents),
        "reactive_tool_facts_loaded": tool_facts,
        "before_procedural_json": before_adapt["is_json_compliant"],
        "after_procedural_json": after_adapt["is_json_compliant"],
        "weights_unchanged": before_adapt["model_weights_version"] == after_adapt["model_weights_version"],
    }


if __name__ == "__main__":
    print(json.dumps(run_demo(), indent=2))
