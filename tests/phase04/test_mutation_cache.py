import pytest
import json
from pathlib import Path
from tools.mutation_cache import cache_key, get_cached_result, write_cache

DUMMY_RESULT = {"kill_rate": 0.91, "survivors": [], "mutap_rounds": 1, "timed_out": False}


def test_cache_key_deterministic():
    k1 = cache_key("src/calc.py", "diff-content")
    k2 = cache_key("src/calc.py", "diff-content")
    assert k1 == k2


def test_cache_key_different_inputs_different_keys():
    k1 = cache_key("src/calc.py", "diff-a")
    k2 = cache_key("src/calc.py", "diff-b")
    assert k1 != k2


def test_write_and_read_cache(tmp_path, monkeypatch):
    monkeypatch.setattr("tools.mutation_cache.CACHE_PATH", tmp_path / ".mutmut_cache.json")
    write_cache("src/calc.py", "--- diff ---", DUMMY_RESULT)
    result = get_cached_result("src/calc.py", "--- diff ---")
    assert result is not None
    assert result["kill_rate"] == 0.91


def test_get_cached_result_returns_none_on_miss(tmp_path, monkeypatch):
    monkeypatch.setattr("tools.mutation_cache.CACHE_PATH", tmp_path / ".mutmut_cache.json")
    result = get_cached_result("nonexistent.py", "some diff")
    assert result is None


def test_write_cache_is_idempotent(tmp_path, monkeypatch):
    monkeypatch.setattr("tools.mutation_cache.CACHE_PATH", tmp_path / ".mutmut_cache.json")
    write_cache("src/calc.py", "diff", DUMMY_RESULT)
    write_cache("src/calc.py", "diff", {**DUMMY_RESULT, "kill_rate": 0.95})
    result = get_cached_result("src/calc.py", "diff")
    assert result["kill_rate"] == 0.95


def test_multiple_entries_in_cache(tmp_path, monkeypatch):
    monkeypatch.setattr("tools.mutation_cache.CACHE_PATH", tmp_path / ".mutmut_cache.json")
    write_cache("src/calc.py", "diff-a", {**DUMMY_RESULT, "kill_rate": 0.80})
    write_cache("src/middleware.py", "diff-b", {**DUMMY_RESULT, "kill_rate": 0.91})
    assert get_cached_result("src/calc.py", "diff-a")["kill_rate"] == 0.80
    assert get_cached_result("src/middleware.py", "diff-b")["kill_rate"] == 0.91
