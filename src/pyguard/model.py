from dataclasses import dataclass


@dataclass(frozen=True)
class Finding:
    path: str
    line: int
    column: int
    code: str
    message: str
    evidence: str


@dataclass(frozen=True)
class Rule:
    code: str
    intent: str
    remediation: str
