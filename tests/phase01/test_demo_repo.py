import subprocess
import sys
import pytest
from pathlib import Path

DEMO_REPO = Path("demo/buggy_bank_api")


def test_demo_repo_exists():
    assert DEMO_REPO.exists(), "Run scripts/create_demo_repo.sh first"


def test_demo_repo_has_required_files():
    assert (DEMO_REPO / "src" / "calculator.py").exists()
    assert (DEMO_REPO / "src" / "middleware.py").exists()
    assert (DEMO_REPO / "src" / "db" / "queries.py").exists()
    assert (DEMO_REPO / "requirements.txt").exists()


def test_demo_repo_requirements_pins_vulnerable_requests():
    content = (DEMO_REPO / "requirements.txt").read_text()
    assert "requests==2.28.0" in content, "CVE-2023-32681 test case requires requests==2.28.0"


def test_calculator_has_division_by_zero_bug():
    sys.path.insert(0, str(DEMO_REPO))
    try:
        import importlib
        import src.calculator as calc_module
        importlib.reload(calc_module)
        with pytest.raises(ZeroDivisionError):
            calc_module.calculate_interest(100.0, 0.0, 12)
    finally:
        sys.path.pop(0)


def test_demo_repo_has_git_history():
    result = subprocess.run(
        ["git", "log", "--oneline", "src/calculator.py"],
        cwd=DEMO_REPO, capture_output=True, text=True
    )
    assert result.returncode == 0
    commits = [line for line in result.stdout.strip().split("\n") if line]
    assert len(commits) >= 2, f"Need ≥2 commits, got {len(commits)}: {result.stdout}"


def test_middleware_has_jwt_bug():
    content = (DEMO_REPO / "src" / "middleware.py").read_text()
    assert "verify_exp" in content
    assert "False" in content


def test_queries_has_sql_injection():
    content = (DEMO_REPO / "src" / "db" / "queries.py").read_text()
    assert 'f"' in content or "f'" in content
