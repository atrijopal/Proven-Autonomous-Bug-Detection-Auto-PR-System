import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

REQUIRED_ENV: list[str] = [
    "NIM_API_KEY",
    "GITHUB_TOKEN",
    "LANGSMITH_API_KEY",
]

OPTIONAL_ENV_DEFAULTS: dict[str, str] = {
    "LANGCHAIN_PROJECT": "ps01-demo",
    "LANGCHAIN_TRACING_V2": "true",
    "LLM_RESPONSE_CACHE_ENABLED": "false",
    "HITL_MODE": "manual",
    "MUTMUT_TIMEOUT_SECONDS": "90",
    "DOCKER_SANDBOX_IMAGE": "ps01-sandbox",
}


def assert_env() -> None:
    missing = [k for k in REQUIRED_ENV if not os.getenv(k)]
    if missing:
        raise EnvironmentError(
            f"\n\n❌ Missing required environment variables: {missing}\n"
            f"Copy .env.example to .env and fill in the values.\n"
        )
    for k, v in OPTIONAL_ENV_DEFAULTS.items():
        os.environ.setdefault(k, v)


# Typed accessors
NIM_API_KEY   = lambda: os.environ["NIM_API_KEY"]
GITHUB_TOKEN  = lambda: os.environ["GITHUB_TOKEN"]
CACHE_ENABLED = lambda: os.getenv("LLM_RESPONSE_CACHE_ENABLED") == "true"
HITL_MODE     = lambda: os.getenv("HITL_MODE", "manual")
MUTMUT_TIMEOUT = lambda: int(os.getenv("MUTMUT_TIMEOUT_SECONDS", "90"))
