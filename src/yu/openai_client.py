import json
import os
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


def _read_text(response: dict, *, structured: bool) -> str:
    if response["status"] != "completed":
        raise RuntimeError("模型未完成请求")
    fragments = []
    for item in response["output"]:
        if item["type"] != "message":
            continue
        for part in item["content"]:
            if part["type"] == "output_text":
                fragments.append(part["text"])
            elif part["type"] == "refusal":
                if structured:
                    raise RuntimeError("模型拒绝了结构化输出请求")
                fragments.append(part["refusal"])
    text = "".join(fragments)
    if not text.strip():
        raise RuntimeError("模型返回了空文本")
    return text


def request_text(
    user_input: str,
    active_memory: dict[str, str],
    *,
    instructions: str,
    text_format: dict | None = None,
) -> str:
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("容器环境中缺少 OPENAI_API_KEY")

    payload = {"user_input": user_input, "active_memory": active_memory}
    body = {
        "model": os.environ.get("OPENAI_MODEL") or "gpt-6.2-astra",
        "instructions": instructions,
        "input": json.dumps(payload, ensure_ascii=False),
        "store": False,
    }
    if text_format is not None:
        body["text"] = {"format": text_format}
    request = Request(
        "https://api.openai.com/v1/responses",
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=30) as response:
            return _read_text(json.load(response), structured=text_format is not None)
    except HTTPError as error:
        raise RuntimeError(f"OpenAI 请求失败（HTTP {error.code}）") from error
    except (URLError, TimeoutError, ConnectionError) as error:
        raise RuntimeError("连接 OpenAI 失败或超时") from error
    except (ValueError, KeyError, TypeError) as error:
        raise RuntimeError("模型响应格式无效") from error
