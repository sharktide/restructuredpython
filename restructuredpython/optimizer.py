"""Opt-in, bounded AST optimization passes for generated Python.

Never evaluate application code or import application modules at compile time.
Only exact immutable literal values are eligible for constant evaluation.
"""
import ast
import operator
from collections import Counter
from dataclasses import dataclass

MAX_LITERAL_ITEMS = 128
MAX_INT_BITS = 256
MAX_STRING_SIZE = 4096
MAX_AST_NODES = 200_000
MAX_SOURCE_CHARS = 8 * 1024 * 1024

_OPERATORS = {
    ast.Eq: operator.eq, ast.NotEq: operator.ne, ast.Lt: operator.lt,
    ast.LtE: operator.le, ast.Gt: operator.gt, ast.GtE: operator.ge,
}
_INTEGER_OPERATORS = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
    ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod,
    ast.BitAnd: operator.and_, ast.BitOr: operator.or_, ast.BitXor: operator.xor,
}
_LITERAL_TYPES = (int, bool, str, bytes, type(None))


def validate_optimization(level):
    if type(level) is not int or not 0 <= level <= 3:
        raise ValueError("optimization must be an integer from 0 to 3")
    return level


def _literal(node):
    if not isinstance(node, ast.Constant) or type(node.value) not in _LITERAL_TYPES:
        return False
    value = node.value
    if type(value) is int:
        return value.bit_length() <= MAX_INT_BITS
    if isinstance(value, (str, bytes)):
        return len(value) <= MAX_STRING_SIZE
    return True



_UNKNOWN = object()


def _known_integer(node, bindings, depth=0):
    """Evaluate bounded integer-only expressions, never application objects."""
    if depth > 64:
        return _UNKNOWN
    if isinstance(node, ast.Name):
        return bindings.get(node.id, _UNKNOWN)
    if isinstance(node, ast.Constant) and type(node.value) is int and _literal(node):
        return node.value
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub, ast.Invert)):
        value = _known_integer(node.operand, bindings, depth + 1)
        if value is _UNKNOWN:
            return _UNKNOWN
        result = {ast.UAdd: operator.pos, ast.USub: operator.neg,
                  ast.Invert: operator.invert}[type(node.op)](value)
        return result if type(result) is int and result.bit_length() <= MAX_INT_BITS else _UNKNOWN
    if isinstance(node, ast.BinOp) and type(node.op) in _INTEGER_OPERATORS:
        left = _known_integer(node.left, bindings, depth + 1)
        right = _known_integer(node.right, bindings, depth + 1)
        if left is _UNKNOWN or right is _UNKNOWN:
            return _UNKNOWN
        try:
            result = _INTEGER_OPERATORS[type(node.op)](left, right)
        except ArithmeticError:
            return _UNKNOWN
        return result if type(result) is int and result.bit_length() <= MAX_INT_BITS else _UNKNOWN
    return _UNKNOWN


@dataclass(frozen=True)
class OptimizationResult:
    source: str
    passes: dict[str, int]


