# yu

## Introduction

LLM session memory metabolism CLI

## Architecture

```mermaid
sequenceDiagram
    actor user
    participant yu
    participant RAG
    participant model
    user->>yu: req (original input)
    yu->>model: req (assess all active memories + original input)
    model-->>yu: resp (suggested memory action)
    note over yu: record, update, forget
    yu->>RAG: search updated key-value pairs using original input
    RAG-->>yu: relevant active memories
    yu->>model: req (retrieved memories + original input)
    model-->>yu: resp (answer)
    yu-->>user: resp (answer)
```
