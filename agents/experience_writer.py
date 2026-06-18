import chromadb
import hashlib
import logging
from datetime import datetime, timezone

logger = logging.getLogger("ps01.experience_writer")

_model = None


def _get_model():
    global _model
    if _model is None:
        try:
            from sentence_transformers import SentenceTransformer
            _model = SentenceTransformer("all-MiniLM-L6-v2")
        except Exception as e:
            logger.warning(f"SentenceTransformer unavailable: {e}")
    return _model


def _encode(text: str) -> list:
    model = _get_model()
    if model is not None:
        return model.encode(text).tolist()
    # Deterministic fallback when sentence_transformers is not installed
    digest = hashlib.sha256(text.encode()).digest()
    return [float(b) / 255.0 for b in digest[:64]]


def write_experience(state: dict) -> dict:
    """
    Run after every terminal decision. Writes to all 3 ChromaDB layers.
    Never blocks — ChromaDB failure = warning only.
    """
    try:
        client = chromadb.PersistentClient(path=".chromadb")

        def _get_col(name: str):
            try:
                return client.get_collection(name)
            except Exception:
                return client.get_or_create_collection(name)

        episodic = _get_col("episodic_layer")
        semantic = _get_col("semantic_layer")
        pattern = _get_col("pattern_layer")

        bug = state.get("current_bug", {})
        witness = state.get("witness_test", {})
        patch = state.get("selected_patch", {})
        gates = state.get("gates", {})
        decision = state.get("decision", "UNKNOWN")

        # 1. Episodic layer — full trajectory
        trajectory_text = (
            f"{bug.get('bug_type','')}: {bug.get('causal_chain','')[:200]} "
            f"→ {patch.get('strategy','unknown')} → {decision}"
        )
        embedding = _encode(trajectory_text)
        episode_id = f"ep_{state.get('run_id','')[:8]}_{bug.get('bug_type','unknown')}"

        episodic.add(
            ids=[episode_id],
            documents=[trajectory_text],
            embeddings=[embedding],
            metadatas=[{
                "bug_type":    bug.get("bug_type", ""),
                "bug_file":    bug.get("bug_file", ""),
                "strategy":    patch.get("strategy", ""),
                "kill_rate":   str(witness.get("kill_rate", "")),
                "decision":    decision,
                "gates_passed": str(sum(
                    1 for v in gates.values()
                    if isinstance(v, dict) and v.get("passed")
                )),
                "run_id":    state.get("run_id", ""),
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }],
        )
        logger.info(f"Episodic layer written: {episode_id} (count now {episodic.count()})")

        # 2. Semantic layer — add if no existing entry for this bug type
        existing = semantic.query(
            query_embeddings=[_encode(bug.get("bug_type", ""))],
            n_results=1,
            where={"bug_type": bug.get("bug_type")} if bug.get("bug_type") else {},
        )
        if not existing["ids"][0]:
            semantic.add(
                ids=[f"sem_{episode_id}"],
                documents=[f"{bug.get('bug_type','')}: {patch.get('strategy','unknown')} — outcome: {decision}"],
                embeddings=[_encode(f"{bug.get('bug_type','')} {patch.get('strategy','')}")],
                metadatas=[{
                    "bug_type":     bug.get("bug_type", ""),
                    "fix_strategy": patch.get("strategy", ""),
                    "outcome":      decision.lower(),
                }],
            )

        # 3. Pattern layer — write semgrep rule if RPB produced one
        rpb = state.get("rpb_results", {})
        if rpb.get("rule_yaml"):
            rule_id = f"rpb_{bug.get('bug_type','')}_{hashlib.md5(rpb['rule_yaml'].encode()).hexdigest()[:8]}"
            try:
                pattern.get(ids=[rule_id])
            except Exception:
                pattern.add(
                    ids=[rule_id],
                    documents=[rpb["rule_yaml"]],
                    embeddings=[_encode(rpb["rule_yaml"])],
                    metadatas=[{"bug_type": bug.get("bug_type", ""), "source": "rpb_scanner"}],
                )

        state["experience_written"] = True
        logger.info(f"Experience written. episodic.count()={episodic.count()}")

    except Exception as e:
        logger.warning(f"Experience Writer failed: {e} — pipeline continues")
        state["experience_written"] = False

    return state
