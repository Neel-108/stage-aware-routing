"""Tests for D7 patch cleaning (synthetic diffs only)."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import clean_patches as cp  # noqa: E402


def new_file(path, body="x"):
    return (f"diff --git a/{path} b/{path}\nnew file mode 100644\nindex 0000000..1111111\n--- /dev/null\n"
            f"+++ b/{path}\n@@ -0,0 +1 @@\n+{body}\n")


def modified(path):
    return (f"diff --git a/{path} b/{path}\nindex 1111111..2222222 100644\n--- a/{path}\n+++ b/{path}\n"
            f"@@ -1 +1 @@\n-old\n+new\n")


def test_removes_only_new_d7_files():
    diff = (modified("sympy/core/expr.py") + new_file("mpmath.tar.gz") + new_file("mpmath-1.3.0/mpmath/a.py")
            + new_file("reproduce_issue.py") + new_file("mamba_root/bin/python") + new_file("build.log"))
    cleaned, removed = cp.clean_diff(diff)
    assert removed == ["mpmath.tar.gz", "mpmath-1.3.0/mpmath/a.py", "mamba_root/bin/python", "build.log"]
    assert cleaned == modified("sympy/core/expr.py") + new_file("reproduce_issue.py")


def test_existing_file_on_d7_path_is_kept():
    diff = modified("toolchain/config.py") + modified("build.log")
    cleaned, removed = cp.clean_diff(diff)
    assert removed == [] and cleaned == diff


def test_d7_names_only_match_at_root():
    diff = new_file("docs/build.log") + new_file("src/mpmath-1.3.0/x.py")
    cleaned, removed = cp.clean_diff(diff)
    assert removed == [] and cleaned == diff


def test_quoted_path_and_binary_section():
    quoted = ('diff --git "a/mpmath-1.3.0/my file.py" "b/mpmath-1.3.0/my file.py"\nnew file mode 100644\n'
              'index 0000000..1111111\n--- /dev/null\n+++ "b/mpmath-1.3.0/my file.py"\n@@ -0,0 +1 @@\n+x\n')
    binary = ("diff --git a/mpmath.tar.gz b/mpmath.tar.gz\nnew file mode 100644\nindex 0000000..1111111\n"
              "GIT binary patch\nliteral 3\nKcmZ?wbN~P+\n\n")
    cleaned, removed = cp.clean_diff(modified("a.py") + quoted + binary)
    assert removed == ["mpmath-1.3.0/my file.py", "mpmath.tar.gz"] and cleaned == modified("a.py")


def test_empty_and_unknown_header():
    assert cp.clean_diff("") == ("", [])
    with pytest.raises(ValueError):
        cp.clean_diff("diff --git weird header\n")


def test_command_keeps_original_and_refuses_overwrite(tmp_path):
    run = tmp_path / "baseline.jsonl"
    rows = [{"instance_id": "t1", "predicted_diff": modified("a.py") + new_file("mpmath.tar.gz"),
             "changed_files": ["a.py", "mpmath.tar.gz"]},
            {"instance_id": "t2", "predicted_diff": modified("b.py"), "changed_files": ["b.py"]}]
    run.write_text("".join(json.dumps(r) + "\n" for r in rows))
    before = run.read_bytes()
    argv = ["--run", str(run), "--out", str(tmp_path / "clean.jsonl"), "--removed", str(tmp_path / "removed.json")]
    cp.main(argv)
    assert run.read_bytes() == before
    out = [json.loads(l) for l in open(tmp_path / "clean.jsonl")]
    assert out[0]["predicted_diff"] == modified("a.py") and out[0]["changed_files"] == ["a.py"]
    assert out[0]["d7_removed"] == ["mpmath.tar.gz"] and out[1]["predicted_diff"] == modified("b.py")
    assert json.load(open(tmp_path / "removed.json")) == {"t1": ["mpmath.tar.gz"]}
    with pytest.raises(FileExistsError):
        cp.main(argv)
    with pytest.raises(SystemExit):
        cp.main(["--run", str(run), "--out", str(run), "--removed", str(tmp_path / "r2.json")])


def test_unquoted_paths_with_spaces():
    diff = new_file("mpmath-1.3.0/my docs/a b.py") + modified("src/my module.py")
    binary = ("diff --git a/mpmath-1.3.0/plot one.png b/mpmath-1.3.0/plot one.png\nnew file mode 100644\n"
              "index 0000000..1111111\nBinary files /dev/null and b/mpmath-1.3.0/plot one.png differ\n")
    cleaned, removed = cp.clean_diff(diff + binary)
    assert removed == ["mpmath-1.3.0/my docs/a b.py", "mpmath-1.3.0/plot one.png"]
    assert cleaned == modified("src/my module.py")
