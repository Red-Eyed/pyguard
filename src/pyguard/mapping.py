"""Syntactic checks for open-key mapping contracts and lookups."""

import ast
from dataclasses import dataclass

from pyguard.model import Finding
from pyguard.syntax import annotation_parts, diagnostic, resolve_name

MAPPING_TYPES = {
    "dict", "builtins.dict", "typing.Dict", "typing.Mapping",
    "typing.MutableMapping", "collections.abc.Mapping",
    "collections.abc.MutableMapping", "typing.DefaultDict",
    "typing.Counter", "typing.OrderedDict", "collections.defaultdict",
    "collections.Counter", "collections.OrderedDict",
}
TYPED_DICT = {"typing.TypedDict", "typing_extensions.TypedDict"}


@dataclass(frozen=True)
class Schema:
    required: frozenset[str]
    optional: frozenset[str]


@dataclass(frozen=True)
class MappingKind:
    schema: Schema | None = None


OPEN_MAPPING = MappingKind()


def base_type(node: ast.expr) -> ast.expr:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        try:
            return base_type(ast.parse(node.value, mode="eval").body)
        except SyntaxError:
            return node
    if isinstance(node, ast.Subscript):
        return node.value
    return node


def field_required(
    # pyguard: allow[MAP001] -- Import names vary with the analyzed source.
    annotation: ast.expr, aliases: dict[str, str], total: bool
) -> bool:
    for part in annotation_parts(annotation):
        name = resolve_name(part, aliases)
        if name in {"typing.NotRequired", "typing_extensions.NotRequired"}:
            return False
        if name in {"typing.Required", "typing_extensions.Required"}:
            return True
    return total


def is_total(keywords: list[ast.keyword]) -> bool:
    return not any(
        keyword.arg == "total"
        and isinstance(keyword.value, ast.Constant)
        and keyword.value.value is False
        for keyword in keywords
    )


def update_schema(
    fields: list[tuple[str, ast.expr]],
    inherited: list[Schema],
    # pyguard: allow[MAP001] -- Import names vary with the analyzed source.
    aliases: dict[str, str],
    total: bool,
) -> Schema:
    required: set[str] = set().union(*(schema.required for schema in inherited))
    optional: set[str] = set().union(*(schema.optional for schema in inherited))
    for name, annotation in fields:
        if field_required(annotation, aliases, total):
            required.add(name)
            optional.discard(name)
        else:
            optional.add(name)
            required.discard(name)
    return Schema(frozenset(required), frozenset(optional))


def known_schemas(
    # pyguard: allow[MAP001] -- Import names vary with the analyzed source.
    tree: ast.Module, aliases: dict[str, str]
# pyguard: allow[MAP001] -- Schema names are discovered during analysis.
) -> dict[str, Schema]:
    schemas: dict[str, Schema] = {}
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            bases = [resolve_name(base_type(base), aliases) for base in node.bases]
            if any(base in TYPED_DICT or base in schemas for base in bases):
                fields = [
                    (field.target.id, field.annotation)
                    for field in node.body
                    if isinstance(field, ast.AnnAssign)
                    and isinstance(field.target, ast.Name)
                ]
                schemas[node.name] = update_schema(
                    fields, [schemas[base] for base in bases if base in schemas],
                    aliases, is_total(node.keywords),
                )
        elif (
            isinstance(node, ast.Assign) and len(node.targets) == 1
            and isinstance(node.targets[0], ast.Name)
            and isinstance(node.value, ast.Call)
            and resolve_name(node.value.func, aliases) in TYPED_DICT
            and len(node.value.args) == 2
            and isinstance(node.value.args[1], ast.Dict)
        ):
            fields = [
                (key.value, value)
                for key, value in zip(
                    node.value.args[1].keys, node.value.args[1].values, strict=True
                )
                if isinstance(key, ast.Constant) and isinstance(key.value, str)
            ]
            schemas[node.targets[0].id] = update_schema(
                fields, [], aliases, is_total(node.value.keywords)
            )
    return schemas


def type_names(
    # pyguard: allow[MAP001] -- Import names vary with the analyzed source.
    annotation: ast.expr, aliases: dict[str, str]
) -> set[str]:
    return {resolve_name(part, aliases) for part in annotation_parts(annotation)}


