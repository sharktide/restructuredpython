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

_OPERATORS = {
    ast.Eq: operator.eq, ast.NotEq: operator.ne, ast.Lt: operator.lt,
    ast.LtE: operator.le, ast.Gt: operator.gt, ast.GtE: operator.ge,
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

    def visit_IfExp(self, node):
        node = self.generic_visit(node)
        if isinstance(node.test, ast.Constant) and type(node.test.value) is bool:
            # Removing a walrus/yield can change scope or generator status.
            discarded = node.orelse if node.test.value else node.body
            if any(isinstance(n, (ast.NamedExpr, ast.Yield, ast.YieldFrom, ast.Await))
                   for n in ast.walk(discarded)):
                return node
            chosen = node.body if node.test.value else node.orelse
            return self.replace(node, chosen, "constant_branch")
        return node

    def visit_UnaryOp(self, node):
        node = self.generic_visit(node)
        if isinstance(node.op, ast.Not) and _literal(node.operand):
            return self.replace(node, ast.Constant(not node.operand.value), "literal_truth")
        return node


def optimize_python(source, level=1):
    """Return optimized source and pass counts; level 0 preserves source verbatim.

    Levels 2/3 currently enable the same conservative additional passes.
    AST roundtripping changes formatting/comments only when a pass fires.
    """
    validate_optimization(level)
    if not isinstance(source, str):
        raise TypeError("source must be a string")
    if level == 0:
        return OptimizationResult(source, {})
    # Validate before transforming to avoid hiding invalid control flow.
    compile(source, "<repy optimizer>", "exec")
    tree = ast.parse(source)
    if sum(1 for _ in ast.walk(tree)) > MAX_AST_NODES:
        return OptimizationResult(source, {})
    transform = _Optimizer(level)
    tree = transform.visit(tree)
    if not transform.stats:
        return OptimizationResult(source, {})
    result = ast.unparse(ast.fix_missing_locations(tree)) + "\n"
    compile(result, "<repy optimized>", "exec")
    return OptimizationResult(result, dict(sorted(transform.stats.items())))
