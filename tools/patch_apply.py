import hashlib
import logging
import os
import shutil
import subprocess
from pathlib import Path

logger = logging.getLogger("ps01.patch_apply")


class PatchApplicationError(Exception):
    pass


class CheckpointRestoreError(Exception):
    pass


def snapshot_repo(repo_path: str, checkpoint_dir: str) -> str:
    """Snapshot repo before patch application. Returns checkpoint path."""
    checkpoint_path = str(Path(checkpoint_dir) / f"checkpoint_{os.getpid()}")
    # Remove stale checkpoint from a previous same-PID run if it somehow exists
    if Path(checkpoint_path).exists():
        shutil.rmtree(checkpoint_path)
    shutil.copytree(repo_path, checkpoint_path)
    return checkpoint_path


def apply_patch(repo_path: str, patch_diff: str) -> None:
    """
    Apply a unified diff to the working tree of repo_path.
    Tries `patch -p1` first (Git for Windows ships it), then `git apply --no-index`
    as a fallback. Raises PatchApplicationError on failure.
    """
    patch_file = Path(repo_path) / ".ps01_patch.diff"
    patch_file.write_text(patch_diff, encoding="utf-8")
    errors = []

    # Method 1: GNU patch (available in Git for Windows and Linux)
    from tools.proc_env import resolve_tool
    patch_exe = resolve_tool("patch")
    try:
        result = subprocess.run(
            [patch_exe, "-p1", "--input", str(patch_file), "--ignore-whitespace"],
            cwd=repo_path, capture_output=True, text=True, timeout=30,
        )
        if result.returncode == 0:
            patch_file.unlink(missing_ok=True)
            return
        errors.append(f"patch: {result.stderr.strip()}")
    except (FileNotFoundError, subprocess.TimeoutExpired) as e:
        errors.append(f"patch: {e}")

    # Method 2: git apply --no-index (works without a .git directory)
    try:
        result = subprocess.run(
            ["git", "apply", "--no-index", "--whitespace=fix", str(patch_file)],
            cwd=repo_path, capture_output=True, text=True, timeout=30,
        )
        if result.returncode == 0:
            patch_file.unlink(missing_ok=True)
            return
        errors.append(f"git apply: {result.stderr.strip()}")
    except (FileNotFoundError, subprocess.TimeoutExpired) as e:
        errors.append(f"git apply: {e}")

    patch_file.unlink(missing_ok=True)
    raise PatchApplicationError(f"All patch methods failed: {errors}")


def restore_checkpoint(repo_path: str, checkpoint_path: str) -> None:
    """Restore repo from snapshot with hash verification (Phase 4 upgrade)."""
    if not Path(checkpoint_path).exists():
        raise FileNotFoundError(f"Checkpoint not found: {checkpoint_path}")

    probe_file = next(Path(checkpoint_path).rglob("*.py"), None)
    pre_hash = None
    rel = None
    if probe_file:
        rel = probe_file.relative_to(checkpoint_path)
        pre_hash = _file_hash(probe_file)

    shutil.copytree(checkpoint_path, repo_path, dirs_exist_ok=True)

    if probe_file and pre_hash:
        post_file = Path(repo_path) / rel
        post_hash = _file_hash(post_file)
        if pre_hash != post_hash:
            raise CheckpointRestoreError(
                f"Checkpoint restore verification failed for {rel}. "
                f"Expected {pre_hash}, got {post_hash}. Repository may be inconsistent."
            )

    logger.info(f"Checkpoint restored and verified: {checkpoint_path} → {repo_path}")


def cleanup_checkpoint(checkpoint_path: str) -> None:
    shutil.rmtree(checkpoint_path, ignore_errors=True)


def _file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()
