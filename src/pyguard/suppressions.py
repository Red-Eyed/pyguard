"""Narrow, auditable source-level review exceptions."""

import io
import re
import tokenize
from dataclasses import replace

from pyguard.model import Finding

SUPPRESSIBLE = frozenset({"MAP001", "MAP002"})
DIRECTIVE = re.compile(r"#\s*pyguard\s*:", re.IGNORECASE)
ALLOW = re.compile(r"#\s*pyguard\s*:\s*allow\[([A-Z]+[0-9]+)\]\s*--\s*(\S.*)")


def invalid(path: str, token: tokenize.TokenInfo, message: str) -> Finding:
    return Finding(
        path, token.start[0], token.start[1] + 1, "SUP001", message,
        "pyguard exception",
    )


def apply_suppressions(
    path: str, source: str, findings: list[Finding]
) -> list[Finding]:
    result = list(findings)
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        if token.type != tokenize.COMMENT or not DIRECTIVE.match(token.string):
            continue
        match = ALLOW.fullmatch(token.string.rstrip())
        if match is None:
            result.append(invalid(path, token, "Malformed or unjustified exception."))
            continue
        code = match.group(1)
        if code not in SUPPRESSIBLE:
            result.append(invalid(path, token, "Unknown or non-suppressible rule."))
            continue
        line, column = token.start
        if not token.line[:column].strip():
            line += 1
        matches = [
            index for index, item in enumerate(result)
            if item.line == line and item.code == code and not item.suppressed
        ]
        if not matches:
            result.append(invalid(path, token, "Unused or duplicate exception."))
            continue
        for index in matches:
            result[index] = replace(result[index], suppressed=True)
    return result
