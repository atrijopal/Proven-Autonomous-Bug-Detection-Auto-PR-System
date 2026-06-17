"""
Builds semantic and pattern layers from scratch.
Safe to re-run — deletes and recreates collections.
Run once during Phase 1 setup, re-run if ChromaDB is wiped.
"""
import chromadb
from sentence_transformers import SentenceTransformer

CHROMA_PATH = ".chromadb"
MODEL = SentenceTransformer("all-MiniLM-L6-v2")

SEMANTIC_SEEDS = [
    {
        "id": "sem_jwt_expiry",
        "bug_type": "jwt_expiry_not_checked",
        "fix_strategy": "Always check exp claim before payload decode. Add boundary test with exp=now-1.",
        "outcome": "success",
    },
    {
        "id": "sem_sql_injection",
        "bug_type": "sql_injection",
        "fix_strategy": "Parameterise all queries. Never concatenate user input into SQL strings.",
        "outcome": "success",
    },
    {
        "id": "sem_division_by_zero",
        "bug_type": "division_by_zero",
        "fix_strategy": "Guard denominator before division. Raise ValueError on zero, not ZeroDivisionError.",
        "outcome": "success",
    },
    {
        "id": "sem_null_dereference",
        "bug_type": "null_dereference",
        "fix_strategy": "Add None guard before attribute access. Return early or raise TypeError with context.",
        "outcome": "success",
    },
    {
        "id": "sem_hardcoded_secret",
        "bug_type": "hardcoded_secret",
        "fix_strategy": "Move secret to environment variable. Add os.environ.get() with clear error if missing.",
        "outcome": "success",
    },
]

PATTERN_SEEDS = [
    {
        "id": "pat_jwt_semgrep",
        "bug_type": "jwt_expiry_not_checked",
        "semgrep_rule": """rules:
  - id: rpb-jwt-expiry-001
    pattern: jwt.decode($TOKEN, $SECRET, algorithms=[...])
    message: "JWT decoded without expiry verification"
    languages: [python]
    severity: ERROR""",
    },
    {
        "id": "pat_sql_semgrep",
        "bug_type": "sql_injection",
        "semgrep_rule": """rules:
  - id: rpb-sql-injection-001
    pattern: $CURSOR.execute($QUERY + $INPUT)
    message: "Potential SQL injection via string concatenation"
    languages: [python]
    severity: ERROR""",
    },
]


def seed() -> None:
    client = chromadb.PersistentClient(path=CHROMA_PATH)

    # Semantic layer
    try:
        client.delete_collection("semantic_layer")
    except Exception:
        pass
    semantic = client.create_collection("semantic_layer")
    texts = [f"{s['bug_type']}: {s['fix_strategy']}" for s in SEMANTIC_SEEDS]
    embeddings = MODEL.encode(texts).tolist()
    semantic.add(
        ids=[s["id"] for s in SEMANTIC_SEEDS],
        embeddings=embeddings,
        documents=texts,
        metadatas=[{k: v for k, v in s.items() if k != "id"} for s in SEMANTIC_SEEDS],
    )
    assert semantic.count() == len(SEMANTIC_SEEDS), (
        f"Expected {len(SEMANTIC_SEEDS)}, got {semantic.count()}"
    )

    # Pattern layer
    try:
        client.delete_collection("pattern_layer")
    except Exception:
        pass
    pattern = client.create_collection("pattern_layer")
    p_texts = [f"{p['bug_type']}: {p['semgrep_rule']}" for p in PATTERN_SEEDS]
    p_embeddings = MODEL.encode(p_texts).tolist()
    pattern.add(
        ids=[p["id"] for p in PATTERN_SEEDS],
        embeddings=p_embeddings,
        documents=p_texts,
        metadatas=[{k: v for k, v in p.items() if k != "id"} for p in PATTERN_SEEDS],
    )
    assert pattern.count() == len(PATTERN_SEEDS)

    # Episodic layer — empty at seed time
    try:
        client.delete_collection("episodic_layer")
    except Exception:
        pass
    client.create_collection("episodic_layer")

    print(
        f"[OK] ChromaDB seeded: semantic={semantic.count()}, "
        f"pattern={pattern.count()}, episodic=0"
    )


if __name__ == "__main__":
    seed()
