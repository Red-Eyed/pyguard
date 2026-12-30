import ast
import io
import re
import tokenize
from collections import Counter
from collections.abc import Iterator

from pyguard.mapping import check_mappings
from pyguard.model import Finding, Rule
from pyguard.suppressions import apply_suppressions
from pyguard.syntax import annotation_parts, diagnostic, import_aliases, resolve_name

RULES = {
    rule.code: rule
    for rule in (
        Rule(
            "TYPE001",
            "Broad annotations can discard useful domain information. "
            "Any bypasses static checks; object permits only operations valid "
            "for arbitrary objects.",
            "Derive the annotation from the function's actual contract. "
            "Use a concrete type, a typed collection, a Protocol, or a "
            "type parameter where appropriate.",
            "Do not substitute object for Any, move the broad annotation into "
            "an alias, add a cast or suppression, or disable the rule.",
            "An intentionally opaque input can legitimately use object. "
            "Request review if a more specific annotation changes the contract.",
        ),
        Rule(
            "TYPE002",
            "A cast asserts a type without validating the value at runtime.",
            "Establish the needed type through validation or narrowing, "
            "or repair the upstream annotation so the checker can infer it.",
            "Do not add another cast, widen the value to Any or object, "
            "or suppress the type-checker diagnostic.",
            "When an invariant cannot be represented in the type system, "
            "request review and explain the independent evidence for the cast.",
        ),
        Rule(
            "TYPE003",
            "Suppressions can hide an unresolved validation failure.",
            "Inspect the diagnostic being suppressed and fix its cause. "
            "Remove the suppression once the code passes the original check.",
            "Do not replace the suppression with another ignore mechanism, "
            "weaken the checker configuration, or exclude the source file.",
            "If the diagnostic is incorrect or a documented exception is "
            "needed, request review rather than silently hiding it.",
        ),
        Rule(
            "TYPE004",
            "Removing or broadening an existing annotation loses information "
            "from the previously declared function contract.",
            "Compare the previous and current annotations. Restore the precise "
            "contract or express the intended change with a concrete type.",
            "Do not remove other annotations, use Any or object as a "
            "workaround, add casts, or suppress diagnostics.",
            "If the change is an intentional API alteration, request review. "
            "This finding is syntactic evidence, not a subtype analysis.",
        ),
        Rule(
            "MAP001",
            "A dynamic mapping in a function contract leaves the set of keys "
            "unspecified even when the key and value types are known.",
            "Use a TypedDict or a domain model for fixed-schema data. "
            "For a genuinely runtime-defined key space, keep the mapping and "
            "document the exception with # pyguard: allow[MAP001] -- reason.",
            "Do not replace Mapping with dict, Any, object, an opaque alias, "
            "or a wrapper that merely conceals the same dynamic contract.",
            "Lookup tables, caches, and external APIs can justify open key "
            "spaces. Explain why the key set cannot be defined statically.",
        ),
        Rule(
            "MAP002",
            "Dynamic mapping lookups and optional access to required fields "
            "can obscure a statically defined data contract.",
            "Use a declared field or literal indexing of a required TypedDict "
            "field. Keep get() for declared optional fields. For a necessary "
            "dynamic lookup, use # pyguard: allow[MAP002] -- reason.",
            "Do not exchange get() for dynamic indexing merely to hide a "
            "missing data contract, or add casts or assertions to compensate.",
            "Open-ended associative lookups and generic schema introspection "
            "may be legitimate. Document the runtime-key requirement.",
        ),
        Rule(
            "SUP001",
            "Exceptions must be specific, justified, and applicable.",
            "Use # pyguard: allow[MAP001] -- concrete reason (or MAP002) "
            "on the finding line or immediately before it. Remove stale "
            "or duplicate directives.",
            "Do not use blanket, unknown, empty, or self-suppressing directives.",
            "A valid directive records a justification, not independent approval. "
            "Review it in the same way as other code.",
        ),
        Rule(
            "POL001",
            "Validation settings determine what is checked. A change can "
            "alter the meaning of a passing CI result.",
            "Review the stated configuration change against the trusted "
            "baseline, preserve required checks, and validate the original "
            "quality gate.",
            "Do not disable rules, omit files, change the comparison baseline, "
            "or remove failing validation steps just to produce a green result.",
            "A configuration change may improve validation. Request independent "
            "review of intentional changes; do not revert them automatically.",
        ),
    )
}

BROAD = {"Any", "typing.Any", "typing_extensions.Any", "object", "builtins.object"}
CASTS = {"typing.cast", "typing_extensions.cast"}
NO_CHECK = {"typing.no_type_check", "typing_extensions.no_type_check"}
SUPPRESSION = re.compile(
    r"#\s*(?:type:\s*ignore\b|pyrefly:\s*ignore\b|"
    r"pyright:\s*ignore\b|noqa\b|ruff:\s*noqa\b|pylint:\s*disable\b|"
    r"ast-grep-ignore\b)",
    re.IGNORECASE,
)


