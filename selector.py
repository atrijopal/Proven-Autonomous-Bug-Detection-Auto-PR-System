import yaml
from pathlib import Path


def load_weights(bug_class: str) -> dict:
    cfg = yaml.safe_load(Path("config/value_weights.yaml").read_text())
    return cfg["per_class"].get(bug_class, cfg["defaults"])


def score_candidate(candidate: dict, bug_class: str) -> float:
    w = load_weights(bug_class)
    return (
        w["alpha"] * candidate.get("estimated_kill_rate", 0.5)
        + w["beta"]  * candidate.get("test_alignment", 0.0)
        - w["gamma"] * candidate.get("blast_radius_norm", 0.0)
        + w["delta"] * candidate.get("dep_validity", 1.0)
    )


def rank_candidates(candidates: list[dict], bug_class: str) -> list[dict]:
    for c in candidates:
        c["value_score"] = score_candidate(c, bug_class)
    return sorted(candidates, key=lambda c: c["value_score"], reverse=True)


def next_best_unevaluated(candidates: list[dict]) -> dict | None:
    remaining = [c for c in candidates if not c.get("failed")]
    return remaining[0] if remaining else None


def restore_checkpoint(repo_path: str, checkpoint_path: str) -> None:
    """Stub — implemented in Phase 4. Restores repo to pre-patch state."""
    import shutil
    if Path(checkpoint_path).exists():
        shutil.copytree(checkpoint_path, repo_path, dirs_exist_ok=True)
