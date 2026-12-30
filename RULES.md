# Rule catalog

All five currently implemented prototype rules run by default. Run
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
| POL001 | Review changes to validation configuration | Git baseline |

These are provisional engineering review signals and can flag legitimate
code. They are not proofs of type unsoundness, broken behavior, or intentional
circumvention. See [CONTRIBUTING.md](CONTRIBUTING.md) for rule admission criteria.
