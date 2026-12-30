# Design goals

Pyguard is a standalone static analyzer for Python engineering policies.

## Requirements

- Zero-configuration operation with strong built-in defaults.
- Deterministic, actionable diagnostics and stable rule identifiers. A finding
  identifies the concrete evidence, engineering rationale, remediation, invalid
  workarounds, and when independent review is appropriate. Diagnostics are
  suitable for both humans and automated code repair.
- Historical diagnostics expose the relevant before/after contracts. Output
  remains concise, structured, and distinct from untrusted source evidence.
- Full-checkout and Git-baseline analysis.
- Machine-readable output and predictable exit codes for CI.
- Explicit, local and inspectable exceptions for legitimate mapping policies.
- No execution of analyzed source code, no network requirement, and no runtime
  dependency on an LLM or coding-agent framework.
- New default rules must demonstrate incremental value over established static
  analysis tools and be supported by representative tests.

See [CONTRIBUTING.md](CONTRIBUTING.md) for rule admission criteria.

## Limitations

The current implementation is syntactic, not a type inference engine.
It can miss indirect aliases, shadowing, dynamic imports, overloaded functions,
and complex annotation changes. Mapping diagnostics do not replace full type
inference or resolve imported TypedDict schemas; see [RULES.md](RULES.md). Contract comparisons match names within
the same source file. Baseline matching uses per-file rule/evidence counts.

Validation configuration changes are reported for review; the analyzer does not
determine whether every edit strengthens or weakens a policy. A Git checkout is
required. Ignored untracked files, submodules, symlinks, and non-UTF-8 source
files are outside the current scan scope.

## Non-goals

Replace a type checker, duplicate established lint rules, execute target
projects, or provide a general-purpose agent orchestration framework.
