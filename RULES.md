# Rule catalog

All currently implemented prototype rules run by default. Run
`pyguard rules` to list them or `pyguard explain CODE` for remediation.

The authoritative source and rule metadata live in
[src/pyguard/rules.py](src/pyguard/rules.py); repository-level comparison lives
in [src/pyguard/repository.py](src/pyguard/repository.py).

| ID | Policy | Analysis |
| --- | --- | --- |
| TYPE001 | Review explicitly broad annotations | Source |
| TYPE002 | Review typing casts | Source |
| TYPE003 | Review diagnostic suppressions and no-type-check decorators | Source |
| TYPE004 | Review removal or obvious broadening of existing annotations | Git baseline |
| MAP001 | Require statically defined mapping contracts in function signatures | Source |
| MAP002 | Review dynamic mapping lookups and optional access to required fields | Source |
| SUP001 | Reject invalid, unjustified, or unused Pyguard exceptions | Source |
| POL001 | Review changes to validation configuration | Git baseline |

These are provisional engineering review signals and can flag legitimate
code. They are not proofs of type unsoundness, broken behavior, or intentional
circumvention. See [CONTRIBUTING.md](CONTRIBUTING.md) for rule admission criteria.


## Mapping policies

`MAP001` checks all function parameter and return annotations, including
nested type expressions and simple aliases declared in the same module.
`dict`, `Mapping`, `MutableMapping`, and common dynamic mapping types have
open key sets. Fixed-schema `TypedDict` types, dataclasses and other explicit
domain models are allowed. A genuine runtime lookup table can use a documented
exception.

`MAP002` checks `get()` calls on mapping receivers identified by local
annotations, simple assignments or constructors, and simple `isinstance`
guards. For recognized local TypedDict definitions, it allows literal access
with `get()` to declared optional fields and reports required, undeclared or
nonliteral keys. It does not flag arbitrary methods named `get` on unknown
receivers.

### Comparative rationale

- [Python's TypedDict specification](https://typing.python.org/en/latest/spec/typeddict.html)
  deliberately permits nonliteral `get()` lookups for introspection.
  Pyguard's policy is stricter because a valid lookup can still obscure a
  domain contract.
- [Pyrefly's documented errors](https://pyrefly.org/en/docs/error-kinds/)
  include invalid TypedDict keys. Pyguard delegates ordinary type correctness
  and indexed access to the type checker.
- [Ruff's rule catalog](https://docs.astral.sh/ruff/rules/) includes
  SIM401, SIM910 and RUF056, covering specific lookup simplifications rather
  than requiring closed-schema contracts. Ruff's RUF100 provides precedent
  for detecting stale exceptions.

The mapping checks are intentionally syntactic and provisional: they do not
infer arbitrary expression types, resolve cross-module schemas, analyze every
control-flow path, recognize all shadowed names, or determine the value of a
nonliteral key. They can miss aliases or lookups on values returned from APIs,
and can report a nonliteral key even if a type checker knows its value.
No blanket prohibition on dictionary literals or indexing is implemented.
Representative positive and negative examples are tested in
`tests/test_mapping.py`; exceptions are tested in
`tests/test_suppressions.py`.

## Exceptions

`MAP001` and `MAP002` support a local directive with a single rule code and a
non-empty reason, on the diagnostic's starting line or on the immediately
preceding comment-only line. `SUP001` reports invalid, unknown, unsupported,
duplicate and unused directives. Other rules remain non-suppressible.
Exceptions record developer intent; Pyguard cannot verify that a reason is
factually correct or that a human approved it.
