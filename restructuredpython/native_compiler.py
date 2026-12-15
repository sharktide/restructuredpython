"""Recognize narrow, auditable native function IR patterns.

The original Python function is always emitted. Only explicitly annotated
functions are eligible; unsupported patterns raise a useful compile error.
"""
import ast
import hashlib
import unicodedata
from .generated_names import numbered_marker



def native_options(options):
    call = ast.parse(f"_options({options})", mode="eval").body
    native = [kw.value for kw in call.keywords if kw.arg == "native"]
    if not native:
        return False
    if (len(native) != 1 or call.args or len(call.keywords) != 1
            or not isinstance(native[0], ast.Constant) or native[0].value is not True):
        raise SyntaxError("Native compilation requires <OPTIMIZE native=True> on its own")
    return True


def native_marker(source):
    return _unique(source)


def _unique(source):
    return numbered_marker(source, "_repy_native_marker_")


def _name(node, value):
    return isinstance(node, ast.Name) and node.id == value


def _constant(node, value):
    return isinstance(node, ast.Constant) and type(node.value) is type(value) and node.value == value


def _record_field(node, item):
    keys = []
    while isinstance(node, ast.Subscript):
        key = node.slice
        if (not isinstance(key, ast.Constant) or type(key.value) is not str
                or len(key.value) > 128 or len(keys) >= 4):
            return None
        keys.append(key.value)
        node = node.value
    if not keys or not _name(node, item):
        return None
    keys.reverse()
    return keys[0] if len(keys) == 1 else tuple(keys)


def _body(fn):
    body = fn.body
    if (body and isinstance(body[0], ast.Expr)
            and isinstance(body[0].value, ast.Constant) and isinstance(body[0].value.value, str)):
        return body[1:]
    return body


def _recognize_fused_fields(body, parameter):
    """Fuse two independent, exact-integer record reductions under guards."""
    if len(body) != 5 or not isinstance(body[-1], ast.Return):
        return None
    if isinstance(body[1], ast.For):
        init_a, loop_a, init_b, loop_b, ret = body
    else:
        init_a, init_b, loop_a, loop_b, ret = body
    accumulators = []
    for init in (init_a, init_b):
        if (not isinstance(init, ast.Assign) or len(init.targets) != 1
                or not isinstance(init.targets[0], ast.Name) or not _constant(init.value, 0)):
            return None
        accumulators.append(init.targets[0].id)
    if len(set([parameter, *accumulators])) != 3:
        return None
    if (not isinstance(ret.value, ast.Tuple) or len(ret.value.elts) != 2
            or not all(_name(node, name) for node, name in zip(ret.value.elts, accumulators))):
        return None
    fields = []
    for loop, accumulator in zip((loop_a, loop_b), accumulators):
        if (not isinstance(loop, ast.For) or not isinstance(loop.target, ast.Name)
                or loop.target.id in {parameter, *accumulators} or not _name(loop.iter, parameter)
                or loop.orelse or len(loop.body) != 1):
            return None
        update = loop.body[0]
        if (not isinstance(update, ast.AugAssign) or not _name(update.target, accumulator)
                or not isinstance(update.op, ast.Add)):
            return None
        field = _record_field(update.value, loop.target.id)
        if type(field) is not str:
            return None
        fields.append(field)
    return ("sum_field_pair_ints", tuple(fields))


# Postfix IR: (opcode, operand) pairs. Only a bounded integer grammar.
_EXPR_OPS = {ast.Add: 2, ast.Sub: 3, ast.Mult: 4, ast.FloorDiv: 6, ast.Mod: 7}
_EXPR_COMPARE = {ast.Eq: 8, ast.NotEq: 9, ast.Lt: 10, ast.LtE: 11, ast.Gt: 12, ast.GtE: 13}
_MAX_EXPR_INSTRUCTIONS = 32


