import json

from pyguard.repository import compare_file
from pyguard.report import diagnostic_record, render_json, render_text
from pyguard.rules import check_contracts, check_source


def test_text_groups_guidance_but_lists_each_location() -> None:
    findings = check_source("example.py", "x: object\ny: object\n")
    output = render_text(findings)
    assert "example.py:1:4: TYPE001" in output
    assert "example.py:2:4: TYPE001" in output
    assert output.count("  Fix:") == 1
    assert output.count("  Why:") == 1
    assert output.count("  Avoid:") == 1
    assert output.count("  Review:") == 1
    assert "2 finding(s) in 1 file(s)" in output


def test_json_contains_actionable_fields() -> None:
    records = json.loads(render_json(check_source("example.py", "x: object")))
    record = records[0]
    assert record["code"] == "TYPE001"
    assert record["severity"] == "error"
    assert record["line"] == 1
    assert record["evidence"] == "object"
    assert "annotation" in record["message"]
    assert all(record[field] for field in ("intent", "remediation", "avoid", "review"))


def test_contract_diagnostic_contains_before_and_after() -> None:
    findings = check_contracts(
        "example.py",
        "def f(x: list[int]) -> int: return 1",
        "def f(x: object) -> int: return 1",
    )
    record = diagnostic_record(findings[0])
    assert record["before"] == "list[int]"
    assert record["after"] == "object"
    output = render_text(findings)
    assert 'Before: "list[int]"' in output
    assert 'After:  "object"' in output


def test_removed_annotation_has_explicit_absent_marker() -> None:
    findings = check_contracts(
        "example.py",
        "def f(x: int) -> int: return 1",
        "def f(x) -> int: return 1",
    )
    assert diagnostic_record(findings[0])["after"] is None
    assert "After:  (absent)" in render_text(findings)


def test_suppression_evidence_does_not_print_arbitrary_comment() -> None:
    findings = check_source(
        "example.py", "x = 1  # type: ignore # arbitrary comment content"
    )
    assert "arbitrary comment content" not in render_text(findings)
    assert "arbitrary comment content" not in render_json(findings)


def test_cast_evidence_does_not_print_literal_value() -> None:
    findings = check_source(
        "example.py", "from typing import cast\ncast(str, 'arbitrary string content')"
    )
    assert "arbitrary string content" not in render_text(findings)
    assert "arbitrary string content" not in render_json(findings)


def test_policy_report_identifies_changed_sections_not_values() -> None:
    findings = compare_file(
        "pyproject.toml",
        "[tool.ruff]\nfix = false\n",
        "[tool.ruff]\nfix = true\n[tool.pyrefly]\nsearch-path = ['sample']\n",
    )
    record = diagnostic_record(findings[0])
    assert record["evidence"] == "tool.ruff, tool.pyrefly"
    assert "sample" not in render_text(findings)
