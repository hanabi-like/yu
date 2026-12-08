import os
import sys

from .memory_assessment import suggest_memory_actions
from .memory_retrieval import retrieve_memories
from .openai_client import request_text


ANSWER_INSTRUCTIONS = (
    "根据 user_input 回复用户，按需使用 active_memory 中本轮检索到的相关记忆。"
    "用户询问先前约定而检索结果缺少所问信息时，说明本轮未找到该信息。只输出回复正文。"
)


def main() -> None:
    prompt = "user> " if sys.stdin.isatty() else ""
    if prompt:
        import readline

        readline.set_auto_history(False)
    model_dir = os.getenv("YU_MODEL_DIR")
    if not model_dir:
        raise SystemExit("请设置 YU_MODEL_DIR，指向容器内的向量模型目录。")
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
                relevant_memory = retrieve_memories(user_input, active_memory, model_dir=model_dir)
            except (OSError, ValueError, RuntimeError) as error:
                print(f"记忆检索失败：{error}", file=sys.stderr)
                continue

            try:
                answer = request_text(user_input, relevant_memory, instructions=ANSWER_INSTRUCTIONS)
            except RuntimeError as error:
                print(f"回答失败：{error}", file=sys.stderr)
                continue
            print(f"yu> {answer}")


if __name__ == "__main__":
    main()
