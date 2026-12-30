import sys

from pyguard.rules import check_source


def mapping_codes(source: str) -> list[str]:
    return [finding.code for finding in check_source("example.py", source)]


def test_mapping_contracts_and_aliases() -> None:
    assert mapping_codes(
        "from collections.abc import Mapping as M\n"
        "from typing import Dict, TypeAlias\n"
        "Lookup = M[str, int]\n"
        "Nested: TypeAlias = list[Lookup]\n"
        "async def load(a: Lookup, b: 'Dict[str, int]') -> Nested: ...\n"
    ) == ["MAP001", "MAP001", "MAP001"]


def test_fixed_schema_and_optional_fields() -> None:
    assert mapping_codes(
        "from typing import TypedDict, NotRequired, Required\n"
        "class Base(TypedDict):\n"
        "    identifier: int\n"
        "    label: NotRequired[str]\n"
        "class Record(Base, total=False):\n"
        "    enabled: bool\n"
        "    version: Required[int]\n"
        "def read(record: Record, key: str) -> None:\n"
        "    record['identifier']\n"
        "    record.get('label')\n"
        "    record.get('enabled')\n"
        "    record.get('identifier')\n"
        "    record.get('version')\n"
        "    record.get(key)\n"
    ) == ["MAP002", "MAP002", "MAP002"]


def test_functional_typeddict() -> None:
    assert mapping_codes(
        "from typing import TypedDict, NotRequired\n"
        "Record = TypedDict('Record', {'id': int, 'label': NotRequired[str]})\n"
        "def read(record: Record) -> None:\n"
        "    record.get('label')\n"
        "    record.get('id')\n"
    ) == ["MAP002"]


def test_mapping_get_retains_evidence_from_guard() -> None:
    assert mapping_codes(
        "def read(items) -> None:\n"
        "    for item in items:\n"
        "        if not isinstance(item, dict):\n"
        "            raise ValueError\n"
        "        item.get('status')\n"
    ) == ["MAP002"]


def test_mapping_get_and_unrelated_methods() -> None:
    assert mapping_codes(
        "from collections.abc import Mapping\n"
        "from queue import Queue\n"
        "def read(items: Mapping[str, int], queue: Queue[int]) -> None:\n"
        "    items.get('id')\n"
        "    queue.get()\n"
        "    client.get('resource')\n"
        "    values = {'name': 1}\n"
        "    values.get('name')\n"
        "    values = client\n"
        "    values.get('resource')\n"
    ) == ["MAP001", "MAP002", "MAP002"]


def test_mapping_alias_and_scope_shadowing() -> None:
    assert mapping_codes(
        "Lookup = dict[str, int]\n"
        "def f(values: Lookup) -> None:\n"
        "    values.get('key')\n"
        "    [values.get() for values in queues]\n"
        "    def inner(values: Queue) -> None:\n"
        "        values.get('item')\n"
        "    values.get('key')\n"
    ) == ["MAP001", "MAP002", "MAP002"]


def test_valid_other_types_and_literal_metadata() -> None:
    assert not mapping_codes(
        "from typing import Annotated, Literal\n"
        "def f(x: Annotated[int, 'dict']) -> Literal['Mapping']: ...\n"
        "def g(items: list[int], key: int) -> int: return items[key]\n"
    )

def test_pep695_alias_on_supported_python() -> None:
    if sys.version_info >= (3, 12):
        assert mapping_codes(
            "type Index = dict[str, int]\n"
            "def read(index: Index) -> int: return index.get('id', 0)\n"
        ) == ["MAP001", "MAP002"]
