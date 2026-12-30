from dataclasses import dataclass


@dataclass(frozen=True)
class Finding:
    path: str
    line: int
    column: int
    code: str
    message: str
    evidence: str
    before: str | None = None
    after: str | None = None
    # A bounded, relevant diagnostic excerpt can be different from the evidence
    # retained internally for baseline matching.
    display_evidence: str | None = None
    suppressed: bool = False


@dataclass(frozen=True)
class Rule:
    code: str
    intent: str
    remediation: str
    avoid: str
    review: str
