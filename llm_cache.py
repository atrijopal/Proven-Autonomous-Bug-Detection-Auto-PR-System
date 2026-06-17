import hashlib
import json
import os
from pathlib import Path

CACHE_DIR = Path(".llm_cache")


def cached_complete(provider, role: str, prompt: str, **kwargs) -> str:
    cache_enabled = os.getenv("LLM_RESPONSE_CACHE_ENABLED", "false") == "true"
    key = hashlib.sha256(
        f"{role}:{prompt}:{json.dumps(kwargs, sort_keys=True)}".encode()
    ).hexdigest()
    cache_file = CACHE_DIR / f"{key}.json"

    if cache_enabled and cache_file.exists():
        try:
            return json.loads(cache_file.read_text())["response"]
        except (json.JSONDecodeError, KeyError):
            pass  # corrupted cache — fall through to live call

    response = provider.complete(role, prompt, **kwargs)

    CACHE_DIR.mkdir(exist_ok=True)
    cache_file.write_text(json.dumps({
        "role": role,
        "prompt_hash": key,
        "response": response,
    }, indent=2))

    return response