def _integer_expression(node, item):
    program = []
    def emit(expr, depth=0):
        if depth > 16 or len(program) >= _MAX_EXPR_INSTRUCTIONS:
            return False
        if _name(expr, item):
            program.append((0, 0))
        elif isinstance(expr, ast.Constant) and type(expr.value) is int and -(2**31) <= expr.value < 2**31:
            program.append((1, expr.value))
        elif isinstance(expr, ast.BinOp) and type(expr.op) in _EXPR_OPS:
            if not emit(expr.left, depth+1) or not emit(expr.right, depth+1):
                return False
            program.append((_EXPR_OPS[type(expr.op)], 0))
        elif (isinstance(expr, ast.Compare) and len(expr.ops) == 1
              and type(expr.ops[0]) in _EXPR_COMPARE):
            if not emit(expr.left, depth+1) or not emit(expr.comparators[0], depth+1):
                return False
            program.append((_EXPR_COMPARE[type(expr.ops[0])], 0))
        elif isinstance(expr, ast.IfExp):
            if not all(emit(child, depth+1) for child in (expr.test, expr.body, expr.orelse)):
                return False
            program.append((14, 0))
        elif isinstance(expr, ast.UnaryOp) and isinstance(expr.op, ast.USub):
            if not emit(expr.operand, depth+1):
                return False
            program.append((5, 0))
        else:
            return False
        return len(program) <= _MAX_EXPR_INSTRUCTIONS
    if emit(node) and any(op == 0 for op, _ in program):
        return tuple(value for pair in program for value in pair)
    return None


def valid_integer_program(program):
    if type(program) is not tuple or not 2 <= len(program) <= 64 or len(program) % 2:
        return False
    depth = 0
    seen_item = False
    for op, arg in zip(program[::2], program[1::2]):
        if type(op) is not int or type(arg) is not int:
            return False
        if op == 0 and arg == 0:
            depth += 1
            seen_item = True
        elif op == 1 and -(2**31) <= arg < 2**31:
            depth += 1
        elif op in (2, 3, 4, *range(6, 14)) and arg == 0 and depth >= 2:
            depth -= 1
        elif op == 14 and arg == 0 and depth >= 3:
            depth -= 2
        elif op == 5 and arg == 0 and depth >= 1:
            pass
        else:
            return False
    return depth == 1 and seen_item


def _recognize_byte_count(body, names):
    if len(body) != 3 or len(names) != 2:
        return False
    init, loop, ret = body
    if not (isinstance(init, ast.Assign) and len(init.targets) == 1
            and isinstance(init.targets[0], ast.Name) and _constant(init.value, 0)
            and isinstance(loop, ast.For) and isinstance(loop.target, ast.Name)
            and _name(loop.iter, names[0]) and not loop.orelse and len(loop.body) == 1
            and isinstance(ret, ast.Return)):
        return False
    acc, item = init.targets[0].id, loop.target.id
    if len({acc, item, *names}) != 4 or not _name(ret.value, acc):
        return False
    condition = loop.body[0]
    if not (isinstance(condition, ast.If) and not condition.orelse and len(condition.body) == 1):
        return False
    test, update = condition.test, condition.body[0]
    return (isinstance(test, ast.Compare) and len(test.ops) == 1
            and isinstance(test.ops[0], ast.Eq) and _name(test.left, item)
            and _name(test.comparators[0], names[1])
            and isinstance(update, ast.AugAssign) and _name(update.target, acc)
            and isinstance(update.op, ast.Add) and _constant(update.value, 1))


def _recognize_integer_list(body, names):
    if len(body) != 3 or len(names) != 1:
        return None
    init, loop, ret = body
    if not (isinstance(init, ast.Assign) and len(init.targets) == 1
            and isinstance(init.targets[0], ast.Name)
            and isinstance(init.value, ast.List) and not init.value.elts
            and isinstance(loop, ast.For) and isinstance(loop.target, ast.Name)
            and _name(loop.iter, names[0]) and not loop.orelse and len(loop.body) == 1
            and isinstance(ret, ast.Return)):
        return None
    output, item = init.targets[0].id, loop.target.id
    if len({output, item, names[0]}) != 3 or not _name(ret.value, output):
        return None
    statement = loop.body[0]
    predicate = None
    if isinstance(statement, ast.If) and not statement.orelse and len(statement.body) == 1:
        predicate = statement.test
        statement = statement.body[0]
    if not isinstance(statement, ast.Expr) or not isinstance(statement.value, ast.Call):
        return None
    call = statement.value
    if not (isinstance(call.func, ast.Attribute) and call.func.attr == "append"
            and _name(call.func.value, output) and len(call.args) == 1 and not call.keywords):
        return None
    if predicate is not None:
        if not _name(call.args[0], item):
            return None
        program = _integer_expression(predicate, item)
        return ("filter_integer_expression", program) if program is not None else None
    program = _integer_expression(call.args[0], item)
    # Mapping must produce actual Python ints; comparisons and conditional
    # expressions may return bools or select the original object.
    if program is not None and all(op < 8 for op in program[::2]) and not _name(call.args[0], item):
        return ("map_integer_expression", program)
    return None


