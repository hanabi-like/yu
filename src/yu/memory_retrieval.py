from functools import lru_cache
from itertools import batched

import torch
from transformers import AutoModel, AutoTokenizer


MIN_SIMILARITY = 0.35
MAX_RESULTS = 3
QUERY_PREFIX = "为这个句子生成表示以用于检索相关文章："


@lru_cache(maxsize=1)
def _load_model(model_dir: str):
    tokenizer = AutoTokenizer.from_pretrained(model_dir, local_files_only=True)
    model = AutoModel.from_pretrained(model_dir, local_files_only=True)
    return tokenizer, model.eval()


@torch.inference_mode()
def retrieve_memories(
    user_input: str, active_memory: dict[str, str], *, model_dir: str
) -> dict[str, str]:
    """按相关性返回与本轮输入匹配的有效记忆。"""
    if not active_memory or not user_input.strip():
        return {}

    tokenizer, model = _load_model(model_dir)

    def encode(texts: list[str]) -> torch.Tensor:
        inputs = tokenizer(
            texts, padding=True, truncation=True, max_length=512, return_tensors="pt"
        )
        vectors = model(**inputs).last_hidden_state[:, 0]
        return torch.nn.functional.normalize(vectors, dim=1)

    query = encode([QUERY_PREFIX + user_input])[0]
    matches = []
    for entries in batched(active_memory.items(), 32):
        texts = [f"{key}：{value}" for key, value in entries]
        scores = (encode(texts) @ query).tolist()
        for (key, value), score in zip(entries, scores, strict=True):
            if score >= MIN_SIMILARITY:
                matches.append((score, key, value))

    matches.sort(key=lambda match: match[0], reverse=True)
    return {key: value for _, key, value in matches[:MAX_RESULTS]}
