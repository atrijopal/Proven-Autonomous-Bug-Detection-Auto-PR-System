import pytest
import chromadb
import shutil
from pathlib import Path

CHROMA_TEST_PATH = ".chromadb_test"


@pytest.fixture(scope="module", autouse=True)
def seeded_db():
    import scripts.seed_chromadb as seed_module
    original = seed_module.CHROMA_PATH
    seed_module.CHROMA_PATH = CHROMA_TEST_PATH
    seed_module.seed()
    seed_module.CHROMA_PATH = original
    yield
    shutil.rmtree(CHROMA_TEST_PATH, ignore_errors=True)


def get_client():
    return chromadb.PersistentClient(path=CHROMA_TEST_PATH)


def test_semantic_layer_has_5_entries():
    client = get_client()
    semantic = client.get_collection("semantic_layer")
    assert semantic.count() == 5


def test_pattern_layer_has_2_entries():
    client = get_client()
    pattern = client.get_collection("pattern_layer")
    assert pattern.count() == 2


def test_episodic_layer_is_empty():
    client = get_client()
    episodic = client.get_collection("episodic_layer")
    assert episodic.count() == 0


def test_semantic_query_returns_jwt_for_jwt_query():
    client = get_client()
    from sentence_transformers import SentenceTransformer
    model = SentenceTransformer("all-MiniLM-L6-v2")
    semantic = client.get_collection("semantic_layer")
    results = semantic.query(
        query_embeddings=[model.encode("jwt token expiry not verified").tolist()],
        n_results=1,
    )
    assert results["ids"][0][0] == "sem_jwt_expiry"


def test_seed_is_idempotent():
    import scripts.seed_chromadb as seed_module
    original = seed_module.CHROMA_PATH
    seed_module.CHROMA_PATH = CHROMA_TEST_PATH
    seed_module.seed()
    seed_module.CHROMA_PATH = original
    client = get_client()
    semantic = client.get_collection("semantic_layer")
    assert semantic.count() == 5


def test_reset_episodic_preserves_semantic():
    import scripts.reset_episodic as reset_module
    original = getattr(reset_module, "CHROMA_PATH", ".chromadb")
    reset_module.CHROMA_PATH = CHROMA_TEST_PATH

    client = get_client()
    episodic = client.get_collection("episodic_layer")
    episodic.add(ids=["ep_test"], documents=["test"], embeddings=[[0.1] * 384])
    assert episodic.count() == 1

    reset_module.reset()
    reset_module.CHROMA_PATH = original

    episodic_after = client.get_collection("episodic_layer")
    assert episodic_after.count() == 0

    semantic = client.get_collection("semantic_layer")
    assert semantic.count() == 5
