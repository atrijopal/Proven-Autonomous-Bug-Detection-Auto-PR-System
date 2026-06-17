# Proven Autonomous Bug Detection & Auto-PR System

An autonomous multi-agent pipeline that ingests a code repository, builds a knowledge graph, detects bugs and CVEs via static analysis, reasons about root causes using an LLM, and (in later phases) generates witness tests, patches, and pull requests — end to end without human intervention.

## What it does (Phase 2 — complete)

Given a repository path, the system:

1. **Maps the codebase** (A1 — repo_mapper): builds a language/framework summary and a code knowledge graph using tree-sitter + networkx
2. **Detects bugs** (A2 — static_analyzer): runs semgrep + bandit with custom rules, detects seeded bugs and ranks findings by severity
3. **Audits dependencies** (dep_analyzer): runs pip-audit to surface known CVEs (e.g. CVE-2023-32681 in `requests==2.28.0`)
4. **Investigates the top bug** (A3 — bug_investigator): retrieves similar past repairs from ChromaDB, then calls an LLM (NVIDIA NIM / llama-3.3-70b) to produce a causal chain, blast radius, and risk classification

All three init agents run in parallel; A3 runs after. Phase 2 wall time on the demo repo: **22.8s** (budget: <90s).

## Demo repo

`demo/buggy_bank_api/` — a minimal Flask-style bank API with three seeded bugs:

| ID | Bug | File |
|----|-----|------|
| bug_1 | Division by zero | `src/calculator.py` |
| bug_2 | JWT expiry not checked (auth bypass) | `src/middleware.py` |
| bug_3 | SQL injection | `src/db/queries.py` |

Plus one real CVE: `requests==2.28.0` → CVE-2023-32681.

## Setup

```bash
pip install -r requirements.txt
cp .env.example .env   # fill in NIM_API_KEY, GITHUB_TOKEN, LANGSMITH_API_KEY
```

Seed ChromaDB with example past repairs:
```bash
python scripts/seed_chromadb.py
```

## Run

```bash
python main.py
```

Or directly:
```python
from pipeline import run_pipeline
state = run_pipeline(repo_path="demo/buggy_bank_api")
print(state["risk_level"])        # HIGH
print(state["findings"][:3])      # top 3 ranked findings
```

## Test

```bash
pytest tests/phase02/ tests/test_spine_integration.py -v --timeout=60
# 31 passed, 7 skipped (Phase 3-6 stubs), 0 failures
```

## Architecture

```
run_pipeline()
├── T0  input_sanitiser          (sync)
├─┬─ parallel_init_node          (ThreadPoolExecutor, max_workers=3)
│ ├── A1  repo_mapper            llama-3.1-8b-instruct + tree-sitter
│ ├── A2  static_analyzer        semgrep + bandit (custom rules in .semgrep/)
│ └──     dep_analyzer           pip-audit --no-deps --disable-pip
└── A3  bug_investigator_node    ChromaDB retrieval → llama-3.3-70b-instruct
```

State flows through a typed `dict` validated by `state_schema.py` at each agent boundary.

## Stack

- **LLM inference**: NVIDIA NIM (meta/llama-3.3-70b-instruct, meta/llama-3.1-8b-instruct)
- **Static analysis**: semgrep, bandit
- **Dependency audit**: pip-audit
- **Code graph**: tree-sitter-python + networkx
- **Vector retrieval**: ChromaDB
- **Tracing**: LangSmith
- **Orchestration**: LangGraph (pipeline.py)