def _recognize_float_sum(body, names):
    if len(body) != 3 or len(names) != 1:
        return False
    init, loop, ret = body
    if not (isinstance(init, ast.Assign) and len(init.targets) == 1
            and isinstance(init.targets[0], ast.Name)
            and _constant(init.value, 0.0)
            and isinstance(loop, ast.For) and isinstance(loop.target, ast.Name)
            and _name(loop.iter, names[0]) and not loop.orelse and len(loop.body) == 1
            and isinstance(ret, ast.Return)):
        return False
    acc, item = init.targets[0].id, loop.target.id
    update = loop.body[0]
    return (len({acc, item, names[0]}) == 3 and _name(ret.value, acc)
            and isinstance(update, ast.AugAssign) and _name(update.target, acc)
            and isinstance(update.op, ast.Add) and _name(update.value, item))


def _recognize_dot_product(body, names):
    if len(body) != 3 or len(names) != 2 or "zip" in names:
        return False
    init, loop, ret = body
    if not (isinstance(init, ast.Assign) and len(init.targets) == 1
            and isinstance(init.targets[0], ast.Name) and _constant(init.value, 0)
            and isinstance(loop, ast.For) and isinstance(loop.target, ast.Tuple)
            and len(loop.target.elts) == 2 and all(isinstance(x, ast.Name) for x in loop.target.elts)
            and not loop.orelse and len(loop.body) == 1 and isinstance(ret, ast.Return)):
        return False
    acc = init.targets[0].id
    left, right = (x.id for x in loop.target.elts)
    if len({acc, left, right, *names}) != 5 or "zip" in {acc, left, right} or not _name(ret.value, acc):
        return False
    iterator = loop.iter
    update = loop.body[0]
    if not (isinstance(iterator, ast.Call) and _name(iterator.func, "zip")
            and len(iterator.args) == 2 and not iterator.keywords
            and all(_name(node, name) for node, name in zip(iterator.args, names))
            and isinstance(update, ast.AugAssign) and _name(update.target, acc)
            and isinstance(update.op, ast.Add) and isinstance(update.value, ast.BinOp)
            and isinstance(update.value.op, ast.Mult)):
        return False
    return _name(update.value.left, left) and _name(update.value.right, right)


def _recognize_seeded_extremum(body, names):
    if len(body) != 3 or len(names) != 2:
        return None
    init, loop, ret = body
    if not (isinstance(init, ast.Assign) and len(init.targets) == 1
            and isinstance(init.targets[0], ast.Name) and _name(init.value, names[1])
            and isinstance(loop, ast.For) and isinstance(loop.target, ast.Name)
            and _name(loop.iter, names[0]) and not loop.orelse and len(loop.body) == 1
            and isinstance(ret, ast.Return)):
        return None
    best, item = init.targets[0].id, loop.target.id
    if len({best, item, *names}) != 4 or not _name(ret.value, best):
        return None
    condition = loop.body[0]
    if not (isinstance(condition, ast.If) and not condition.orelse and len(condition.body) == 1):
        return None
    test, update = condition.test, condition.body[0]
    if not (isinstance(test, ast.Compare) and len(test.ops) == 1
            and _name(test.left, item) and _name(test.comparators[0], best)
            and isinstance(update, ast.Assign) and len(update.targets) == 1
            and _name(update.targets[0], best) and _name(update.value, item)):
        return None
    if isinstance(test.ops[0], ast.Gt):
        return "max_ints"
    if isinstance(test.ops[0], ast.Lt):
        return "min_ints"
    return None


