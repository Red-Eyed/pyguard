# Pyguard

A standalone, zero-configuration static analyzer for Python engineering
policies. Designed for direct use in CI and agentic development. Pyguard does
not execute project code, require an LLM or call external analysis services.

Ruff checks general code quality. Pyrefly checks type correctness. Pyguard checks
project-independent engineering policies and detects regressions against an
existing Git revision. It does not replace either tool or implement type inference.

## Usage

Install the package from this repository with your preferred Python package
manager, then use it in any Git checkout. No project-local configuration is
required. All implemented rules are enabled by default; no project-local
settings are read to disable them.

**Distribution warning:** the PyPI name `pyguard` is registered to an
unrelated package. Install this prototype directly from this repository.

```sh
pyguard
pyguard --changed
pyguard --changed --base main
pyguard --format json
pyguard rules
pyguard explain TYPE004
```

- The default command scans all tracked and non-ignored untracked Python files,
  checks historical regressions against HEAD when a commit exists, and enables
  every implemented rule. No configuration or arguments are required.
- In an unborn repository, all source checks run; the absence of a historical
  baseline is reported.
- Explicit `--changed` mode compares the working tree (including staged and untracked files)
  against a baseline revision, HEAD by default. For CI, use the merge base of
  the pull request and target branch.
- Exit status: 0 = clean, 1 = findings, 2 = operational or parse error.

## Initial rule set

| Code | Intent |
| --- | --- |
| TYPE001 | Restrict explicit broad types (`Any`, `object`) in annotations |
| TYPE002 | Detect typing casts |
| TYPE003 | Detect diagnostic suppressions and no-type-check decorators |
| TYPE004 | Detect removal or obvious broadening of existing public function annotations |
| POL001 | Require review of changes to validation configuration |

See [RULES.md](RULES.md) for the complete catalog. New rules require the
contribution criteria in [CONTRIBUTING.md](CONTRIBUTING.md).

These are deliberately conservative policy signals, not proofs of incorrectness.
For instance, `object` and casts can be legitimate. Review findings in context.
An approved-exception mechanism is planned; the initial version has no inline
suppression syntax. Rule selection is available for experimentation but must not
be treated as a security boundary.

## Diagnostic output

Diagnostics are designed for human review, coding assistants, and CI. Each
finding identifies the file, line, rule, and concrete evidence. Related
findings share one explanation and remediation guide, avoiding repetitive
output. Historical findings include the previous and current contract when
available.

```text
example.py:1:4: TYPE001: Broad type annotation.
  Evidence: "object"

Rule guidance:
TYPE001:
  Why: Broad annotations can discard useful domain information.
  Fix: Derive the annotation from the function's actual contract.
  Avoid: Substituting another broad annotation or suppressing the check.
  Review: Intentionally opaque inputs may be valid.
```

The example is abbreviated. The actual diagnostic includes the complete rule
guidance. `pyguard explain TYPE001` prints the full explanation without
scanning a project.

`pyguard --format json` emits a JSON array with a stable rule identifier,
location, message, evidence, intent, remediation, alternatives to avoid,
review guidance, and before/after fields when applicable. Use the exit status
to distinguish policy violations from incomplete checks. Operational problems
are reported on stderr with corrective guidance. Source-derived evidence is
bounded and quoted; arbitrary suppression comments and cast value expressions
are not printed.

## Reuse across repositories

Run a centrally installed package on any development host or CI runner.
Pyguard is independent of coding agents, and its deterministic exit status can
be used directly as a CI gate.

For an entire-checkout source scan, run `pyguard`.
For a pull request, use `pyguard --base BASE_SHA` (or explicit `--changed`
legacy-adoption mode), where BASE_SHA is a trusted, fetched comparison commit.
A clean CI checkout and HEAD alone cannot detect committed historical
regressions; pass a trusted base for those checks. Pin the Pyguard version or
Git revision outside the implementation agent's control.

Example CI command (replace the revision with a verified commit SHA):

```sh
uvx --from git+https://github.com/Red-Eyed/pyguard@REVISION pyguard
```

No repository-specific Pyguard configuration is needed.

Pyguard is currently an initial prototype; see [GOAL.md](GOAL.md) for the
roadmap and explicit limitations.

## Development

```sh
uv run pytest
uv run ruff check
uv run ruff format --check
uv run pyrefly check
```
