import json
import os
import hashlib
import pytest
from pathlib import Path
from unittest.mock import MagicMock, patch


@pytest.fixture
def tmp_cache(tmp_path):
    with patch("llm_cache.CACHE_DIR", tmp_path):
        yield tmp_path


def test_cached_complete_calls_provider_when_cache_disabled(tmp_cache):
    from llm_cache import cached_complete
    provider = MagicMock()
    provider.complete.return_value = "response text"
    with patch.dict(os.environ, {"LLM_RESPONSE_CACHE_ENABLED": "false"}):
        result = cached_complete(provider, "role", "prompt")
    assert result == "response text"
    provider.complete.assert_called_once_with("role", "prompt")


def test_cached_complete_writes_cache_file(tmp_cache):
    from llm_cache import cached_complete
    provider = MagicMock()
    provider.complete.return_value = "response text"
    with patch.dict(os.environ, {"LLM_RESPONSE_CACHE_ENABLED": "false"}):
        cached_complete(provider, "role", "prompt")
    cache_files = list(tmp_cache.glob("*.json"))
    assert len(cache_files) == 1
    content = json.loads(cache_files[0].read_text())
    assert content["response"] == "response text"


def test_cached_complete_reads_cache_when_enabled(tmp_cache):
    from llm_cache import cached_complete
    provider = MagicMock()
    key = hashlib.sha256("role:prompt:{}".encode()).hexdigest()
    (tmp_cache / f"{key}.json").write_text(
        json.dumps({"role": "role", "prompt_hash": key, "response": "cached!"})
    )
    with patch.dict(os.environ, {"LLM_RESPONSE_CACHE_ENABLED": "true"}):
        result = cached_complete(provider, "role", "prompt")
    assert result == "cached!"
    provider.complete.assert_not_called()


def test_cached_complete_different_prompts_different_keys(tmp_cache):
    from llm_cache import cached_complete
    provider = MagicMock()
    provider.complete.side_effect = ["response1", "response2"]
    with patch.dict(os.environ, {"LLM_RESPONSE_CACHE_ENABLED": "false"}):
        cached_complete(provider, "role", "prompt_a")
        cached_complete(provider, "role", "prompt_b")
    cache_files = list(tmp_cache.glob("*.json"))
    assert len(cache_files) == 2


def test_cached_complete_same_prompt_same_key(tmp_cache):
    from llm_cache import cached_complete
    provider = MagicMock()
    provider.complete.return_value = "response"
    with patch.dict(os.environ, {"LLM_RESPONSE_CACHE_ENABLED": "false"}):
        cached_complete(provider, "role", "prompt")
        cached_complete(provider, "role", "prompt")
    cache_files = list(tmp_cache.glob("*.json"))
    assert len(cache_files) == 1
    assert provider.complete.call_count == 2
