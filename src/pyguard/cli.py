import argparse
import json
import subprocess
import sys
from dataclasses import asdict
from pathlib import Path

from pyguard.repository import check_repository, repository_root
from pyguard.rules import RULES


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Check Python engineering policies and regressions."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    check = subparsers.add_parser("check")
    check.add_argument("--root", type=Path, default=Path.cwd())
    check.add_argument("--changed", action="store_true")
    check.add_argument("--base")
    check.add_argument("--format", choices=("text", "json"), default="text")
    check.add_argument("--select", nargs="+", choices=sorted(RULES))
    subparsers.add_parser("rules")
    explain = subparsers.add_parser("explain")
    explain.add_argument("code", choices=sorted(RULES))
    argv = sys.argv[1:]
    # Zero configuration and zero arguments: run the full policy gate.
    if not argv or (argv[0].startswith("-") and argv[0] not in ("-h", "--help")):
        argv = ["check", *argv]
    args = parser.parse_args(argv)

    if args.command == "rules":
        for rule in RULES.values():
            print(f"{rule.code}: {rule.intent}")
        return 0
    if args.command == "explain":
        rule = RULES[args.code]
        print(f"{rule.code}: {rule.intent}\n{rule.remediation}")
        return 0

    try:
        root = repository_root(args.root)
        findings, baseline = check_repository(
            root, base=args.base, changed_only=args.changed
        )
        if baseline is None:
            print(
                "pyguard: no committed baseline; running all source checks.",
                file=sys.stderr,
            )
    except (OSError, SyntaxError, ValueError, subprocess.CalledProcessError) as exc:
        print(f"pyguard: {exc}", file=sys.stderr)
        return 2

    if args.select:
        findings = [item for item in findings if item.code in args.select]
    if args.format == "json":
        print(json.dumps([asdict(item) for item in findings], indent=2))
    else:
        for item in findings:
            print(
                f"{item.path}:{item.line}:{item.column}: {item.code} "
                f"{item.message} [{item.evidence}]"
            )
    return int(bool(findings))