def annotations(tree: ast.AST) -> Iterator[ast.expr]:
    for node in ast.walk(tree):
        if isinstance(node, ast.arg) and node.annotation:
            yield node.annotation
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.returns:
                yield node.returns
        elif isinstance(node, ast.AnnAssign):
            yield node.annotation


# pyguard: allow[MAP001] -- Import names vary with the analyzed source.
def broad_names(node: ast.expr, aliases: dict[str, str]) -> set[str]:
    return {
        name
        for part in annotation_parts(node)
        if (name := resolve_name(part, aliases)) in BROAD
    }


def check_source(
    path: str, source: str, *, include_suppressed: bool = False
) -> list[Finding]:
    tree = ast.parse(source, filename=path)
    aliases = import_aliases(tree)
    findings: list[Finding] = []

    for annotation in annotations(tree):
        for name in sorted(broad_names(annotation, aliases)):
            findings.append(
                diagnostic(path, annotation, "TYPE001", "Broad type annotation.", name)
            )

    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            name = resolve_name(node.func, aliases)
            if name in CASTS:
                findings.append(
                    diagnostic(
                        path,
                        node,
                        "TYPE002",
                        "Unchecked typing cast.",
                        ast.unparse(node),
                        display_evidence=name,
                    )
                )
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            for decorator in node.decorator_list:
                name = resolve_name(decorator, aliases)
                if name in NO_CHECK:
                    findings.append(
                        diagnostic(
                            path, decorator, "TYPE003", "Type checking disabled.", name
                        )
                    )

    tokens = tokenize.generate_tokens(io.StringIO(source).readline)
    for token in tokens:
        match = (
            SUPPRESSION.search(token.string)
            if token.type == tokenize.COMMENT
            else None
        )
        if match:
            findings.append(
                Finding(
                    path=path,
                    line=token.start[0],
                    column=token.start[1] + 1,
                    code="TYPE003",
                    message="Diagnostic suppression found.",
                    evidence=token.string.strip(),
                    display_evidence=match.group(0),
                )
            )
    findings.extend(check_mappings(path, tree, aliases))
    findings = apply_suppressions(path, source, findings)
    return sorted(
        (item for item in findings if include_suppressed or not item.suppressed),
        key=lambda item: (item.line, item.column, item.code),
    )


Function = ast.FunctionDef | ast.AsyncFunctionDef


def public_functions(
    tree: ast.Module | ast.ClassDef, prefix: str = ""
) -> Iterator[tuple[str, Function]]:
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and not node.name.startswith("_"):
            yield from public_functions(node, f"{prefix}{node.name}.")
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if not node.name.startswith("_") or node.name == "__init__":
                yield f"{prefix}{node.name}", node


# pyguard: allow[MAP001] -- Parameter names are read from the source signature.
def signature(node: Function) -> dict[str, ast.expr | None]:
    args = node.args
    parameters = [*args.posonlyargs, *args.args, *args.kwonlyargs]
    if args.vararg:
        parameters.append(args.vararg)
    if args.kwarg:
        parameters.append(args.kwarg)
    result = {parameter.arg: parameter.annotation for parameter in parameters}
    result["return"] = node.returns
    return result


# pyguard: allow[MAP001] -- Function names are discovered during analysis.
def unique_functions(tree: ast.Module) -> dict[str, Function]:
    functions = list(public_functions(tree))
    counts = Counter(name for name, _ in functions)
    return {name: node for name, node in functions if counts[name] == 1}


def check_contracts(path: str, before: str, after: str) -> list[Finding]:
    old_tree = ast.parse(before, filename=path)
    new_tree = ast.parse(after, filename=path)
    old_aliases = import_aliases(old_tree)
    new_aliases = import_aliases(new_tree)
    old_functions = unique_functions(old_tree)
    findings: list[Finding] = []
    for name, node in unique_functions(new_tree).items():
        previous = old_functions.get(name)
        if previous is None:
            continue
        current = signature(node)
        for parameter, old_type in signature(previous).items():
            if old_type is None or parameter not in current:
                continue
            new_type = current[parameter]
            removed = new_type is None
            broadened = (
                new_type is not None
                and bool(broad_names(new_type, new_aliases))
                and not broad_names(old_type, old_aliases)
            )
            if removed or broadened:
                change = "removed" if removed else "broadened"
                findings.append(
                    diagnostic(
                        path,
                        node,
                        "TYPE004",
                        f"Existing annotation {change}.",
                        f"{name}: {parameter} annotation {change}",
                        before=ast.unparse(old_type),
                        after=ast.unparse(new_type) if new_type is not None else None,
                    )
                )
    return findings


def new_findings(
    previous: list[Finding], current: list[Finding]
) -> list[Finding]:
    # Ignore line offsets; consume matching existing findings as a multiset.
    baseline = Counter((item.code, item.evidence, item.suppressed) for item in previous)
    result: list[Finding] = []
    for item in current:
        key = (item.code, item.evidence, item.suppressed)
        if baseline[key] > 0:
            baseline[key] -= 1
        else:
            result.append(item)
    return result