class _Optimizer(ast.NodeTransformer):
    def __init__(self, level):
        self.level = level
        self.stats = Counter()

    def replace(self, node, replacement, name):
        self.stats[name] += 1
        return ast.copy_location(replacement, node)

    def visit_Compare(self, node):
        node = self.generic_visit(node)
        if len(node.ops) != 1:
            return node
        rhs = node.comparators[0]
        op = node.ops[0]
        if type(op) in _OPERATORS and _literal(node.left) and _literal(rhs):
            try:
                result = _OPERATORS[type(op)](node.left.value, rhs.value)
            except TypeError:
                return node
            return self.replace(node, ast.Constant(result), "literal_comparison")
        # A tuple here is never exposed to user code. Preserve equality order;
        # do not substitute sets (which change hashing and comparison behavior).
        if (self.level >= 2 and isinstance(op, (ast.In, ast.NotIn))
                and isinstance(rhs, ast.List) and len(rhs.elts) <= MAX_LITERAL_ITEMS
                and all(_literal(item) for item in rhs.elts)):
            node.comparators[0] = ast.copy_location(ast.Tuple(elts=rhs.elts, ctx=ast.Load()), rhs)
            self.stats["immutable_membership"] += 1
        return node

    def visit_BinOp(self, node):
        node = self.generic_visit(node)
        if (type(node.op) in _INTEGER_OPERATORS and _literal(node.left)
                and _literal(node.right) and type(node.left.value) is int
                and type(node.right.value) is int):
            try:
                result = _INTEGER_OPERATORS[type(node.op)](node.left.value, node.right.value)
            except ArithmeticError:
                return node
            if result.bit_length() <= MAX_INT_BITS:
                return self.replace(node, ast.Constant(result), "literal_arithmetic")
        return node

    def visit_Expr(self, node):
        # Turning a leading conditional string expression into a literal
        # would create a new module/class/function docstring.
        if isinstance(node.value, ast.IfExp):
            return node
        return self.generic_visit(node)

    def visit_IfExp(self, node):
        node.test = self.visit(node.test)
        if isinstance(node.test, ast.Constant) and type(node.test.value) is bool:
            discarded = node.orelse if node.test.value else node.body
            # Removing bindings, await/yield or name references can change
            # scope, closure contents or generator status.
            if not any(isinstance(n, (ast.Name, ast.NamedExpr, ast.Yield, ast.YieldFrom, ast.Await))
                       for n in ast.walk(discarded)):
                chosen = node.body if node.test.value else node.orelse
                return self.replace(node, self.visit(chosen), "constant_branch")
        node.body = self.visit(node.body)
        node.orelse = self.visit(node.orelse)
        return node

    def visit_AnnAssign(self, node):
        # Annotations may be stringized or evaluated lazily.
        if node.value is not None:
            node.value = self.visit(node.value)
        return node

    def visit_arg(self, node):
        return node

    # PEP 695/696 type parameters and type aliases use lazy evaluation.
    # PEP 750 interpolations also carry the original expression spelling.
    # Do not rewrite these subtrees, including on newer Python releases.
    def visit_TypeAlias(self, node):
        return node

    def visit_TypeVar(self, node):
        return node

    visit_ParamSpec = visit_TypeVar
    visit_TypeVarTuple = visit_TypeVar

    def visit_TemplateStr(self, node):
        return node

    def _propagate_locals(self, node):
        # Only straight-line functions made of simple assignments and a final
        # return. No calls, attribute access, mutation, branches or closures.
        # Keep all original assignments (including local variable bindings).
        if node.decorator_list or getattr(node, "type_params", ()) or len(node.body) > 256:
            return
        body = node.body
        if (body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant)
                and isinstance(body[0].value.value, str)):
            body = body[1:]
        if not body or not isinstance(body[-1], ast.Return):
            return
        if any(not isinstance(stmt, ast.Assign) or len(stmt.targets) != 1
               or not isinstance(stmt.targets[0], ast.Name) for stmt in body[:-1]):
            return
        # Python class scopes mangle private identifiers in nested methods.
        # The AST still contains their unmangled spellings, so distinct AST
        # names may address the same local slot. Conservatively skip them.
        if any(isinstance(part, ast.Name) and part.id.startswith('__')
               and not part.id.endswith('__') for stmt in body for part in ast.walk(stmt)):
            return
        bindings = {}
        rewrites = []
        for stmt in body:
            expression = stmt.value
            if expression is None:
                return
            value = _known_integer(expression, bindings)
            if value is _UNKNOWN:
                # A dynamic value anywhere may run arbitrary user code (or
                # mutate locals through tracing). Leave the whole function alone.
                return
            if isinstance(expression, (ast.BinOp, ast.UnaryOp)) and any(
                    isinstance(part, ast.Name) for part in ast.walk(expression)):
                rewrites.append((stmt, expression, value))
            if isinstance(stmt, ast.Assign):
                bindings[stmt.targets[0].id] = value
        for stmt, expression, value in rewrites:
            stmt.value = self.replace(expression, ast.Constant(value), "local_integer_propagation")

    def visit_FunctionDef(self, node):
        saved = node.returns
        node.returns = None
        try:
            node = self.generic_visit(node)
        finally:
            node.returns = saved
        if self.level >= 3:
            self._propagate_locals(node)
        return node

    def visit_AsyncFunctionDef(self, node):
        saved = node.returns
        node.returns = None
        try:
            return self.generic_visit(node)
        finally:
            node.returns = saved

    def visit_UnaryOp(self, node):
        node = self.generic_visit(node)
        if isinstance(node.op, ast.Not) and _literal(node.operand):
            return self.replace(node, ast.Constant(not node.operand.value), "literal_truth")
        return node


def optimize_python(source, level=1):
    """Return optimized source and pass counts; level 0 preserves source verbatim.

    Level 3 additionally propagates bounded integer locals in eligible functions.
    AST roundtripping changes formatting/comments only when a pass fires.
    """
    validate_optimization(level)
    if not isinstance(source, str):
        raise TypeError("source must be a string")
    if level == 0:
        return OptimizationResult(source, {})
    if len(source) > MAX_SOURCE_CHARS:
        return OptimizationResult(source, {})
    tree = ast.parse(source)
    for count, _ in enumerate(ast.walk(tree), 1):
        if count > MAX_AST_NODES:
            return OptimizationResult(source, {})
    # Validate the parsed AST before rewriting control flow.
    compile(tree, "<repy optimizer>", "exec")
    transform = _Optimizer(level)
    tree = transform.visit(tree)
    if not transform.stats:
        return OptimizationResult(source, {})
    result = ast.unparse(ast.fix_missing_locations(tree)) + "\n"
    compile(result, "<repy optimized>", "exec")
    return OptimizationResult(result, dict(sorted(transform.stats.items())))
