from pyguard.repository import compare_file
from pyguard.rules import check_contracts, check_source, new_findings


def codes(source: str) -> list[str]:
    return [finding.code for finding in check_source("example.py", source)]


def test_nested_qualified_and_forward_annotations() -> None:
    assert codes(
        "import typing as t\n"
        "from typing import Any as A\n"
        "def f(x: list[A]) -> 'dict[str, object]': ...\n"
        "y: t.Any\n"
    ) == ["TYPE001", "MAP001", "TYPE001", "TYPE001"]


def test_valid_annotations_and_non_type_positions() -> None:
    assert not codes(
        "from typing import Annotated, Literal\n"
        "def f(x: Annotated[int, 'object']) -> Literal['Any']: ...\n"
        "message = '# noqa'\n"
        "sentinel = object()\n"
    )


def test_aliased_cast_and_suppressions() -> None:
    assert codes(
        "from typing import cast as c, no_type_check as skip\n"
        "@skip\n"
        "def f(x: int) -> str:\n"
        "    return c(str, x)  # type: ignore\n"
    ) == ["TYPE003", "TYPE002", "TYPE003"]


def test_contract_regressions() -> None:
    before = "def f(x: int, y: str) -> int: ...\n"
    after = "def f(x: object, y) -> int: ...\n"
    findings = check_contracts("x.py", before, after)
    assert [item.code for item in findings] == ["TYPE004", "TYPE004"]
    assert {item.evidence for item in findings} == {
        "f: x annotation broadened", "f: y annotation removed"
    }


def test_contract_narrowing_is_allowed() -> None:
    assert not check_contracts(
        "x.py", "def f(x: object) -> object: ...",
        "def f(x: int) -> int: ...",
    )


def test_class_method_regression() -> None:
    before = "class Model:\n    def run(self, x: int) -> int: ...\n"
    after = "class Model:\n    def run(self, x: int): ...\n"
    assert len(check_contracts("model.py", before, after)) == 1


def test_baseline_is_line_independent_and_counts_duplicates() -> None:
    before = check_source("x.py", "x: object\n")
    after = check_source("x.py", "\n\nx: object\ny: object\n")
    result = new_findings(before, after)
    assert len(result) == 1
    assert result[0].line == 4


def test_policy_changes_are_reviewed() -> None:
    before = "[tool.ruff.lint]\nselect = ['ALL']"
    after = "[tool.ruff.lint]\nselect = ['F']"
    assert compare_file("pyproject.toml", before, after)[0].code == "POL001"


def test_unrelated_metadata_does_not_trigger_policy_review() -> None:
    assert not compare_file(
        "pyproject.toml",
        "[project]\nversion = '1.0'",
        "[project]\nversion = '1.1'",
    )
