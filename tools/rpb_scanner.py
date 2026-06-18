import hashlib
import json
import logging
import re
import subprocess
from pathlib import Path

from llm_cache import cached_complete
from llm_provider import LLMProvider

logger = logging.getLogger("ps01.rpb_scanner")
provider = LLMProvider("meta/llama-3.1-8b-instruct")

SEMGREP_TEMPLATES = {
    "division_by_zero": """rules:
  - id: rpb-division-by-zero-{{RULE_SUFFIX}}
    pattern: |
      def {{FUNC_NAME}}(..., {{DENOMINATOR_PARAM}}, ...):
          ...
          ... / {{DENOMINATOR_PARAM}} ...
    message: "Division by zero: {{DENOMINATOR_PARAM}} is not validated before division"
    languages: [python]
    severity: ERROR
    metadata:
      generated_by: ps01-rpb-scanner
      bug_file: {{BUG_FILE}}
""",
    "sql_injection": """rules:
  - id: rpb-sql-injection-{{RULE_SUFFIX}}
    pattern: $CURSOR.execute({{QUERY_VAR}} + $INPUT)
    message: "SQL injection: string concatenation in cursor.execute — parameterise query"
    languages: [python]
    severity: ERROR
    metadata:
      generated_by: ps01-rpb-scanner
      bug_file: {{BUG_FILE}}
""",
    "jwt_expiry_not_checked": """rules:
  - id: rpb-jwt-expiry-{{RULE_SUFFIX}}
    pattern: jwt.decode($TOKEN, $SECRET, algorithms=[...], options={"verify_exp": False})
    message: "JWT decoded without expiry verification"
    languages: [python]
    severity: ERROR
    metadata:
      generated_by: ps01-rpb-scanner
      bug_file: {{BUG_FILE}}
""",
}


def generate_semgrep_rule(bug_type: str, bug: dict, patch_context: str) -> str | None:
    template = SEMGREP_TEMPLATES.get(bug_type)
    if not template:
        logger.info(f"No RPB template for bug type: {bug_type}")
        return None

    role = (
        "You are a semgrep rule slot-filler. "
        "Given a template with {{SLOT}} markers and context, fill ONLY the slots. "
        "Return a JSON object mapping slot names to values. No YAML, no explanation."
    )
    prompt = f"""Template slots to fill:
{{{{RULE_SUFFIX}}}}: a short unique suffix (e.g. 'calc-rate')
{{{{FUNC_NAME}}}}: the function name containing the bug
{{{{DENOMINATOR_PARAM}}}}: the parameter that caused the division by zero (for division_by_zero only)
{{{{BUG_FILE}}}}: '{bug.get("bug_file", "")}'
{{{{QUERY_VAR}}}}: the query variable name (for sql_injection only)

Bug context:
  file: {bug.get("bug_file")}
  line: {bug.get("bug_line")}
  type: {bug_type}
  causal chain: {bug.get("causal_chain", "")[:200]}

Patch context (first 5 lines):
{chr(10).join(patch_context.split(chr(10))[:5])}

Return ONLY a JSON object with the slot values. Example:
{{"RULE_SUFFIX": "calc-rate", "FUNC_NAME": "calculate_interest", "DENOMINATOR_PARAM": "rate", "BUG_FILE": "src/calculator.py"}}"""

    try:
        raw = cached_complete(provider, role, prompt)
        clean = raw.strip().removeprefix("```json").removesuffix("```").strip()
        slots = json.loads(clean)
    except Exception as e:
        logger.warning(f"RPB slot-fill failed: {e}")
        slots = {
            "RULE_SUFFIX": bug.get("bug_file", "unknown").replace("/", "-"),
            "FUNC_NAME": "*",
            "DENOMINATOR_PARAM": "*",
            "BUG_FILE": bug.get("bug_file", ""),
            "QUERY_VAR": "$QUERY",
        }

    filled = template
    for key, value in slots.items():
        filled = filled.replace(f"{{{{{key}}}}}", str(value))
    return filled


def run_rpb_scan(rule_yaml: str, repo_path: str) -> dict:
    rule_file = Path(repo_path) / ".ps01_rpb_rule.yaml"
    rule_file.write_text(rule_yaml)

    try:
        result = subprocess.run(
            ["semgrep", "--config", str(rule_file), repo_path, "--json", "-q"],
            capture_output=True, text=True, timeout=30,
        )
        data = json.loads(result.stdout) if result.stdout else {"results": []}
        instances = [
            {
                "file": r.get("path"),
                "line": r.get("start", {}).get("line"),
                "message": r.get("extra", {}).get("message"),
            }
            for r in data.get("results", [])
        ]
    except Exception as e:
        logger.warning(f"RPB scan failed: {e}")
        instances = []
    finally:
        rule_file.unlink(missing_ok=True)

    return {
        "sibling_count": len(instances),
        "instances": instances,
        "rule_yaml": rule_yaml,
    }


def write_rule_to_chromadb(bug_type: str, rule_yaml: str) -> None:
    try:
        import chromadb
        from sentence_transformers import SentenceTransformer

        client = chromadb.PersistentClient(path=".chromadb")
        pattern = client.get_or_create_collection("pattern_layer")
        model = SentenceTransformer("all-MiniLM-L6-v2")
        embedding = model.encode(rule_yaml).tolist()
        rule_id = f"rpb_{bug_type}_{hashlib.md5(rule_yaml.encode()).hexdigest()[:8]}"
        pattern.add(
            ids=[rule_id],
            documents=[rule_yaml],
            embeddings=[embedding],
            metadatas=[{"bug_type": bug_type, "source": "rpb_scanner"}],
        )
        logger.info(f"RPB rule written to pattern layer: {rule_id}")
    except Exception as e:
        logger.warning(f"ChromaDB pattern write failed: {e}")
