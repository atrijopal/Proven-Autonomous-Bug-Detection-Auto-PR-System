# CLAUDE.md — PS-01 Project Context

## Repository
GitHub: https://github.com/atrijopal/Proven-Autonomous-Bug-Detection-Auto-PR-System

## What this project is
Autonomous bug detection and auto-PR pipeline (PS-01). Phase 2 (repo ingestion + static analysis) is complete. Phases 3–6 (witness test, patch, adversary, PR author) are stubs.

## Key commands
```bash
# Run the pipeline
python main.py

# Run Phase 2 tests
pytest tests/phase02/ tests/test_spine_integration.py -v --timeout=60

# Seed ChromaDB with example repairs
python scripts/seed_chromadb.py

# Push missing prompt to LangSmith Hub (bug-investigator-security is missing)
python prompts/registry.py
```

## Credentials
All secrets are in `creds.txt` (gitignored) and `.env` (gitignored). Never commit either file.
- NIM_API_KEY: NVIDIA NIM for LLM inference
- GITHUB_TOKEN: pushing PRs, needs `repo` scope
- LANGSMITH_API_KEY: LangSmith tracing + prompt hub

## Architecture
- `pipeline.py` — LangGraph state machine, Phase 2 wired
- `agents/` — repo_mapper, static_analyzer, dep_analyzer, bug_investigator
- `tools/` — code_graph (tree-sitter+networkx), blast_radius, proc_env
- `prompts/registry.py` — LangSmith Hub pull with HARDCODED_PROMPTS fallback
- `state_schema.py` — typed state dict + validate_state_preconditions()
- `llm_provider.py` — NVIDIA NIM httpx client (reads key fresh per call)
- `llm_contracts.py` — parse_agent_output() + extract_json_object()
- `demo/buggy_bank_api/` — demo repo with 3 seeded bugs + CVE-2023-32681
- `tests/phase02/` — 27 unit tests (all passing)
- `tests/test_spine_integration.py` — 4 Phase 2 spine tests (passing), 7 Phase 3–6 stubs (skipped)

## Known issues
- LangSmith `bug-investigator-security` prompt missing from Hub (never pushed) — hardcoded fallback covers it
- LangSmith trace ingest 403 on free plan after heavy test usage — tracing non-blocking, agents work fine
- LangSmith Hub/trace failures are non-blocking; HARDCODED_PROMPTS fallback always fires

## Phase 2 gate — PASSED (2026-06-16)
- Wall time: 22.8s (budget <90s)
- Detection: 3/3 seeded bugs + CVE-2023-32681
- Tests: 31 passed, 7 skipped, 0 failures
- Top bug: jwt_expiry_not_checked (CRITICAL) → risk_level HIGH
