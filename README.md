# Proven Autonomous Bug Detection & Auto-PR System

An autonomous multi-agent pipeline that ingests a code repository, builds a knowledge graph, detects bugs and CVEs via static analysis, generates a witness test to confirm the bug, patches the code, and validates the fix end-to-end — without human intervention.

## Phase status

| Phase | Description | Status |
|-------|-------------|--------|
| 1 | Project scaffold, state schema, LangGraph skeleton | ✅ Complete |
| 2 | Repo ingestion, static analysis, LLM reasoning | ✅ Complete — 22.8s wall time |
| 3 | Core repair loop: witness test → fix → sandbox validation | ✅ Complete — 24/24 tests pass |
| 4 | Mutation testing, HITL approval | 🔲 Stub |
| 5 | Adversary agent (7-attack red-team) | 🔲 Stub |
| 6 | PR author, evidence chain, auto-PR | 🔲 Stub |

## What it does

Given a repository path, the system runs a full bug-to-fix pipeline:

1. **Maps the codebase** (repo_mapper): language/framework summary + code knowledge graph via tree-sitter + networkx
2. **Detects bugs** (static_analyzer): semgrep + bandit with custom rules, ranks findings by severity
3. **Audits dependencies** (dep_analyzer): pip-audit to surface known CVEs
4. **Investigates the top bug** (bug_investigator): ChromaDB retrieval of past repairs → LLM causal chain, blast radius, risk classification
5. **Generates a witness test** (witness_test_agent / Codestral-22b): writes a pytest that goes RED on the buggy code, GREEN on a good commit — up to 3 regeneration rounds
6. **Generates fix candidates** (fix_agent / DeepSeek-Coder-V2): 3 strategies (defensive, input_validation, contract_enforcement), each ranked by `estimated_kill_rate × test_alignment / blast_radius_norm`
7. **Selector + repair loop**: applies each candidate patch into a Docker sandbox (`--network none`, `--memory 512m`), runs G2 (witness GREEN) + G3 (full regression) + G5 (no hallucinated imports); restores checkpoint on any failure; promotes the first passing candidate

The pipeline outputs `state["decision"]`: `"PR"` (low-risk fix), `"ISSUE"` (high-risk, needs review), or `"ABSTAIN"` (no candidate passed all gates).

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

Build the sandbox Docker image (required for Phase 3):
```bash
docker build -t ps01-sandbox sandbox/
```

## Run

```bash
python main.py
```

Or directly:
```python
from pipeline import run_pipeline
state = run_pipeline(repo_path="demo/buggy_bank_api", target_bug_id="bug_1_division_by_zero")
print(state["decision"])       # "PR" | "ISSUE" | "ABSTAIN"
print(state["witness_test"])   # test code + gate results
print(state["candidates"])     # ranked fix candidates
```

## Test

```bash
# Phase 2 unit tests
pytest tests/phase02/ -v --timeout=60

# Phase 3 unit tests (Docker must be running for sandbox tests)
pytest tests/phase03/ -v --timeout=60

# Spine integration test (full pipeline on bug_1)
pytest tests/test_spine_integration.py -v --timeout=300
```

Phase 3 result: **24 passed, 0 failed** (includes 4 live Docker sandbox tests).

## Architecture

```
run_pipeline()
├── T0  input_sanitiser               (sync)
├─┬─ parallel_init_node               (ThreadPoolExecutor, max_workers=3)
│ ├── A1  repo_mapper                 llama-3.1-8b-instruct + tree-sitter
│ ├── A2  static_analyzer             semgrep + bandit (custom rules in .semgrep/)
│ └──     dep_analyzer                pip-audit --no-deps --disable-pip
├── A3  bug_investigator_node         ChromaDB retrieval → llama-3.3-70b-instruct
│
│   ── Phase 3 ──────────────────────────────────────────────────────────
├── witness_test_node                 Codestral-22b, up to 3 rounds
│   ├── G1a: witness RED on buggy
│   └── G1b: witness GREEN on pre-bug commit (skips if no git history)
├── fix_agent_node                    DeepSeek-Coder-V2, 3 strategies
│   └── rank_candidates()            value_score = kill_rate × alignment / blast
└── selector_and_repair_node          iterative loop over candidates
    ├── snapshot_repo()               checkpoint before each apply_patch
    ├── apply_patch()                 patch -p1 fallback → git apply
    ├── G2: witness GREEN after fix   Docker sandbox, --network none
    ├── G3: full regression suite     Docker sandbox
    ├── G5: dep_check (no hallucinations)
    ├── on pass → decision = PR/ISSUE, cleanup checkpoint
    └── on fail → restore_checkpoint, mark candidate failed, try next
```

Routing after repair: `LOW` risk success → `"PR"` → adversary agent (Phase 5); `HIGH` risk success → `"ISSUE"` → human approval; `ABSTAIN` → human abstention node.

## Stack

- **LLM inference**: NVIDIA NIM (Codestral-22b for witness, DeepSeek-Coder-V2 for fix, llama-3.3-70b for investigation)
- **Static analysis**: semgrep, bandit
- **Dependency audit**: pip-audit
- **Code graph**: tree-sitter-python + networkx
- **Vector retrieval**: ChromaDB
- **Sandbox**: Docker (`python:3.11.9-slim` + pytest, network-isolated)
- **Tracing**: LangSmith
- **Orchestration**: LangGraph
