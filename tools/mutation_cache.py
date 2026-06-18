import hashlib
import json
import pathlib

CACHE_PATH = pathlib.Path(".mutmut_cache.json")


def cache_key(file_path: str, p_hash: str) -> str:
    return hashlib.sha256(f"{file_path}:{p_hash}".encode()).hexdigest()[:16]


def patch_hash(patch_diff: str) -> str:
    return hashlib.sha256(patch_diff.encode()).hexdigest()[:16]


def get_cached_result(file_path: str, diff: str) -> dict | None:
    if not CACHE_PATH.exists():
        return None
    cache = json.loads(CACHE_PATH.read_text())
    key = cache_key(file_path, patch_hash(diff))
    return cache.get(key)


def write_cache(file_path: str, diff: str, result: dict) -> None:
    cache = json.loads(CACHE_PATH.read_text()) if CACHE_PATH.exists() else {}
    key = cache_key(file_path, patch_hash(diff))
    cache[key] = result
    CACHE_PATH.write_text(json.dumps(cache, indent=2))
