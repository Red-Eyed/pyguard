import json

from pyguard.report import render_json, render_text
from pyguard.repository import compare_file
from pyguard.rules import check_source


def test_specific_documented_exception() -> None:
    source = (
        "def index(\n"
        "    # pyguard: allow[MAP001] -- Keys are discovered during parsing.\n"
        "    records: dict[str, int],\n"
        ") -> int:\n"
        "    return records.get('id', 0)  # pyguard: allow[MAP002] -- Open index.\n"
    )
    assert not check_source("example.py", source)
    findings = check_source("example.py", source, include_suppressed=True)
    assert [item.code for item in findings] == ["MAP001", "MAP002"]
    assert all(item.suppressed for item in findings)
    records = json.loads(render_json(findings))
    assert all(item["severity"] == "suppressed" for item in records)
    assert "2 suppressed finding(s)" in render_text(findings)
    assert "Open index" not in render_text(findings)
    assert "Open index" not in render_json(findings)


def test_invalid_and_stale_exceptions() -> None:
    sources = [
        "# pyguard: allow[MAP001]\n",
        "# pyguard: allow[MAP001] -- \n",
        "# pyguard: allow[NOT001] -- Invalid.\n",
        "# pyguard: allow[TYPE001] -- Unsupported.\n",
        "# pyguard: allow[SUP001] -- Self suppression.\n",
        "# pyguard: allow[MAP001] -- No violation.\nx = 1\n",
        "# pyguard: ignore\n",
    ]
    for source in sources:
        assert [item.code for item in check_source("example.py", source)] == [
            "SUP001"
        ]


def test_suppression_neither_blanket_nor_cross_rule() -> None:
    source = (
        "def f(data: dict[str, int]) -> object:  "
        "# pyguard: allow[MAP001] -- Open index.\n"
        "    return data.get('id')\n"
    )
    assert [item.code for item in check_source("example.py", source)] == [
        "TYPE001", "MAP002"
    ]


def test_duplicate_suppression_and_string_lookalike() -> None:
    source = (
        "# pyguard: allow[MAP001] -- Open index.\n"
        "def f(data: dict[str, int]):  # pyguard: allow[MAP001] -- Duplicate.\n"
        "    return '# pyguard: allow[SUP001]'\n"
    )
    assert [item.code for item in check_source("example.py", source)] == ["SUP001"]


def test_incremental_suppression_addition_and_removal() -> None:
    before = "def f(data: dict[str, int]): ...\n"
    after = before.rstrip() + "  # pyguard: allow[MAP001] -- Open index.\n"
    assert not compare_file("example.py", before, after)
    added = compare_file("example.py", before, after, include_suppressed=True)
    assert len(added) == 1 and added[0].suppressed
    removed = compare_file("example.py", after, before)
    assert len(removed) == 1 and not removed[0].suppressed
