"""Bounded, explicit compile-time expressions. Never eval or exec application code."""
import ast
import keyword
import operator
import re
import unicodedata

_MAX_CHARS = 4096
_MAX_NODES = 512
_MAX_BITS = 256
_MAX_ITEMS = 128
_MAX_DEPTH = 32
_MAX_DECLARATIONS = 256

_BIN = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
        ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod,
        ast.BitAnd: operator.and_, ast.BitOr: operator.or_, ast.BitXor: operator.xor,
        ast.LShift: operator.lshift, ast.RShift: operator.rshift, ast.Pow: operator.pow}
_UNARY = {ast.UAdd: operator.pos, ast.USub: operator.neg, ast.Invert: operator.invert}
_COMPARE = {ast.Eq: operator.eq, ast.NotEq: operator.ne, ast.Lt: operator.lt,
            ast.LtE: operator.le, ast.Gt: operator.gt, ast.GtE: operator.ge}
_CONST = re.compile(r"^(\s*)const[ \t]+([^\s=]+)[ \t]*=")
_FUNCTION = re.compile(r"^(\s*)constexpr[ \t]+([^\s(]+)[ \t]*\(([^()]*)\)[ \t]*=")


def _identifier(name):
    normalized = unicodedata.normalize("NFKC", name)
    if not name.isidentifier() or keyword.iskeyword(normalized):
        raise SyntaxError("Compile-time declarations require simple identifiers")
    return normalized


def _parse_expression(text):
    if not text or len(text) > _MAX_CHARS:
        raise SyntaxError("Compile-time expression is empty or exceeds 4096 characters")
    tree = ast.parse(text, mode="eval").body
    if sum(1 for _ in ast.walk(tree)) > _MAX_NODES:
        raise SyntaxError("Compile-time expression exceeds AST budget")
    return tree


def _checked(value):
    if type(value) is int and value.bit_length() <= _MAX_BITS:
        return value
    if type(value) in (bool, type(None)):
        return value
    if type(value) in (str, bytes) and len(value) <= _MAX_CHARS:
        return value
    raise SyntaxError("Compile-time expression requires bounded immutable values")


def _bounded_repr(value):
    # Count every occurrence, including repeated references to the same tuple,
    # before rendering. A compact shared tuple graph can otherwise expand
    # exponentially when serialized.
    remaining = _MAX_CHARS
    stack = [(value, 0)]
    while stack:
        current, depth = stack.pop()
        if depth > _MAX_DEPTH:
            raise SyntaxError("Compile-time constant exceeds depth budget")
        if type(current) is tuple:
            remaining -= 2 + 2 * len(current)
            if remaining < 0:
                raise SyntaxError("Compile-time constant exceeds output budget")
            stack.extend((item, depth + 1) for item in current)
        else:
            remaining -= len(repr(_checked(current)))
        if remaining < 0:
            raise SyntaxError("Compile-time constant exceeds output budget")
    return repr(value)


class _Budget:
    def __init__(self):
        self.remaining = _MAX_NODES

    def consume(self, depth):
        self.remaining -= 1
        if self.remaining < 0 or depth > _MAX_DEPTH:
            raise SyntaxError("Compile-time evaluation budget exceeded")


