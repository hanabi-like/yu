import fcntl
import gzip
import json
import os
from compression import zstd
from pathlib import Path
from uuid import UUID

from .memory_assessment import suggest_memory_actions
from .memory_retrieval import retrieve_memories


def updated_memory(text, active):
    updated = active.copy()
    for action in suggest_memory_actions(text, active):
        match action:
            case {"action": "record", "key": str(key), "value": str(value)}:
                updated.setdefault(key, value)
            case {"action": "update", "key": str(key), "value": str(value)}:
                if key in updated:
                    updated[key] = value
            case {"action": "forget", "key": str(key)}:
                updated.pop(key, None)
            case _:
                raise RuntimeError("模型返回的记忆操作格式无效")
    return updated


def replace_history(items, index, seen, relevant):
    kept = []
    removed = []
    managed = False
    for item in items[:index]:
        role = item.get("role")
        if role == "user":
            managed = item.get("id") in seen
        if managed and role not in ("system", "developer") and item.get("type") != "additional_tools":
            removed.append(item)
        else:
            kept.append(item)

    # Keep the full chain if a tool call crosses the current user-message boundary.
    kept_ids = {i.get("call_id") for i in kept + items[index:] if i.get("call_id")}
    if any(i.get("call_id") in kept_ids for i in removed):
        kept = items[:index]
    current = items[index]
    if relevant:
        content = current["content"]
        if isinstance(content, str):
            content = [{"type": "input_text", "text": content}]
        memory = {"type": "input_text", "text": json.dumps({"active_memory": relevant}, ensure_ascii=False)}
        current = dict(current, content=[memory, *content])
    return kept + [current] + items[index + 1:]


class SessionMemory:
    def __init__(self, model_dir: str, state_dir: Path):
        self.model_dir = model_dir
        self.state_dir = state_dir

    def prepare(self, raw: bytes, encoding: str):
        """Return replacement JSON, or None to forward the original request bytes."""
        if encoding not in ("", "identity", "gzip", "zstd"):
            return None
        try:
            if encoding == "gzip":
                raw = gzip.decompress(raw)
            elif encoding == "zstd":
                raw = zstd.decompress(raw)
            request = json.loads(raw)
        except (ValueError, OSError, EOFError, zstd.ZstdError):
            return None
        if not isinstance(request, dict) or request.get("previous_response_id"):
            return None
        items = request.get("input")
        if not isinstance(items, list) or any(not isinstance(i, dict) or i.get("type") == "item_reference" for i in items):
            return None
        meta = request.get("client_metadata")
        if not isinstance(meta, dict) or not isinstance(meta.get("thread_id"), str):
            return None
        try:
            thread = UUID(meta["thread_id"])
        except ValueError:
            return None
        index = next((n for n in reversed(range(len(items))) if items[n].get("role") == "user"), None)
        if index is None:
            return None
        current = items[index]
        msg_id = current.get("id")
        content = current.get("content")
        if isinstance(content, str):
            text = content
        elif isinstance(content, list):
            text = "\n".join(p["text"] for p in content if isinstance(p, dict) and p.get("type") == "input_text" and isinstance(p.get("text"), str))
        else:
            return None
        if not isinstance(msg_id, str) or not msg_id or not text.strip():
            return None

        folder = self.state_dir / str(thread)
        folder.mkdir(parents=True, mode=0o700, exist_ok=True)
        fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            path = folder / "memory.json"
            state = json.loads(path.read_text()) if path.exists() else {"active": {}, "seen": [], "last_keys": []}
            active, seen = state["active"], state["seen"]
            if msg_id not in seen:
                if any(i.get("role") not in ("developer", "system") and i.get("type") != "additional_tools" for i in items[index + 1:]):
                    return None
                active = updated_memory(text, active)
                relevant = retrieve_memories(text, active, model_dir=self.model_dir)
                seen.append(msg_id)
                tmp = path.with_suffix(".tmp")
                try:
                    tmp.write_text(json.dumps({"active": active, "seen": seen, "last_keys": list(relevant)}, ensure_ascii=False), encoding="utf-8")
                    tmp.replace(path)
                finally:
                    tmp.unlink(missing_ok=True)
            elif msg_id == seen[-1]:
                relevant = {key: active[key] for key in state["last_keys"] if key in active}
            else:
                relevant = retrieve_memories(text, active, model_dir=self.model_dir)
            new_items = replace_history(items, index, set(seen), relevant)
        finally:
            os.close(fd)
        if new_items == items:
            return None
        request["input"] = new_items
        return json.dumps(request, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
