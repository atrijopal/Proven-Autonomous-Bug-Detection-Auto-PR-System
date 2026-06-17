import os
import pytest
from unittest.mock import patch


def test_assert_env_passes_with_all_vars():
    with patch.dict(os.environ, {
        "NIM_API_KEY": "test-key",
        "GITHUB_TOKEN": "test-token",
        "LANGSMITH_API_KEY": "test-ls-key",
    }):
        import importlib
        import config
        importlib.reload(config)
        config.assert_env()


def test_assert_env_fails_with_missing_var():
    env = {"NIM_API_KEY": "test", "GITHUB_TOKEN": "test"}
    with patch.dict(os.environ, env, clear=True):
        import importlib
        import config
        importlib.reload(config)
        with pytest.raises(EnvironmentError) as exc:
            config.assert_env()
        assert "LANGSMITH_API_KEY" in str(exc.value)


def test_assert_env_fails_with_all_missing():
    with patch.dict(os.environ, {}, clear=True):
        import importlib
        import config
        importlib.reload(config)
        with pytest.raises(EnvironmentError) as exc:
            config.assert_env()
        assert "NIM_API_KEY" in str(exc.value)
        assert "GITHUB_TOKEN" in str(exc.value)
        assert "LANGSMITH_API_KEY" in str(exc.value)


def test_assert_env_sets_optional_defaults():
    with patch.dict(os.environ, {
        "NIM_API_KEY": "k", "GITHUB_TOKEN": "t", "LANGSMITH_API_KEY": "l"
    }, clear=True):
        import importlib
        import config
        importlib.reload(config)
        config.assert_env()
        assert config.HITL_MODE() == "manual"
        assert config.MUTMUT_TIMEOUT() == 90


def test_cache_enabled_false_by_default():
    with patch.dict(os.environ, {
        "NIM_API_KEY": "k", "GITHUB_TOKEN": "t", "LANGSMITH_API_KEY": "l"
    }, clear=True):
        import importlib
        import config
        importlib.reload(config)
        config.assert_env()
        assert config.CACHE_ENABLED() is False
