# Context Cost, Latency & Quality Tradeoffs

## Why Unbounded Conversation Logs Fail
Storing every turn as an immutable log and resending it all on every turn causes four issues:
1. **Context window overflow**: Exceeding the model's max token limit fails the API call.
2. **Compounding API cost**: Providers charge per input and output token; resending full history drives quadratic cumulative token cost across a conversation.
3. **Higher latency**: Larger payloads take longer to process, slowing responses.
4. **Degraded reasoning quality**: Extra tokens introduce noise and increase autoregressive errors.

## The Core Balance
- **Too much context** → slow, expensive, noisy.
- **Too little context** → loses critical facts, causing wrong or irrelevant answers.
- **Goal**: Carry **only what is needed** for the active turn.
