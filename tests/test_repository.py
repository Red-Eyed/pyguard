import subprocess
from pathlib import Path

from pyguard.repository import changed_findings, check_repository, full_findings


def run_git(root: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)


def test_incremental_repository(tmp_path: Path) -> None:
    run_git(tmp_path, "init")
    run_git(tmp_path, "config", "user.email", "test@example.invalid")
    run_git(tmp_path, "config", "user.name", "Test")
    source = tmp_path / "example.py"
    source.write_text("legacy: object\ndef f(x: int) -> int: return 1\n")
    run_git(tmp_path, "add", ".")
    run_git(tmp_path, "commit", "-m", "baseline")

    source.write_text("legacy: object\ndef f(x: object) -> int: return 1\n")
    (tmp_path / "new.py").write_text("from typing import cast\ncast(int, 1)\n")
    findings = changed_findings(tmp_path, "HEAD")
    assert sorted(item.code for item in findings) == [
        "TYPE001", "TYPE002", "TYPE004"
    ]
    assert len(full_findings(tmp_path)) == 3


def test_committed_changes_can_be_checked_against_base(tmp_path: Path) -> None:
    run_git(tmp_path, "init")
    run_git(tmp_path, "config", "user.email", "test@example.invalid")
    run_git(tmp_path, "config", "user.name", "Test")
    source = tmp_path / "example.py"
    source.write_text("def f(x: int) -> int: return 1\n")
    run_git(tmp_path, "add", ".")
    run_git(tmp_path, "commit", "-m", "baseline")
    source.write_text("def f(x: int): return 1\n")
    run_git(tmp_path, "add", ".")
    run_git(tmp_path, "commit", "-m", "regression")
    assert not changed_findings(tmp_path, "HEAD")
    assert [item.code for item in changed_findings(tmp_path, "HEAD~1")] == [
        "TYPE004"
    ]


def test_default_checks_existing_violations_and_new_regressions(
    tmp_path: Path,
) -> None:
    run_git(tmp_path, "init")
    run_git(tmp_path, "config", "user.email", "test@example.invalid")
    run_git(tmp_path, "config", "user.name", "Test")
    source = tmp_path / "example.py"
    source.write_text("legacy: object\ndef f(x: int) -> int: return 1\n")
    run_git(tmp_path, "add", ".")
    run_git(tmp_path, "commit", "-m", "baseline")
    source.write_text("legacy: object\ndef f(x: object) -> int: return 1\n")
    (tmp_path / "ruff.toml").write_text("[lint]\nselect = ['F']\n")

    findings, baseline = check_repository(tmp_path)
    assert baseline is not None
    assert sorted(item.code for item in findings) == [
        "POL001", "TYPE001", "TYPE001", "TYPE004"
    ]
    incremental, _ = check_repository(tmp_path, changed_only=True)
    assert sorted(item.code for item in incremental) == [
        "POL001", "TYPE001", "TYPE004"
    ]


def test_unborn_repository_defaults_to_full_source_checks(tmp_path: Path) -> None:
    run_git(tmp_path, "init")
    (tmp_path / "example.py").write_text("x: object\n")
    findings, baseline = check_repository(tmp_path)
    assert baseline is None
    assert [item.code for item in findings] == ["TYPE001"]
