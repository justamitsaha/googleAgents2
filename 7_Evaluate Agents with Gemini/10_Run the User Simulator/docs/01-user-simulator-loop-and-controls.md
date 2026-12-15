# User Simulator Loop & Run Controls

Turns a static eval case (`starting prompt + conversation plan`) into a recorded multi-turn **Session**:

1. Sends the case's **starting prompt** as Turn 1.
2. Reads the agent reply and uses the **conversation plan** to generate the next simulated user turn.
3. Stops when the conversation resolves **or** reaches the invocation limit, storing all per-turn **traces** *(inputs, responses, actual tool calls)* in one session.

## Run Settings
- **Max turns (`default = 5`)**: Maximum invocations allowed per multi-turn run; prevents infinite loops (can be increased when flows require more turns).
- **Simulator model**: Model generating the simulated user's next message.
- **Model configuration**: Inference parameters guiding the simulated user model.
