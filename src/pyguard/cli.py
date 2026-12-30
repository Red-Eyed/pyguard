import argparse
import subprocess
import sys
from pathlib import Path

from pyguard.report import render_json, render_text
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
        print(
            f"{rule.code}: {rule.intent}\n"
            f"Fix: {rule.remediation}\n"
            f"Avoid: {rule.avoid}\n"
            f"Review: {rule.review}"
        )
        return 0

    try:
        root = repository_root(args.root)
        findings, baseline = check_repository(
            root, base=args.base, changed_only=args.changed, include_suppressed=True
        )
        if baseline is None:
            print(
                "pyguard: no committed baseline; running all source checks.",
                file=sys.stderr,
            )
    except SyntaxError as exc:
        print(
            f"pyguard: analysis incomplete: {exc.filename}:{exc.lineno}: {exc.msg}\n"
            "Fix the syntax error, or run Pyguard with a Python version that "
            "supports the source syntax. No successful validation is implied.",
            file=sys.stderr,
        )
        return 2
    except subprocess.CalledProcessError as exc:
        print(
            f"pyguard: analysis incomplete: Git exited with status {exc.returncode}.\n"
            "Run inside a Git checkout and ensure the requested baseline exists "
            "locally. Fetch the base commit in CI if necessary.",
            file=sys.stderr,
        )
        return 2
    except (OSError, ValueError) as exc:
        print(
            f"pyguard: analysis incomplete: {type(exc).__name__}: {exc}\n"
            "Ensure source and policy files are readable, valid, and "
            "UTF-8 encoded, then rerun the same check.",
            file=sys.stderr,
        )
        return 2

    if args.select:
        findings = [item for item in findings if item.code in args.select]
    output = render_json(findings) if args.format == "json" else render_text(findings)
    if output:
        print(output)
    return int(any(not item.suppressed for item in findings))