class CompileTimeContext:
    """Each source unit has independent compile-time declarations."""
    def __init__(self):
        self.constants = {}
        self.functions = {}

    def _validate_function(self, node, names, budget, depth=0):
        budget.consume(depth)
        # Runtime counterpart has the same expression grammar. No free
        # variables, attribute access, arbitrary calls, or dynamic globals.
        if isinstance(node, ast.Constant):
            _checked(node.value)
        elif isinstance(node, ast.Name) and node.id in names:
            return
        elif isinstance(node, ast.Tuple) and len(node.elts) <= _MAX_ITEMS:
            for child in node.elts:
                self._validate_function(child, names, budget, depth + 1)
        elif isinstance(node, ast.BinOp) and type(node.op) in _BIN:
            self._validate_function(node.left, names, budget, depth + 1)
            self._validate_function(node.right, names, budget, depth + 1)
        elif isinstance(node, ast.UnaryOp) and (type(node.op) in _UNARY or isinstance(node.op, ast.Not)):
            self._validate_function(node.operand, names, budget, depth + 1)
        elif isinstance(node, ast.BoolOp) and isinstance(node.op, (ast.And, ast.Or)):
            for value in node.values:
                self._validate_function(value, names, budget, depth + 1)
        elif isinstance(node, ast.Subscript) and not isinstance(node.slice, ast.Slice):
            self._validate_function(node.value, names, budget, depth + 1)
            self._validate_function(node.slice, names, budget, depth + 1)
        elif isinstance(node, ast.Compare) and all(type(op) in _COMPARE for op in node.ops):
            self._validate_function(node.left, names, budget, depth + 1)
            for value in node.comparators:
                self._validate_function(value, names, budget, depth + 1)
        elif isinstance(node, ast.IfExp):
            for child in (node.test, node.body, node.orelse):
                self._validate_function(child, names, budget, depth + 1)
        else:
            raise SyntaxError("constexpr body permits only parameters and bounded pure expressions")

    def _evaluate(self, node, names, budget, depth=0, allow_calls=True):
        budget.consume(depth)
        def child(value):
            return self._evaluate(value, names, budget, depth + 1, allow_calls)
        if isinstance(node, ast.Constant):
            return _checked(node.value)
        if isinstance(node, ast.Name) and node.id in names:
            return names[node.id]
        if isinstance(node, ast.Tuple) and len(node.elts) <= _MAX_ITEMS:
            return tuple(child(item) for item in node.elts)
        if isinstance(node, ast.BinOp) and type(node.op) in _BIN:
            left, right = child(node.left), child(node.right)
            if type(left) is not int or type(right) is not int:
                raise SyntaxError("Compile-time arithmetic requires exact integers")
            # Bound work *before* performing a shift or exponentiation.
            if isinstance(node.op, (ast.LShift, ast.RShift, ast.Pow)) and not 0 <= right <= _MAX_BITS:
                raise SyntaxError("Compile-time shift or exponent exceeds integer budget")
            try:
                return _checked(_BIN[type(node.op)](left, right))
            except ArithmeticError as error:
                raise SyntaxError("Invalid compile-time integer arithmetic") from error
        if isinstance(node, ast.UnaryOp):
            value = child(node.operand)
            if isinstance(node.op, ast.Not):
                return not value
            if type(node.op) in _UNARY and type(value) is int:
                return _checked(_UNARY[type(node.op)](value))
        if isinstance(node, ast.BoolOp) and isinstance(node.op, (ast.And, ast.Or)):
            for item in node.values:
                result = child(item)
                if (isinstance(node.op, ast.And) and not result) or (isinstance(node.op, ast.Or) and result):
                    return result
            return result
        if isinstance(node, ast.Subscript) and not isinstance(node.slice, ast.Slice):
            value, index = child(node.value), child(node.slice)
            if type(value) not in (tuple, str, bytes) or type(index) is not int:
                raise SyntaxError("Compile-time indexing requires an immutable sequence and exact integer")
            try:
                return value[index]
            except IndexError as error:
                raise SyntaxError("Compile-time index out of range") from error
        if isinstance(node, ast.Compare) and all(type(op) in _COMPARE for op in node.ops):
            left = child(node.left)
            for op, operand in zip(node.ops, node.comparators):
                right = child(operand)
                if type(left) is not int or type(right) is not int:
                    raise SyntaxError("Compile-time comparisons require exact integers")
                if not _COMPARE[type(op)](left, right):
                    return False
                left = right
            return True
        if isinstance(node, ast.IfExp):
            return child(node.body if child(node.test) else node.orelse)
        if (allow_calls and isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                and node.func.id in self.functions and not node.keywords):
            parameters, expression = self.functions[node.func.id]
            if len(node.args) != len(parameters):
                raise SyntaxError("constexpr call argument count mismatch")
            values = [child(arg) for arg in node.args]
            return self._evaluate(expression, dict(zip(parameters, values)), budget,
                                  depth + 1, False)
        raise SyntaxError("Unsupported compile-time expression")

    def lower(self, line, mask, comment, in_block):
        """Return one Python line, or None for ordinary source."""
        match = _FUNCTION.match(line) or _CONST.match(line)
        if not match:
            return None
        prefix = "constexpr" if len(match.groups()) == 3 else "const"
        start = len(match.group(1))
        if mask[start:start + len(prefix)] != prefix:
            return None
        if in_block or match.group(1):
            raise SyntaxError("Compile-time declarations must be at module level")
        if len(self.constants) + len(self.functions) >= _MAX_DECLARATIONS:
            raise SyntaxError("Compile-time declaration limit exceeded")
        name = _identifier(match.group(2))
        if name in self.constants or name in self.functions:
            raise SyntaxError(f"Duplicate compile-time declaration: {name}")
        text = line[match.end():comment].strip()
        tree = _parse_expression(text)
        suffix = " " + line[comment:] if comment < len(line) else ""
        if prefix == "constexpr":
            raw = match.group(3).strip()
            params = tuple(_identifier(part.strip()) for part in raw.split(",")) if raw else ()
            if len(params) > 16 or len(set(params)) != len(params):
                raise SyntaxError("constexpr requires at most 16 distinct parameters")
            self._validate_function(tree, set(params), _Budget())
            self.functions[name] = (params, tree)
            return f"def {name}({', '.join(params)}): return {text}{suffix}"
        value = self._evaluate(tree, self.constants, _Budget())
        # Limit expanded literal text, including nested tuples reused by name.
        rendered = _bounded_repr(value)
        self.constants[name] = value
        return f"{name} = {rendered}{suffix}"