def recognize(fn):
    """Return a kernel ID for a structurally identical supported function."""
    args = fn.args
    if (args.posonlyargs or args.kwonlyargs or args.vararg or args.kwarg or args.defaults
            or any(a.annotation is not None and not isinstance(a.annotation, (ast.Name, ast.Subscript))
                   for a in args.args)):
        return None
    names = [arg.arg for arg in args.args]
    body = _body(fn)
    extremum = _recognize_seeded_extremum(body, names)
    if extremum is not None:
        return extremum
    if _recognize_dot_product(body, names):
        return "dot_ints"
    if _recognize_float_sum(body, names):
        return "sum_floats"
    list_kernel = _recognize_integer_list(body, names)
    if list_kernel is not None:
        return list_kernel
    if _recognize_byte_count(body, names):
        return "count_byte"
    if len(names) == 1:
        fused = _recognize_fused_fields(body, names[0])
        if fused is not None:
            return fused
    if len(names) == 1 and len(body) == 3:
        init, loop, ret = body
        if (isinstance(init, ast.Assign) and len(init.targets) == 1
                and isinstance(init.targets[0], ast.Name) and _constant(init.value, 0)
                and isinstance(loop, ast.For) and isinstance(loop.target, ast.Name)
                and _name(loop.iter, names[0]) and not loop.orelse and len(loop.body) == 1
                and isinstance(ret, ast.Return)):
            accumulator, item = init.targets[0].id, loop.target.id
            update = loop.body[0]
            # A single guarded accumulation is equivalent to adding zero on
            # skipped iterations for exact integers. Preserve fallback otherwise.
            if (isinstance(update, ast.If) and not update.orelse and len(update.body) == 1
                    and isinstance(update.body[0], ast.AugAssign)
                    and _name(update.body[0].target, accumulator)
                    and isinstance(update.body[0].op, ast.Add)
                    and len({accumulator, item, names[0]}) == 3 and _name(ret.value, accumulator)):
                expression = ast.IfExp(test=update.test, body=update.body[0].value, orelse=ast.Constant(0))
                program = _integer_expression(expression, item)
                if program is not None:
                    return ("sum_integer_expression", program)
            if (len({accumulator, item, names[0]}) == 3
                    and isinstance(update, ast.AugAssign) and _name(update.target, accumulator)
                    and isinstance(update.op, ast.Add) and _name(ret.value, accumulator)):
                if _name(update.value, item):
                    return "sum_ints"
                field = _record_field(update.value, item)
                if field is not None:
                    return ("sum_field_ints", field)
                program = _integer_expression(update.value, item)
                if program is not None:
                    return ("sum_integer_expression", program)
                call = update.value
                if (isinstance(call, ast.Call) and _name(call.func, "len")
                        and len(call.args) == 1 and not call.keywords
                        and "len" not in {accumulator, item, names[0]}):
                    if _name(call.args[0], item):
                        return "sum_lengths"
                    field = _record_field(call.args[0], item)
                    if field is not None:
                        return ("sum_field_lengths", field)
    if len(names) == 2 and len(body) == 2:
        loop, ret = body
        if (isinstance(loop, ast.For) and isinstance(loop.target, ast.Name)
                and loop.target.id not in names and _name(loop.iter, names[1])
                and not loop.orelse and len(loop.body) == 1
                and isinstance(ret, ast.Return) and _constant(ret.value, False)):
            condition = loop.body[0]
            if (isinstance(condition, ast.If) and not condition.orelse and len(condition.body) == 1
                    and isinstance(condition.body[0], ast.Return) and _constant(condition.body[0].value, True)):
                test = condition.test
                if (isinstance(test, ast.Compare) and len(test.ops) == 1
                        and isinstance(test.ops[0], ast.In) and _name(test.left, loop.target.id)
                        and _name(test.comparators[0], names[0])):
                    return "contains_any"
    return None


