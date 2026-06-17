import os
import time
import httpx


class LLMProvider:
    """Wraps NVIDIA NIM API calls with retry on rate-limit or provider-down."""

    PRIMARY_URL = "https://integrate.api.nvidia.com/v1/chat/completions"

    def __init__(self, model: str):
        self.model = model

    def complete(self, role: str, prompt: str, max_tokens: int = 2048) -> str:
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": role},
                {"role": "user",   "content": prompt},
            ],
            "max_tokens": max_tokens,
        }
        for attempt in range(3):
            try:
                r = httpx.post(
                    self.PRIMARY_URL,
                    json=payload,
                    # Read fresh on every call rather than caching at __init__ time:
                    # this module is a singleton imported once per process, so a
                    # cached key would go stale across key rotation or, in tests,
                    # leak a patch.dict-mocked placeholder into later real calls.
                    headers={"Authorization": f"Bearer {os.environ['NIM_API_KEY']}"},
                    timeout=60.0,
                )
                if r.status_code == 401:
                    raise RuntimeError("LLMProvider: invalid API key (401)")
                if r.status_code == 400:
                    raise RuntimeError(f"LLMProvider: bad request (400): {r.text[:200]}")
                r.raise_for_status()
                return r.json()["choices"][0]["message"]["content"]
            except (httpx.HTTPStatusError, httpx.TimeoutException) as e:
                if attempt == 2:
                    raise
                time.sleep(2 ** attempt)
        raise RuntimeError("LLMProvider: all retries exhausted")