def mapping_aliases(
    # pyguard: allow[MAP001] -- Import names vary with the analyzed source.
    tree: ast.Module, aliases: dict[str, str],
) -> tuple[set[str], set[str]]:
    """Collect flat and nested module-local type aliases in declaration order."""
    flat: set[str] = set()
    nested: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            target = node.targets[0]
            value = node.value
        elif (
            isinstance(node, ast.AnnAssign)
            and resolve_name(node.annotation, aliases)
            in {"typing.TypeAlias", "typing_extensions.TypeAlias"}
            and node.value is not None
        ):
            target, value = node.target, node.value
        elif hasattr(ast, "TypeAlias") and isinstance(node, ast.TypeAlias):
            target, value = node.name, node.value
        else:
            continue
        if not isinstance(target, ast.Name):
            continue
        if not isinstance(value, (ast.Name, ast.Attribute, ast.Subscript, ast.BinOp)):
            continue
        if type_names(value, aliases) & (MAPPING_TYPES | nested):
            nested.add(target.id)
            if resolve_name(base_type(value), aliases) in MAPPING_TYPES | flat:
                flat.add(target.id)
    return flat, nested


def arguments(node: ast.FunctionDef | ast.AsyncFunctionDef) -> list[ast.arg]:
    args = node.args
    return [
        *args.posonlyargs, *args.args, *args.kwonlyargs,
        *([args.vararg] if args.vararg else []),
        *([args.kwarg] if args.kwarg else []),
    ]