def lower_native(source, marker):
    """Replace compiler markers with native runtime decorators."""
    tree = ast.parse(source)
    # Native wrappers are only supported at module scope: class/nested functions
    # may have class cells or closure semantics that this backend doesn't model.
    marked = []
    module_nodes = set(tree.body)
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if any(_name(dec, marker) for dec in node.decorator_list):
                if node not in module_nodes or not isinstance(node, ast.FunctionDef):
                    raise SyntaxError("native=True requires a module-level synchronous function")
                if len(node.decorator_list) != 1:
                    raise SyntaxError("Native functions cannot have additional decorators")
                kernel = recognize(node)
                if kernel is None:
                    raise SyntaxError(
                        f"Unsupported native function {node.name!r}: use a supported reduction or membership loop"
                    )
                marked.append((node, kernel))
    if not marked:
        raise SyntaxError("No eligible native function")
    digest = hashlib.sha256(source.encode('utf-8', errors='surrogatepass')).hexdigest()[:24]
    alias = f'_repy_native_dispatch_{digest}'
    normalized = unicodedata.normalize('NFKC', source)
    while alias in normalized:
        alias += '_'
    for node, kernel in marked:
        arguments = kernel if isinstance(kernel, tuple) else (kernel,)
        node.decorator_list = [ast.Call(func=ast.Name(id=alias, ctx=ast.Load()),
                                       args=[ast.Constant(value) for value in arguments], keywords=[])]
    index = 0
    for i, node in enumerate(tree.body):
        if (i == 0 and isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)
                and isinstance(node.value.value, str)):
            index = i + 1
        elif isinstance(node, ast.ImportFrom) and node.module == "__future__":
            index = i + 1
        else:
            break
    tree.body.insert(index, ast.ImportFrom(module="restructuredpython.native_runtime",
                                          names=[ast.alias(name="native_function", asname=alias)], level=0))
    return ast.unparse(ast.fix_missing_locations(tree)) + "\n"


def _valid_record_field(value):
    if type(value) is str:
        return len(value) <= 128
    return (type(value) is tuple and 2 <= len(value) <= 4
            and all(type(key) is str and len(key) <= 128 for key in value))


def _valid_kernel_arguments(args):
    if not args or not isinstance(args[0], ast.Constant) or type(args[0].value) is not str:
        return False
    if args[0].value in {"sum_lengths", "sum_ints", "contains_any", "count_byte", "sum_floats", "dot_ints", "max_ints", "min_ints"}:
        return len(args) == 1
    if args[0].value in {"sum_integer_expression", "map_integer_expression", "filter_integer_expression"}:
        if len(args) != 2 or not isinstance(args[1], ast.Tuple):
            return False
        try:
            return valid_integer_program(ast.literal_eval(args[1]))
        except (ValueError, SyntaxError):
            return False
    return (args[0].value in {"sum_field_lengths", "sum_field_ints", "sum_field_pair_ints"} and len(args) == 2
            and ((isinstance(args[1], ast.Constant) and _valid_record_field(args[1].value))
                 or (isinstance(args[1], ast.Tuple)
                     and all(isinstance(key, ast.Constant) for key in args[1].elts)
                     and _valid_record_field(tuple(key.value for key in args[1].elts)))))


def validate_native_bindings(source):
    """Reject a generated import name colliding with any included source.

    Each independently transpiled source has a deterministic name. Validate
    the complete module as a second line of defense against deliberate or
    accidental collisions. Dynamic globals() mutation is outside this contract.
    """
    if "_repy_native_dispatch_" not in source:
        return source
    tree = ast.parse(source)
    imports = set()
    allowed = set()
    functions = []
    for node in ast.walk(tree):
        if (isinstance(node, ast.ImportFrom) and node.level == 0
                and node.module == "restructuredpython.native_runtime"):
            for alias in node.names:
                if alias.name == "native_function" and (alias.asname or "").startswith("_repy_native_dispatch_"):
                    imports.add(alias.asname)
                    allowed.add(alias)
        elif isinstance(node, ast.FunctionDef):
            functions.append(node)
    if not imports:
        return source
    for node in functions:
        for dec in node.decorator_list:
            if (isinstance(dec, ast.Call) and isinstance(dec.func, ast.Name)
                    and dec.func.id in imports and _valid_kernel_arguments(dec.args)
                    and not dec.keywords):
                allowed.add(dec.func)
    for node in ast.walk(tree):
        if node in allowed:
            continue
        if isinstance(node, ast.Name):
            names = [node.id]
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.ExceptHandler,
                               ast.MatchAs, ast.MatchStar)):
            names = [node.name]
        elif isinstance(node, ast.MatchMapping):
            names = [node.rest]
        elif isinstance(node, ast.arg):
            names = [node.arg]
        elif isinstance(node, ast.alias):
            names = [node.asname or node.name.split(".")[0]]
        elif isinstance(node, (ast.Global, ast.Nonlocal)):
            names = node.names
        else:
            continue
        if any(name in imports for name in names):
            raise SyntaxError("Native compiler generated-name collision in combined source")
    return source
