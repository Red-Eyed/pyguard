import ast
import io
import re
import tokenize
from collections import Counter
from collections.abc import Iterator

from pyguard.model import Finding, Rule

RULES = {
    rule.code: rule
    for rule in (
        Rule(
            "TYPE001",
            "Avoid unnecessarily broad explicit annotations.",
            "Use a concrete domain type, Protocol, or type parameter. "
            "Use an approved exception for legitimate opaque values.",
        ),
        Rule(
            "TYPE002",
            "Do not bypass type checking with casts.",
            "Use type narrowing, validation, or correct the type contract.",
        ),
        Rule(
            "TYPE003",
            "Do not suppress validation diagnostics silently.",
            "Fix the underlying problem or obtain an approved exception.",
        ),
        Rule(
            "TYPE004",
            "Preserve existing annotated function contracts.",
            "Restore the annotation or request review of the contract change.",
        ),
        Rule(
            "POL001",
            "Changes to validation policy require independent review.",
            "Keep quality gates intact; request review for policy changes.",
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


def qualified_name(node: ast.expr) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return f"{qualified_name(node.value)}.{node.attr}"
    return ""


def import_aliases(tree: ast.AST) -> dict[str, str]:
    aliases: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.asname:
                    aliases[alias.asname] = alias.name
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            for alias in node.names:
                aliases[alias.asname or alias.name] = f"{node.module}.{alias.name}"
    return aliases


def resolve_name(node: ast.expr, aliases: dict[str, str]) -> str:
    name = qualified_name(node)
    root, separator, suffix = name.partition(".")
    return aliases.get(root, root) + separator + suffix


def annotations(tree: ast.AST) -> Iterator[ast.expr]:
    for node in ast.walk(tree):
        if isinstance(node, ast.arg) and node.annotation:
            yield node.annotation
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.returns:
                yield node.returns
        elif isinstance(node, ast.AnnAssign):
            yield node.annotation


def annotation_parts(node: ast.expr) -> Iterator[ast.expr]:
    # Traverse type positions, not Literal values or Annotated metadata.
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        try:
            yield from annotation_parts(ast.parse(node.value, mode="eval").body)
        except SyntaxError:
            return
    elif isinstance(node, ast.Subscript):
        yield node.value
        base = qualified_name(node.value).split(".")[-1]
        if base == "Literal":
            return
        items = (
            node.slice.elts if isinstance(node.slice, ast.Tuple) else [node.slice]
        )
        for item in items[:1] if base == "Annotated" else items:
            yield from annotation_parts(item)
    elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
        yield from annotation_parts(node.left)
        yield from annotation_parts(node.right)
    elif isinstance(node, (ast.Tuple, ast.List)):
        for item in node.elts:
            yield from annotation_parts(item)
    else:
        yield node


def broad_names(node: ast.expr, aliases: dict[str, str]) -> set[str]:
    return {
        name
        for part in annotation_parts(node)
        if (name := resolve_name(part, aliases)) in BROAD
    }


def diagnostic(
    path: str, node: ast.expr | ast.stmt, code: str, evidence: str
) -> Finding:
    rule = RULES[code]
    return Finding(
        path,
        node.lineno,
        node.col_offset + 1,
        code,
        f"{rule.intent} {rule.remediation}",
        evidence,
    )


def check_source(path: str, source: str) -> list[Finding]:
    tree = ast.parse(source, filename=path)
    aliases = import_aliases(tree)
    findings: list[Finding] = []

    for annotation in annotations(tree):
        for name in sorted(broad_names(annotation, aliases)):
            findings.append(diagnostic(path, annotation, "TYPE001", name))

    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            name = resolve_name(node.func, aliases)
            if name in CASTS:
                findings.append(diagnostic(path, node, "TYPE002", ast.unparse(node)))
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            for decorator in node.decorator_list:
                name = resolve_name(decorator, aliases)
                if name in NO_CHECK:
                    findings.append(diagnostic(path, decorator, "TYPE003", name))

    tokens = tokenize.generate_tokens(io.StringIO(source).readline)
    for token in tokens:
        if token.type == tokenize.COMMENT and SUPPRESSION.search(token.string):
            rule = RULES["TYPE003"]
            findings.append(
                Finding(
                    path,
                    token.start[0],
                    token.start[1] + 1,
                    rule.code,
                    f"{rule.intent} {rule.remediation}",
                    token.string.strip(),
                )
            )
    return sorted(findings, key=lambda item: (item.line, item.column, item.code))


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
                        f"{name}: {parameter} annotation {change}",
                    )
                )
    return findings


def new_findings(
    previous: list[Finding], current: list[Finding]
) -> list[Finding]:
    # Ignore line offsets; consume matching existing findings as a multiset.
    baseline = Counter((item.code, item.evidence) for item in previous)
    result: list[Finding] = []
    for item in current:
        key = (item.code, item.evidence)
        if baseline[key] > 0:
            baseline[key] -= 1
        else:
            result.append(item)
    return result
