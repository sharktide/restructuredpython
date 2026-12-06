"""Bounded, scope-preserving loop unrolling for explicit REPY directives."""
import ast
import copy
import unicodedata

DEFAULT_MAX_UNROLL = 128
HARD_MAX_UNROLL = 4096
MAX_EXPANDED_NODES = 200_000
MAX_EXPANDED_BYTES = 8 * 1024 * 1024


def validate_max_unroll(value):
    if type(value) is not int or not 1 <= value <= HARD_MAX_UNROLL:
        raise ValueError(f"max_unroll must be an integer from 1 to {HARD_MAX_UNROLL}")
    return value


def directive_unroll(options, limit):
    """Parse options without evaluating user-supplied expressions."""
    call = ast.parse(f"_options({options})", mode="eval").body
    values = [kw.value for kw in call.keywords if kw.arg == "unroll"]
    if not values:
        return 0, False, False
    if len(values) != 1 or not isinstance(values[0], ast.Constant):
        raise SyntaxError("unroll must be one integer literal")
    factor = values[0].value
    if type(factor) is not int or not 0 <= factor <= limit:
        raise SyntaxError(f"Loop unrolling must be an integer from 0 to {limit}; raise --max-unroll explicitly")
    flags = {"profile": False, "gct": False}
    if factor > 1:
        seen = {"unroll"}
        if call.args:
            raise SyntaxError("Unrolling requires explicit keyword options")
        for kw in call.keywords:
            if kw.arg == "unroll":
                continue
            if kw.arg in seen or kw.arg not in {"profile", "gct", "cache", "parallel", "multithreading"}:
                raise SyntaxError("Unsupported or duplicate loop unrolling option")
            seen.add(kw.arg)
            if not isinstance(kw.value, ast.Constant) or type(kw.value.value) is not bool:
                raise SyntaxError("Unrolling options must be boolean literals")
            if kw.arg in flags:
                flags[kw.arg] = kw.value.value
            elif kw.value.value:
                raise SyntaxError("unroll > 1 cannot be combined with caching or parallel execution")
    return factor, flags["profile"], flags["gct"]


def marker_name(source):
    source = unicodedata.normalize("NFKC", source)
    index = 0
    while True:
        name = f"_repy_unroll_marker_{index}"
        if name not in source:
            return name
        index += 1


def expand_unroll(source, marker):
    """Expand marked loops without moving their bodies into another scope."""
    tree = ast.parse(source)
    normalized_source = unicodedata.normalize("NFKC", source)
    serial = 0
    nodes = 0
    size = 0

    def unique():
        nonlocal serial
        while True:
            serial += 1
            prefix = f"{marker}_{serial}"
            if prefix not in normalized_source:
                return prefix

    def marker_factor(node):
        if (isinstance(node, ast.Expr) and isinstance(node.value, ast.Call)
                and isinstance(node.value.func, ast.Name) and node.value.func.id == marker):
            return tuple(arg.value for arg in node.value.args)
        return None

    def make_loop(loop, factor, profile, gct):
        nonlocal nodes, size
        if not isinstance(loop, (ast.For, ast.While)):
            raise SyntaxError("unroll requires a synchronous for or while loop")
        cost = sum(1 for _ in ast.walk(loop)) * factor + factor * 30
        if nodes + cost > MAX_EXPANDED_NODES:
            raise SyntaxError("Loop unrolling exceeds the compiler expansion budget")
        byte_cost = (len(ast.unparse(ast.fix_missing_locations(loop)).encode("utf-8")) + 512) * factor
        if size + byte_cost > MAX_EXPANDED_BYTES:
            raise SyntaxError("Loop unrolling exceeds the compiler expansion budget")
        nodes += cost
        size += byte_cost
        prefix = unique()
        exhausted = prefix + "_exhausted"
        iterator = prefix + "_iterator"
        item = prefix + "_item"
        builtins = prefix + "_builtins"
        for_loop = isinstance(loop, ast.For)
        clock = prefix + "_clock"
        start = prefix + "_start"
        gc = prefix + "_gc"
        setup = ast.parse(f"{exhausted} = False").body
        if gct:
            setup += ast.parse(f"import gc as {gc}\n{gc}.collect()\ndel {gc}").body
        if profile:
            setup += ast.parse(f"import time as {clock}\n{start} = {clock}.perf_counter()").body
        if for_loop:
            setup += ast.parse(f"import builtins as {builtins}\n{iterator} = None\n{item} = None").body
            initial = ast.parse(f"{iterator} = {builtins}.iter(None)").body[0]
            initial.value.args[0] = loop.iter
            step = ast.parse(
                f"try:\n    {item} = {builtins}.next({iterator})\n"
                f"except {builtins}.StopIteration:\n    {exhausted} = True\n    break"
            ).body
            step += [ast.Assign(targets=[loop.target], value=ast.Name(id=item, ctx=ast.Load()))]
            step += ast.parse(f"{item} = None").body
        else:
            initial = None
            step = [ast.If(test=ast.UnaryOp(op=ast.Not(), operand=loop.test),
                           body=ast.parse(f"{exhausted} = True\nbreak").body, orelse=[])]
        body = []
        for _ in range(factor):
            body.extend(copy.deepcopy(step))
            body.extend(copy.deepcopy(loop.body))
        repeated = ast.While(test=ast.Constant(True), body=body, orelse=[])
        inner = [repeated]
        if for_loop:
            # Release the iterator before running the original for-else suite,
            # including when the original body raises or returns.
            inner = [initial, ast.Try(body=[repeated], handlers=[], orelse=[],
                        finalbody=ast.parse(f"{iterator} = None\n{item} = None").body)]
        if loop.orelse:
            inner.append(ast.If(test=ast.Name(id=exhausted, ctx=ast.Load()),
                                body=loop.orelse, orelse=[]))
        cleanup = [exhausted] + ([iterator, item, builtins] if for_loop else [])
        if profile:
            inner += ast.parse(f'print(f"[PROFILE] Loop took {{{clock}.perf_counter() - {start}:.4f}}s")').body
            cleanup += [clock, start]
        return setup + [ast.Try(body=inner, handlers=[], orelse=[],
                           finalbody=ast.parse("del " + ", ".join(cleanup)).body)]

    class Transformer(ast.NodeTransformer):
        def generic_visit(self, node):
            for field, value in ast.iter_fields(node):
                if isinstance(value, list):
                    out = []
                    index = 0
                    while index < len(value):
                        child = value[index]
                        factor = marker_factor(child)
                        if factor is not None:
                            if index + 1 == len(value):
                                raise SyntaxError("unroll directive must precede a loop")
                            loop = self.visit(value[index + 1])
                            out.extend(make_loop(loop, *factor))
                            index += 2
                        else:
                            out.append(self.visit(child) if isinstance(child, ast.AST) else child)
                            index += 1
                    setattr(node, field, out)
                elif isinstance(value, ast.AST):
                    setattr(node, field, self.visit(value))
            return node

    tree = Transformer().visit(tree)
    result = ast.unparse(ast.fix_missing_locations(tree)) + "\n"
    if len(result.encode("utf-8")) > len(source.encode("utf-8")) + MAX_EXPANDED_BYTES:
        raise SyntaxError("Loop unrolling exceeds the compiler output budget")
    return result