class MappingAnalyzer(ast.NodeVisitor):
    # pyguard: allow[MAP001] -- Import names vary with the analyzed source.
    def __init__(self, path: str, tree: ast.Module, aliases: dict[str, str]) -> None:
        self.path = path
        self.aliases = aliases
        self.schemas = known_schemas(tree, aliases)
        flat, nested = mapping_aliases(tree, aliases)
        self.mapping_types = MAPPING_TYPES | flat
        self.contract_types = MAPPING_TYPES | nested
        self.bindings: dict[str, MappingKind] = {}
        self.findings: list[Finding] = []

    def kind(self, annotation: ast.expr) -> MappingKind | None:
        name = resolve_name(base_type(annotation), self.aliases)
        if name in self.schemas:
            return MappingKind(self.schemas[name])
        if name in self.mapping_types:
            return OPEN_MAPPING
        return None

    def value_kind(self, value: ast.expr) -> MappingKind | None:
        if isinstance(value, ast.Name):
            return self.bindings.get(value.id)
        if isinstance(value, (ast.Dict, ast.DictComp)):
            return OPEN_MAPPING
        if isinstance(value, ast.Call):
            return self.kind(value.func)
        return None

    def bind(self, target: ast.expr, kind: MappingKind | None) -> None:
        if isinstance(target, ast.Name):
            if kind is None:
                self.bindings.pop(target.id, None)
            else:
                self.bindings[target.id] = kind
        elif isinstance(target, (ast.Tuple, ast.List)):
            for item in target.elts:
                self.bind(item, None)
        elif isinstance(target, ast.Starred):
            self.bind(target.value, None)

    def contract(self, annotation: ast.expr) -> None:
        names = type_names(annotation, self.aliases) & self.contract_types
        if names:
            self.findings.append(
                diagnostic(
                    self.path, annotation, "MAP001",
                    "Open-key mapping in function signature.",
                    ast.unparse(annotation),
                    display_evidence=", ".join(sorted(names)),
                )
            )

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self.function(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self.function(node)

    def function(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        previous = self.bindings
        self.bindings = {}
        for arg in arguments(node):
            if arg.annotation is not None:
                self.contract(arg.annotation)
                if arg not in (node.args.vararg, node.args.kwarg):
                    kind = self.kind(arg.annotation)
                    if kind is not None:
                        self.bindings[arg.arg] = kind
        if node.returns is not None:
            self.contract(node.returns)
        for statement in node.body:
            self.visit(statement)
        self.bindings = previous

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        previous = self.bindings
        self.bindings = {}
        for statement in node.body:
            self.visit(statement)
        self.bindings = previous

    def visit_Assign(self, node: ast.Assign) -> None:
        self.visit(node.value)
        kind = self.value_kind(node.value)
        for target in node.targets:
            self.bind(target, kind)

    def visit_AnnAssign(self, node: ast.AnnAssign) -> None:
        if node.value is not None:
            self.visit(node.value)
        self.bind(node.target, self.kind(node.annotation))

    def visit_NamedExpr(self, node: ast.NamedExpr) -> None:
        self.visit(node.value)
        self.bind(node.target, self.value_kind(node.value))

    def visit_Delete(self, node: ast.Delete) -> None:
        for target in node.targets:
            self.bind(target, None)

    def visit_Call(self, node: ast.Call) -> None:
        self.generic_visit(node)
        if not isinstance(node.func, ast.Attribute) or node.func.attr != "get":
            return
        kind = self.value_kind(node.func.value)
        if kind is None or not node.args:
            return
        key = node.args[0]
        if kind.schema is not None:
            if isinstance(key, ast.Constant) and isinstance(key.value, str):
                if key.value in kind.schema.optional:
                    return
                if key.value in kind.schema.required:
                    message = "Optional lookup of a required TypedDict field."
                else:
                    message = "Lookup of an undeclared TypedDict field."
            else:
                message = "Non-literal TypedDict lookup; use an explicit field."
        else:
            message = "Open-key mapping lookup with get()."
        self.findings.append(
            diagnostic(
                self.path, node, "MAP002", message, ast.unparse(node),
                display_evidence="mapping.get(...)",
            )
        )

    def visit_If(self, node: ast.If) -> None:
        self.visit(node.test)
        before = self.bindings.copy()
        test = node.test
        negated = isinstance(test, ast.UnaryOp) and isinstance(test.op, ast.Not)
        if negated and isinstance(test, ast.UnaryOp):
            test = test.operand
        narrowed = before.copy()
        if (
            isinstance(test, ast.Call) and len(test.args) == 2
            and resolve_name(test.func, self.aliases)
            in {"isinstance", "builtins.isinstance"}
            and isinstance(test.args[0], ast.Name)
            and resolve_name(test.args[1], self.aliases) in MAPPING_TYPES
        ):
            name = test.args[0].id
            narrowed.setdefault(name, OPEN_MAPPING)
        self.bindings = before.copy() if negated else narrowed.copy()
        for statement in node.body:
            self.visit(statement)
        positive = self.bindings
        self.bindings = narrowed.copy() if negated else before.copy()
        for statement in node.orelse:
            self.visit(statement)
        negative = self.bindings
        if node.body and isinstance(node.body[-1], (ast.Raise, ast.Return)):
            self.bindings = negative
        elif node.orelse and isinstance(node.orelse[-1], (ast.Raise, ast.Return)):
            self.bindings = positive
        else:
            self.bindings = {
                name: kind for name, kind in positive.items()
                if negative.get(name) == kind
            }

    def visit_For(self, node: ast.For) -> None:
        self.loop(node)

    def visit_AsyncFor(self, node: ast.AsyncFor) -> None:
        self.loop(node)

    def loop(self, node: ast.For | ast.AsyncFor) -> None:
        self.visit(node.iter)
        before = self.bindings.copy()
        self.bind(node.target, None)
        for statement in node.body:
            self.visit(statement)
        self.bindings = {
            name: kind for name, kind in before.items()
            if self.bindings.get(name) == kind
        }
        for statement in node.orelse:
            self.visit(statement)

    def comprehension(
        self, node: ast.ListComp | ast.SetComp | ast.DictComp | ast.GeneratorExp
    ) -> None:
        previous = self.bindings
        self.bindings = previous.copy()
        for generator in node.generators:
            self.visit(generator.iter)
            self.bind(generator.target, None)
            for condition in generator.ifs:
                self.visit(condition)
        if isinstance(node, ast.DictComp):
            self.visit(node.key)
            self.visit(node.value)
        else:
            self.visit(node.elt)
        self.bindings = previous

    def visit_ListComp(self, node: ast.ListComp) -> None:
        self.comprehension(node)

    def visit_SetComp(self, node: ast.SetComp) -> None:
        self.comprehension(node)

    def visit_DictComp(self, node: ast.DictComp) -> None:
        self.comprehension(node)

    def visit_GeneratorExp(self, node: ast.GeneratorExp) -> None:
        self.comprehension(node)

    def visit_While(self, node: ast.While) -> None:
        self.visit(node.test)
        before = self.bindings.copy()
        for statement in node.body:
            self.visit(statement)
        # The body may execute zero times.
        self.bindings = {
            name: kind for name, kind in before.items()
            if self.bindings.get(name) == kind
        }
        for statement in node.orelse:
            self.visit(statement)

    def visit_With(self, node: ast.With) -> None:
        self.with_block(node)

    def visit_AsyncWith(self, node: ast.AsyncWith) -> None:
        self.with_block(node)

    def with_block(self, node: ast.With | ast.AsyncWith) -> None:
        for item in node.items:
            self.visit(item.context_expr)
            if item.optional_vars is not None:
                self.bind(item.optional_vars, None)
        for statement in node.body:
            self.visit(statement)

    def visit_Lambda(self, node: ast.Lambda) -> None:
        previous = self.bindings
        self.bindings = {}
        self.visit(node.body)
        self.bindings = previous


def check_mappings(
    # pyguard: allow[MAP001] -- Import names vary with the analyzed source.
    path: str, tree: ast.Module, aliases: dict[str, str]
) -> list[Finding]:
    analyzer = MappingAnalyzer(path, tree, aliases)
    analyzer.visit(tree)
    return analyzer.findings
