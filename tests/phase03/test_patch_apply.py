import pytest
import shutil
from pathlib import Path
from tools.patch_apply import snapshot_repo, apply_patch, restore_checkpoint, cleanup_checkpoint, PatchApplicationError

DEMO_REPO = "demo/buggy_bank_api"


@pytest.fixture
def fresh_repo(tmp_path):
    dst = tmp_path / "repo"
    shutil.copytree(DEMO_REPO, str(dst))
    return str(dst)


def test_snapshot_creates_copy(fresh_repo, tmp_path):
    checkpoint = snapshot_repo(fresh_repo, str(tmp_path / "ckpt"))
    Path(tmp_path / "ckpt").mkdir(exist_ok=True)
    checkpoint = snapshot_repo(fresh_repo, str(tmp_path))
    assert Path(checkpoint).exists()
    assert (Path(checkpoint) / "src" / "calculator.py").exists()


def test_restore_checkpoint_reverts_change(fresh_repo, tmp_path):
    checkpoint = snapshot_repo(fresh_repo, str(tmp_path))
    f = Path(fresh_repo) / "src" / "calculator.py"
    original = f.read_text()
    f.write_text("# MODIFIED\n" + original)
    assert f.read_text() != original
    restore_checkpoint(fresh_repo, checkpoint)
    assert f.read_text() == original


def test_apply_valid_patch(fresh_repo, tmp_path):
    # Build a correct patch for the actual 2-line calculator.py
    calc = (Path(fresh_repo) / "src" / "calculator.py").read_text()
    lines = calc.splitlines()
    n = len(lines)
    patch = (
        f"--- a/src/calculator.py\n"
        f"+++ b/src/calculator.py\n"
        f"@@ -1,{n} +1,{n + 2} @@\n"
        f" {lines[0]}\n"
        f"-{lines[1]}\n"
        f"+    if rate <= 0:\n"
        f"+        raise ValueError('Rate must be positive')\n"
        f"+{lines[1]}\n"
    )
    apply_patch(fresh_repo, patch)
    content = (Path(fresh_repo) / "src" / "calculator.py").read_text()
    assert "ValueError" in content


def test_apply_invalid_patch_raises(fresh_repo):
    with pytest.raises(PatchApplicationError):
        apply_patch(fresh_repo, "this is not a valid patch at all")


def test_cleanup_removes_checkpoint(fresh_repo, tmp_path):
    checkpoint = snapshot_repo(fresh_repo, str(tmp_path))
    assert Path(checkpoint).exists()
    cleanup_checkpoint(checkpoint)
    assert not Path(checkpoint).exists()
