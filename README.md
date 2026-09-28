# yu

## Introduction

LLM session memory metabolism CLI

## Architecture

```mermaid
sequenceDiagram
    actor user
    participant yu
    participant model
    user->>yu: req (original input)
    yu->>model: req (assess original input for memory changes)
    model-->>yu: resp (suggested memory action)
    note over yu: record, update, forget
    yu->>model: req (active session memory + original input)
    model-->>yu: resp (answer)
    yu-->>user: resp (answer)
```
