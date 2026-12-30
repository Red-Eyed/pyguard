import os
import subprocess
import sys
from pathlib import Path

from pyguard.rules import RULES


def run_cli(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    source = Path(__file__).resolve().parents[1] / "src"
    return subprocess.run(
        [sys.executable, "-m", "pyguard", *args],
        cwd=root,
        env={**os.environ, "PYTHONPATH": str(source)},
        capture_output=True,
        text=True,
        check=False,
    )


def test_plain_command_requires_no_configuration(tmp_path: Path) -> None:
    subprocess.run(["git", "init", str(tmp_path)], check=True, capture_output=True)
    (tmp_path / "example.py").write_text("x: object\n")
    result = run_cli(tmp_path)
    assert result.returncode == 1
    assert "TYPE001" in result.stdout
    assert not (tmp_path / "pyproject.toml").exists()


def test_top_level_options_work_without_check_subcommand(tmp_path: Path) -> None:
    subprocess.run(["git", "init", str(tmp_path)], check=True, capture_output=True)
    result = run_cli(tmp_path, "--format", "json")
    assert result.returncode == 0
    assert result.stdout.strip() == "[]"


def test_catalog_exposes_every_rule(tmp_path: Path) -> None:
    result = run_cli(tmp_path, "rules")
    assert result.returncode == 0
    assert set(line.split(":")[0] for line in result.stdout.splitlines()) == set(RULES)
    catalog = (Path(__file__).resolve().parents[1] / "RULES.md").read_text()
    assert all(f"| {code} |" in catalog for code in RULES)
