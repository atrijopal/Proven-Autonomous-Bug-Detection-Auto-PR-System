# CLAUDE.md — PS-01 Project Context

## Repository
GitHub: https://github.com/atrijopal/Proven-Autonomous-Bug-Detection-Auto-PR-System

## What this project is
Autonomous bug detection and auto-repair pipeline (PS-01). Phases 1–3 complete. Phases 4–6 are stubs.

## Key commands
```bash
# Run the pipeline
python main.py

# Run all tests
pytest tests/phase02/ tests/phase03/ tests/test_spine_integration.py -v --timeout=300

# Seed ChromaDB with example repairs
python scripts/seed_chromadb.py

# Build sandbox Docker image (needed for Phase 3)
docker build -t ps01-sandbox sandbox/

# Push missing prompts to LangSmith Hub
python prompts/registry.py
```

## Credentials
All secrets are in `creds.txt` (gitignored) and `.env` (gitignored). Never commit either file.
- `NIM_API_KEY`: NVIDIA NIM for LLM inference
- `GITHUB_TOKEN`: pushing PRs, needs `repo` scope
- `LANGSMITH_API_KEY`: LangSmith tracing + prompt hub

## Architecture
- `pipeline.py` — LangGraph state machine; Phase 3 fully wired
- `agents/` — repo_mapper, static_analyzer, dep_analyzer, bug_investigator, witness_test_agent, fix_agent
- `tools/` — code_graph, blast_radius, proc_env, sandbox, patch_apply, dep_check
- `selector.py` — pure Python selector: rank_candidates(), next_best_unevaluated()
- `prompts/registry.py` — LangSmith Hub pull with HARDCODED_PROMPTS fallback
- `state_schema.py` — typed state dict + validate_state_preconditions() (uses `is None` check, not truthiness)
- `llm_provider.py` — NVIDIA NIM httpx client
- `llm_contracts.py` — parse_agent_output() + extract_json_object()
- `demo/buggy_bank_api/` — demo repo with 3 seeded bugs + CVE-2023-32681
- `sandbox/Dockerfile` — python:3.11.9-slim + pytest; repo volume-mounted at runtime
- `tests/phase02/` — 27 unit tests (all passing)
- `tests/phase03/` — 24 unit tests (all passing; 4 require Docker)
- `tests/test_spine_integration.py` — 9 spine tests: 4 Phase 2 + 5 Phase 3 active; 3 Phase 4–6 skipped

## Known issues
- LangSmith `bug-investigator-security` prompt missing from Hub (never pushed) — hardcoded fallback covers it
- LangSmith trace ingest 403 on free plan after heavy test usage — tracing non-blocking, agents work fine
- `demo/buggy_bank_api` has no `.git` (inner repo removed during GitHub push) — G1b always skips (g1_skipped=True); deferred to Phase 4 HITL

## Phase gate results

### Phase 2 — PASSED (2026-06-16)
- Wall time: 22.8s (budget <90s)
- Detection: 3/3 seeded bugs + CVE-2023-32681
- Tests: 31 passed, 7 skipped, 0 failures
- Top bug: jwt_expiry_not_checked (CRITICAL) → risk_level HIGH

### Phase 3 — PASSED (2026-06-18)
- All 3 Phase 3 agents implemented: witness_test_agent (Codestral-22b), fix_agent (DeepSeek-Coder-V2), selector_and_repair_node
- Tools: sandbox.py (Docker), patch_apply.py (checkpoint/restore), dep_check.py (G5)
- Tests: 24/24 passed (includes live Docker sandbox tests)
- Gates: G1a (witness RED), G1b (skippable), G2 (witness GREEN after fix), G3 (full regression), G5 (dep validity)
- Docker image: ps01-sandbox (python:3.11.9-slim + pytest)

## Architecture note — field naming
- `estimated_kill_rate`: static proxy score set by fix_agent. NEVER use `kill_rate`.
- `actual_kill_rate`: set to `None` in Phase 3; filled in Phase 4 by mutmut.
- `decision`: must be `"PR"` | `"ISSUE"` | `"ABSTAIN"` | `None` only.
