from tools.dep_check import check_dep_validity, extract_new_imports, parse_requirements
from pathlib import Path

DEMO_REPO = "demo/buggy_bank_api"


def test_valid_imports_pass():
    patch = "+import os\n+import sys\n"
    result = check_dep_validity(patch, DEMO_REPO)
    assert result["passed"] == True
    assert result["hallucinated"] == []


def test_hallucinated_import_fails():
    patch = "+import nonexistent_library_xyz\n"
    result = check_dep_validity(patch, DEMO_REPO)
    assert result["passed"] == False
    assert "nonexistent_library_xyz" in result["hallucinated"]


def test_from_import_extracted():
    patch = "+from pathlib import Path\n"
    imports = extract_new_imports(patch)
    assert "pathlib" in imports


def test_requirements_parsed(tmp_path):
    req = tmp_path / "requirements.txt"
    req.write_text("requests==2.28.0\npyjwt>=2.0\n# comment\n")
    reqs = parse_requirements(str(req))
    assert "requests" in reqs
    assert "pyjwt" in reqs


def test_minus_lines_not_extracted():
    patch = "-import old_library\n+import os\n"
    imports = extract_new_imports(patch)
    assert "old_library" not in imports
    assert "os" in imports


def test_empty_patch_passes():
    result = check_dep_validity("", DEMO_REPO)
    assert result["passed"] == True
