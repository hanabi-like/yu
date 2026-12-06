import sys

from .memory_assessment import suggest_memory_actions
from .openai_client import request_text


ANSWER_INSTRUCTIONS = (
    "根据 user_input 回复用户，按需使用 active_memory 中的当前会话记忆。"
    "用户询问先前约定而记忆中没有记录时，如实说明。只输出回复正文。"
)


def main() -> None:
    prompt = "user> " if sys.stdin.isatty() else ""
    if prompt:
        import readline

        readline.set_auto_history(False)
    active_memory: dict[str, str] = {}

    while True:
        try:
            user_input = input(prompt)
            user_input.encode("utf-8")
        except EOFError:
            return
        except UnicodeError:
            print("输入包含无效的 UTF-8 字符，请重新输入。", file=sys.stderr)
            continue

        print(f"yu< {user_input}")
        if user_input.strip():
            try:
                actions = suggest_memory_actions(user_input, active_memory)
                for action in actions:
                    key = action["key"]
                    match action["action"]:
                        case "record":
                            active_memory.setdefault(key, action["value"])
                        case "update" if key in active_memory:
                            active_memory[key] = action["value"]
                        case "forget":
                            active_memory.pop(key, None)
            except RuntimeError as error:
                print(f"记忆判断失败：{error}", file=sys.stderr)
                continue

            try:
                answer = request_text(user_input, active_memory, instructions=ANSWER_INSTRUCTIONS)
            except RuntimeError as error:
                print(f"回答失败：{error}", file=sys.stderr)
                continue
            print(f"yu> {answer}")


if __name__ == "__main__":
    main()
