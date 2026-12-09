# yu

## Introduction

session memory middleware for LLM agents.

## Architecture

```mermaid
sequenceDiagram
    actor User
    participant Agent
    participant yu
    participant API as LLM Inference API
    participant RAG
    participant Model as Model Inference Backend
    User->>Agent: Message
    Agent->>yu: Original request
    yu->>API: Current user input + all active session memories
    API-->>yu: Record, update or forget
    yu->>yu: Apply memory actions
    yu->>RAG: Current user input + updated active memories
    RAG-->>yu: Relevant memories
    loop Until the model returns a final answer
        yu->>yu: Replace processed history with this turn's retrieved memories
        yu->>Model: Current input + retrieved memories + any tool calls and results
        Model-->>yu: Final answer or tool calls
        yu-->>Agent: Stream response
        opt Model requests tools
            Agent->>Agent: Execute tools
            Agent->>yu: Updated request with tool calls and results
        end
    end
    Agent-->>User: Answer
```
