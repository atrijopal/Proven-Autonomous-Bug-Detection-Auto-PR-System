import subprocess
from dataclasses import dataclass
from pathlib import Path

SANDBOX_IMAGE = "ps01-sandbox"
SANDBOX_TIMEOUT = 60


@dataclass
class SandboxResult:
    passed: bool
    stdout: str
    stderr: str
    exit_code: int


def _docker_available() -> bool:
    try:
        r = subprocess.run(["docker", "info"], capture_output=True, timeout=10)
        return r.returncode == 0
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False


def run_tests_in_sandbox(repo_path: str, test_file: str, timeout: int = SANDBOX_TIMEOUT) -> SandboxResult:
    """
    Run pytest on test_file inside a fresh Docker container.
    repo_path is mounted read-only at /sandbox; --network none blocks outbound.
    """
    abs_repo = str(Path(repo_path).resolve())
    try:
        result = subprocess.run(
            [
                "docker", "run", "--rm",
                "--network", "none",
                "--memory", "512m",
                "-v", f"{abs_repo}:/sandbox:ro",
                SANDBOX_IMAGE,
                "python", "-m", "pytest", f"/sandbox/{test_file}",
                "-x", "-q", "--timeout=30", "--tb=short",
                "-p", "no:cacheprovider",
            ],
            capture_output=True, text=True, timeout=timeout,
            encoding="utf-8", errors="replace",
        )
        return SandboxResult(
            passed=result.returncode == 0,
            stdout=result.stdout,
            stderr=result.stderr,
            exit_code=result.returncode,
        )
    except subprocess.TimeoutExpired:
        return SandboxResult(passed=False, stdout="", stderr="Sandbox timeout", exit_code=-1)
    except FileNotFoundError:
        return SandboxResult(passed=False, stdout="", stderr="Docker not found", exit_code=-1)


def run_full_suite_in_sandbox(repo_path: str, timeout: int = SANDBOX_TIMEOUT) -> SandboxResult:
    """Run entire test suite (G3 regression gate)."""
    abs_repo = str(Path(repo_path).resolve())
    try:
        result = subprocess.run(
            [
                "docker", "run", "--rm",
                "--network", "none",
                "--memory", "512m",
                "-v", f"{abs_repo}:/sandbox:ro",
                SANDBOX_IMAGE,
                "python", "-m", "pytest", "/sandbox/tests/",
                "-q", "--timeout=30", "--tb=short",
                "-p", "no:cacheprovider",
            ],
            capture_output=True, text=True, timeout=timeout,
            encoding="utf-8", errors="replace",
        )
        return SandboxResult(
            passed=result.returncode == 0,
            stdout=result.stdout,
            stderr=result.stderr,
            exit_code=result.returncode,
        )
    except subprocess.TimeoutExpired:
        return SandboxResult(passed=False, stdout="", stderr="Sandbox timeout", exit_code=-1)
    except FileNotFoundError:
        return SandboxResult(passed=False, stdout="", stderr="Docker not found", exit_code=-1)
