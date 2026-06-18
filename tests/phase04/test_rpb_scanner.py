import re
import pytest
from unittest.mock import patch
from tools.rpb_scanner import generate_semgrep_rule, run_rpb_scan, SEMGREP_TEMPLATES

MOCK_BUG = {
    "bug_type": "division_by_zero",
    "bug_file": "src/calculator.py",
    "bug_line": 3,
    "causal_chain": "rate=0 causes ZeroDivisionError",
}

MOCK_SLOTS_RESPONSE = '{"RULE_SUFFIX": "calc-rate", "FUNC_NAME": "calculate_interest", "DENOMINATOR_PARAM": "rate", "BUG_FILE": "src/calculator.py"}'


def test_templates_exist_for_3_bug_types():
    assert "division_by_zero" in SEMGREP_TEMPLATES
    assert "sql_injection" in SEMGREP_TEMPLATES
    assert "jwt_expiry_not_checked" in SEMGREP_TEMPLATES


def test_generate_rule_fills_slots():
    with patch("tools.rpb_scanner.cached_complete", return_value=MOCK_SLOTS_RESPONSE):
        result = generate_semgrep_rule("division_by_zero", MOCK_BUG, "--- diff ---")
    assert result is not None
    assert "{{" not in result
    assert "calculate_interest" in result
    assert "rate" in result


def test_generate_rule_returns_none_for_unknown_type():
    result = generate_semgrep_rule("unknown_bug_type", MOCK_BUG, "")
    assert result is None


def test_generate_rule_uses_fallback_on_llm_failure():
    with patch("tools.rpb_scanner.cached_complete", side_effect=Exception("LLM down")):
        result = generate_semgrep_rule("division_by_zero", MOCK_BUG, "")
    assert result is not None
    assert "{{" not in result


def test_run_rpb_scan_returns_dict_structure():
    rule = """rules:
  - id: test-rule
    pattern: assert False
    message: test
    languages: [python]
    severity: ERROR"""
    result = run_rpb_scan(rule, "demo/buggy_bank_api")
    assert "sibling_count" in result
    assert "instances" in result
    assert "rule_yaml" in result
    assert isinstance(result["sibling_count"], int)


def test_run_rpb_scan_handles_semgrep_failure(monkeypatch):
    import subprocess
    monkeypatch.setattr(
        subprocess, "run",
        lambda *a, **k: (_ for _ in ()).throw(Exception("semgrep not found")),
    )
    result = run_rpb_scan("bad yaml", "demo/buggy_bank_api")
    assert result["sibling_count"] == 0


def test_template_has_no_unfilled_slots_after_generation():
    with patch("tools.rpb_scanner.cached_complete", return_value=MOCK_SLOTS_RESPONSE):
        result = generate_semgrep_rule("division_by_zero", MOCK_BUG, "context")
    unfilled = re.findall(r'\{\{[A-Z_]+\}\}', result)
    assert unfilled == [], f"Unfilled slots found: {unfilled}"
