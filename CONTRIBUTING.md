# Contributing

Pyguard is a deterministic static analyzer for Python. Contributions should
improve the precision, usefulness, or performance of its diagnostics.

## Proposing a rule

- Describe the behavior, the engineering invariant, and the expected fix.
- Provide a concise, occurrence-specific message, the exact relevant evidence,
  why it matters, actionable remediation, common invalid workarounds, and
  legitimate cases requiring review. Never invent a corrective type or change
  without sufficient evidence.
- Bound and quote source-derived excerpts. Avoid printing arbitrary comments,
  secret-bearing values, or other unnecessary source contents. Include
  before/after information when a historical diagnostic depends on a change.
- Test plain-text and machine-readable diagnostics, including repeated
  findings and incomplete checks.
- Check existing linters and type checkers for equivalent diagnostics.
- Include representative violations, valid lookalikes, and common variants.
- Document known false positives, false negatives, and analysis limitations.
- Provide comparative evaluation before proposing a new default rule.

Stable rules must be useful across repositories, require no project-specific
configuration, have deterministic output, and provide actionable diagnostics.

## Verification

Run the development checks documented in [README.md](README.md). Add regression
tests for corrected behavior. Update [RULES.md](RULES.md) when rule behavior
changes.
