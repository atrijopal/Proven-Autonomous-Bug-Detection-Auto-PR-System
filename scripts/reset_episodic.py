"""
Wipes only the episodic collection. Safe to run before every demo rehearsal.
Does NOT touch semantic or pattern layers.
"""
import chromadb

CHROMA_PATH = ".chromadb"


def reset() -> None:
    client = chromadb.PersistentClient(path=CHROMA_PATH)
    try:
        client.delete_collection("episodic_layer")
    except Exception:
        pass
    client.create_collection("episodic_layer")
    episodic = client.get_collection("episodic_layer")
    assert episodic.count() == 0
    semantic = client.get_collection("semantic_layer")
    assert semantic.count() >= 5, "semantic layer was wiped — run seed_chromadb.py"
    print(
        f"[OK] Episodic reset. semantic={semantic.count()} (preserved), episodic=0"
    )


if __name__ == "__main__":
    reset()
