import json

from .openai_client import request_text


INSTRUCTIONS = """根据本轮用户原文和当前会话记忆，返回一个含 actions 数组的 JSON 对象。
用户明确给出一条要记住的新信息时用 record，更正或遗忘已有信息时用 update 或 forget。
已有信息使用原来的 key。record 和 update 都给出完整的新 value，forget 只给出 key。
一轮中没有明确变更时（包括普通提问、假设或重复已有信息），返回 {"actions": []}。多项明确变更按原文顺序列出。
如果用户同时提出问题和明确变更，只提取变更。"""


def _action_schema(kinds: list[str], *fields: str) -> dict:
    properties = {"action": {"type": "string", "enum": kinds}}
    for field in fields:
        properties[field] = {"type": "string"}
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


ACTION_FORMAT = {
    "type": "json_schema",
    "name": "memory_actions",
    "strict": True,
    "schema": {
        "type": "object",
        "properties": {
            "actions": {
                "type": "array",
                "items": {
                    "anyOf": [
                        _action_schema(["record", "update"], "key", "value"),
                        _action_schema(["forget"], "key"),
                    ],
                },
            },
        },
        "required": ["actions"],
        "additionalProperties": False,
    },
}


def suggest_memory_actions(
    user_input: str, active_memory: dict[str, str]
) -> list[dict[str, str]]:
    text = request_text(
        user_input, active_memory, instructions=INSTRUCTIONS, text_format=ACTION_FORMAT
    )
    try:
        actions = json.loads(text)["actions"]
        if not isinstance(actions, list):
            raise ValueError("actions must be an array")
        return actions
    except (ValueError, KeyError, TypeError) as error:
        raise RuntimeError("模型返回的记忆操作格式无效") from error
