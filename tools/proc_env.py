import os
import shutil
import site
import sys
from pathlib import Path


def _candidate_dirs() -> list[Path]:
    candidates = [Path(sys.exec_prefix) / "Scripts", Path(sys.exec_prefix) / "bin"]
    if site.ENABLE_USER_SITE:
        pyver = f"Python{sys.version_info.major}{sys.version_info.minor}"
        candidates.append(Path(site.USER_BASE) / pyver / "Scripts")
        candidates.append(Path(site.USER_BASE) / "bin")
    return [p for p in candidates if p.exists()]


def tool_subprocess_env() -> dict:
    """Env for subprocess calls to pip-installed console scripts (semgrep, bandit,
    pip-audit). On Windows, user-site installs put these in a Scripts dir that is
    often not on PATH — prepend known candidate dirs so child processes spawned by
    these tools (e.g. semgrep's pysemgrep) can find each other.
    """
    env = os.environ.copy()
    extra = os.pathsep.join(str(p) for p in _candidate_dirs())
    if extra:
        env["PATH"] = extra + os.pathsep + env.get("PATH", "")
    return env


def resolve_tool(name: str) -> str:
    """Resolve a console-script name to its full path. subprocess.run on Windows
    does not search a custom env's PATH to find the executable itself — only the
    parent process's real PATH. So we search known candidate dirs explicitly.
    Falls back to the bare name if not found (lets subprocess raise naturally).
    """
    found = shutil.which(name)
    if found:
        return found
    for d in _candidate_dirs():
        for ext in (".exe", ""):
            candidate = d / f"{name}{ext}"
            if candidate.exists():
                return str(candidate)
    return name
