import subprocess
import tomllib
from pathlib import Path

from pyguard.model import Finding
from pyguard.rules import check_contracts, check_source, new_findings

POLICY_FILES = {
    "ruff.toml",
    ".ruff.toml",
    "pyrefly.toml",
    "pyproject.toml",
    ".pre-commit-config.yaml",
    "pytest.ini",
    "conftest.py",
}
POLICY_TOOLS = ("ruff", "pyrefly", "pytest", "pyguard")


def git(root: Path, *args: str) -> str:
    process = subprocess.run(
        ["git", "-C", str(root), *args],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    return process.stdout


def repository_root(path: Path) -> Path:
    return Path(git(path, "rev-parse", "--show-toplevel").strip())


def base_path_set(root: Path, base: str) -> set[str]:
    return set(
        git(root, "ls-tree", "-r", "--name-only", "-z", base).split("\0")
    ) - {""}


def working_paths(root: Path) -> set[str]:
    return set(
        git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard")
        .split("\0")
    ) - {""}


def relevant(path: str) -> bool:
    return (
        path.endswith((".py", ".pyi"))
        or Path(path).name in POLICY_FILES
        or path.startswith(".github/workflows/")
    )


def policy_content(path: str, source: str) -> str:
    if Path(path).name != "pyproject.toml":
        return source
    tools = tomllib.loads(source).get("tool", {})
    return repr({key: tools.get(key) for key in POLICY_TOOLS})


def policy_change(path: str, before: str, after: str) -> list[Finding]:
    is_policy = (
        Path(path).name in POLICY_FILES or path.startswith(".github/workflows/")
    )
    if not is_policy or policy_content(path, before) == policy_content(path, after):
        return []
    evidence = "validation configuration changed"
    if Path(path).name == "pyproject.toml":
        old = tomllib.loads(before).get("tool", {})
        new = tomllib.loads(after).get("tool", {})
        changed = [
            f"tool.{key}" for key in POLICY_TOOLS if old.get(key) != new.get(key)
        ]
        evidence = ", ".join(changed)
    return [
        Finding(
            path=path,
            line=1,
            column=1,
            code="POL001",
            message="Validation configuration differs from the baseline.",
            evidence=evidence,
        )
    ]


def compare_file(
    path: str, before: str, after: str, *, include_source: bool = True,
    include_suppressed: bool = False
) -> list[Finding]:
    findings = policy_change(path, before, after)
    if path.endswith((".py", ".pyi")):
        if include_source:
            findings.extend(
                item
                for item in new_findings(
                    check_source(path, before, include_suppressed=True),
                    check_source(path, after, include_suppressed=True),
                )
                if include_suppressed or not item.suppressed
            )
        findings.extend(check_contracts(path, before, after))
    return findings


def changed_findings(
    root: Path, base: str, *, include_source: bool = True,
    include_suppressed: bool = False
) -> list[Finding]:
    # Validate the supplied reference before reading paths.
    revision = git(root, "rev-parse", "--verify", f"{base}^{{commit}}").strip()
    baseline_paths = base_path_set(root, revision)
    tracked = set(
        git(root, "diff", "--no-renames", "--name-only", "-z", revision, "--")
        .split("\0")
    ) - {""}
    untracked = set(
        git(root, "ls-files", "--others", "--exclude-standard", "-z")
        .split("\0")
    ) - {""}
    paths = tracked | untracked
    findings: list[Finding] = []
    for path in sorted(paths):
        if not relevant(path):
            continue
        file = root / path
        # Do not follow symlinks outside the checkout.
        if file.is_symlink():
            continue
        before = (
            git(root, "show", f"{revision}:{path}") if path in baseline_paths else ""
        )
        after = file.read_text(encoding="utf-8") if file.is_file() else ""
        if before != after:
            findings.extend(
                compare_file(
                    path, before, after, include_source=include_source,
                    include_suppressed=include_suppressed,
                )
            )
    return findings


def full_findings(
    root: Path, *, include_suppressed: bool = False
) -> list[Finding]:
    paths = working_paths(root)
    findings: list[Finding] = []
    for path in sorted(paths):
        file = root / path
        if path.endswith((".py", ".pyi")) and file.is_file() and not file.is_symlink():
            findings.extend(
                check_source(
                    path, file.read_text(encoding="utf-8"),
                    include_suppressed=include_suppressed,
                )
            )
    return findings


def default_baseline(root: Path) -> str | None:
    try:
        return git(root, "rev-parse", "--verify", "HEAD^{commit}").strip()
    except subprocess.CalledProcessError:
        # An unborn repository is a valid input, but a broken HEAD is not.
        ref = git(root, "symbolic-ref", "--quiet", "HEAD").strip()
        result = subprocess.run(
            ["git", "-C", str(root), "show-ref", "--verify", "--quiet", ref],
            capture_output=True,
            check=False,
        )
        if result.returncode == 1:
            return None
        raise


def check_repository(
    root: Path, *, base: str | None = None, changed_only: bool = False,
    include_suppressed: bool = False
) -> tuple[list[Finding], str | None]:
    baseline = base if base is not None else default_baseline(root)
    if baseline is None:
        return full_findings(root, include_suppressed=include_suppressed), None
    if changed_only:
        findings = changed_findings(
            root, baseline, include_suppressed=include_suppressed
        )
    else:
        findings = full_findings(root, include_suppressed=include_suppressed)
        findings.extend(changed_findings(root, baseline, include_source=False))
    return sorted(
        findings, key=lambda item: (item.path, item.line, item.column, item.code)
    ), baseline
