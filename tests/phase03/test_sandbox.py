import pytest
import subprocess
from pathlib import Path
from tools.sandbox import run_tests_in_sandbox, SandboxResult


@pytest.fixture(autouse=True)
def check_docker():
    result = subprocess.run(["docker", "info"], capture_output=True, timeout=15)
    if result.returncode != 0:
        pytest.skip("Docker not running")


def test_sandbox_returns_sandbox_result():
    result = run_tests_in_sandbox("demo/buggy_bank_api", "tests/.gitkeep")
    assert isinstance(result, SandboxResult)


def test_sandbox_no_tests_file_fails_gracefully():
    result = run_tests_in_sandbox("demo/buggy_bank_api", "tests/nonexistent_test.py")
    assert result.passed == False


def test_sandbox_passing_test():
    test_path = Path("demo/buggy_bank_api/tests/test_trivial.py")
    test_path.write_text("def test_always_passes(): assert True\n", encoding="utf-8")
    try:
        result = run_tests_in_sandbox("demo/buggy_bank_api", "tests/test_trivial.py")
        assert result.passed == True
    finally:
        test_path.unlink(missing_ok=True)


def test_sandbox_failing_test():
    test_path = Path("demo/buggy_bank_api/tests/test_trivial_fail.py")
    test_path.write_text("def test_always_fails(): assert False\n", encoding="utf-8")
    try:
        result = run_tests_in_sandbox("demo/buggy_bank_api", "tests/test_trivial_fail.py")
        assert result.passed == False
    finally:
        test_path.unlink(missing_ok=True)
