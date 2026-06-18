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
    # Read with utf-8-sig so BOM (if present) is stripped — matches what git apply sees.
    calc_path = Path(fresh_repo) / "src" / "calculator.py"
    calc = calc_path.read_text(encoding="utf-8-sig")
    lines = calc.splitlines()
    # Include all file lines so hunk header counts are correct:
    # old: 1 context + 1 removed + trailing context lines
    # new: 1 context + 3 inserted + trailing context lines
    trailing = "".join(f" {l}\n" for l in lines[2:])
    old_count = 1 + 1 + len(lines[2:])
    new_count = 1 + 3 + len(lines[2:])
    patch = (
        f"--- a/src/calculator.py\n"
        f"+++ b/src/calculator.py\n"
        f"@@ -1,{old_count} +1,{new_count} @@\n"
        f" {lines[0]}\n"
        f"-{lines[1]}\n"
        f"+    if rate <= 0:\n"
        f"+        raise ValueError('Rate must be positive')\n"
        f"+{lines[1]}\n"
        + trailing
    )
    apply_patch(fresh_repo, patch)
    content = calc_path.read_text(encoding="utf-8-sig")
    assert "ValueError" in content


def test_apply_invalid_patch_raises(fresh_repo):
    with pytest.raises(PatchApplicationError):
        apply_patch(fresh_repo, "this is not a valid patch at all")


def test_cleanup_removes_checkpoint(fresh_repo, tmp_path):
    checkpoint = snapshot_repo(fresh_repo, str(tmp_path))
    assert Path(checkpoint).exists()
    cleanup_checkpoint(checkpoint)
    assert not Path(checkpoint).exists()
