"""Recognize narrow, auditable native function IR patterns.

The original Python function is always emitted. Only explicitly annotated
functions are eligible; unsupported patterns raise a useful compile error.
"""
import ast
import unicodedata

from .unroll import marker_name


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
    return marker_name(unicodedata.normalize("NFKC", source)).replace(
        "_repy_unroll_marker_", "_repy_native_marker_"
    ) if "_repy_native_marker_" not in source else _unique(source)


def _unique(source):
    normalized = unicodedata.normalize("NFKC", source)
    index = 0
    while f"_repy_native_marker_{index}" in normalized:
        index += 1
    return f"_repy_native_marker_{index}"


def _name(node, value):
    return isinstance(node, ast.Name) and node.id == value


def _constant(node, value):
    return isinstance(node, ast.Constant) and type(node.value) is type(value) and node.value == value


def _body(fn):
    body = fn.body
    if (body and isinstance(body[0], ast.Expr)
            and isinstance(body[0].value, ast.Constant) and isinstance(body[0].value.value, str)):
        return body[1:]
    return body


def recognize(fn):
    """Return a kernel ID for a structurally identical supported function."""
    args = fn.args
    if (args.posonlyargs or args.kwonlyargs or args.vararg or args.kwarg or args.defaults
            or any(a.annotation is not None and not isinstance(a.annotation, (ast.Name, ast.Subscript))
                   for a in args.args)):
        return None
    names = [arg.arg for arg in args.args]
    body = _body(fn)
    if len(names) == 1 and len(body) == 3:
        init, loop, ret = body
        if (isinstance(init, ast.Assign) and len(init.targets) == 1
                and isinstance(init.targets[0], ast.Name) and _constant(init.value, 0)
                and isinstance(loop, ast.For) and isinstance(loop.target, ast.Name)
                and _name(loop.iter, names[0]) and not loop.orelse and len(loop.body) == 1
                and isinstance(ret, ast.Return)):
            accumulator, item = init.targets[0].id, loop.target.id
            update = loop.body[0]
            if (len({accumulator, item, names[0]}) == 3
                    and isinstance(update, ast.AugAssign) and _name(update.target, accumulator)
                    and isinstance(update.op, ast.Add) and _name(ret.value, accumulator)):
                if _name(update.value, item):
                    return "sum_ints"
                call = update.value
                if (isinstance(call, ast.Call) and _name(call.func, "len")
                        and len(call.args) == 1 and _name(call.args[0], item) and not call.keywords
                        and "len" not in {accumulator, item, names[0]}):
                    return "sum_lengths"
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
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if any(_name(dec, marker) for dec in node.decorator_list):
                if node not in tree.body or not isinstance(node, ast.FunctionDef):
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
    alias = _unique(source)
    for node, kernel in marked:
        node.decorator_list = [ast.Call(func=ast.Name(id=alias, ctx=ast.Load()),
                                       args=[ast.Constant(kernel)], keywords=[])]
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
