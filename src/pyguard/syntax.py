import ast
from collections.abc import Iterator

from pyguard.model import Finding


def qualified_name(node: ast.expr) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return f"{qualified_name(node.value)}.{node.attr}"
    return ""


# pyguard: allow[MAP001] -- Import names vary with the analyzed source.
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


# pyguard: allow[MAP001] -- Import names vary with the analyzed source.
def resolve_name(node: ast.expr, aliases: dict[str, str]) -> str:
    name = qualified_name(node)
    root, separator, suffix = name.partition(".")
    # pyguard: allow[MAP002] -- Import aliases are looked up by source identifier.
    return aliases.get(root, root) + separator + suffix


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


def diagnostic(
    path: str,
    node: ast.expr | ast.stmt,
    code: str,
    message: str,
    evidence: str,
    *,
    before: str | None = None,
    after: str | None = None,
    display_evidence: str | None = None,
) -> Finding:
    return Finding(
        path=path,
        line=node.lineno,
        column=node.col_offset + 1,
        code=code,
        message=message,
        evidence=evidence,
        before=before,
        after=after,
        display_evidence=display_evidence,
    )


