"""Explicit, bounded integer-to-C AOT backend; no runtime compilation."""
import ast
import functools
import hashlib
import importlib
import os
import sys
from dataclasses import dataclass

MAX_SOURCE = 256 * 1024
MAX_FUNCTIONS = 64
MAX_NODES = 64
MAX_DEPTH = 16
MAX_ARGS = 8
MAX_LOOP_ITERATIONS = 32768

_PREAMBLE = """#define PY_SSIZE_T_CLEAN
#include <Python.h>
#include <limits.h>

static int add_i(long long a, long long b, long long *out) {
    if ((b > 0 && a > LLONG_MAX-b) || (b < 0 && a < LLONG_MIN-b)) return 0;
    *out = a+b; return 1;
}
static int sub_i(long long a, long long b, long long *out) {
    if ((b > 0 && a < LLONG_MIN+b) || (b < 0 && a > LLONG_MAX+b)) return 0;
    *out = a-b; return 1;
}
static int mul_i(long long a, long long b, long long *out) {
    if (a >= -2147483648LL && a <= 2147483647LL &&
        b >= -2147483648LL && b <= 2147483647LL) {
        *out = a*b; return 1;
    }
    if (a > 0) {
        if (b > LLONG_MAX/a || b < LLONG_MIN/a) return 0;
    } else if (a < 0) {
        if ((b > 0 && a < LLONG_MIN/b) ||
            (b < 0 && a < LLONG_MAX/b)) return 0;
    }
    *out = a*b; return 1;
}
static int divmod_i(long long a, long long b, long long *out, int mod) {
    if (b == 0 || (a == LLONG_MIN && b == -1)) return 0;
    long long q = a/b, r = a%b;
    if (r && ((r < 0) != (b < 0))) { --q; r += b; }
    *out = mod ? r : q; return 1;
}
static int exact_i(PyObject *obj, long long *out) {
    if (!obj || !PyLong_CheckExact(obj)) return 0;
    int overflow = 0;
    *out = PyLong_AsLongLongAndOverflow(obj, &overflow);
    if (PyErr_Occurred()) return -1;
    return !overflow;
}
"""

@dataclass(frozen=True)
class DirectPlan:
    companion: str
    c_source: str
    functions: tuple[tuple[str, int], ...]
    range_functions: tuple[str, ...] = ()
    dependencies: tuple[tuple[str, tuple[str, ...]], ...] = ()

    def wrapper(self, original: bytes) -> bytes:
        # The input was validated as Python; this suffix contains ASCII only.
        alias = self.companion + "_bind"
        names = repr(self.functions)
        extra = (", " + repr(self.range_functions) + ", " + repr(self.dependencies)
                 if self.dependencies else ", " + repr(self.range_functions) if self.range_functions else "")
        suffix = (
            "\nfrom restructuredpython.direct_c import bind_module as " + alias + "\n"
            + alias + "(globals(), " + repr(self.companion) + ", " + names + extra + ")\n"
            + "del " + alias + "\n"
        )
        return original + suffix.encode("ascii")


def _body(fn):
    body = fn.body
    if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) and type(body[0].value.value) is str:
        return body[1:]
    return body


def _name(node, value):
    return isinstance(node, ast.Name) and node.id == value


class _Emitter:
    def __init__(self, names, helpers=None):
        self.names = names
        self.lines = []
        self.count = 0
        self.locals = {}
        self.statement_count = 0
        self.expressions = {}
        self.has_loops = False
        self.has_range = False
        self.helpers = helpers or {}
        self.dependencies = set()

    def condition(self, node, depth=0):
        self.count += 1
        if self.count > MAX_NODES or depth > MAX_DEPTH:
            raise ValueError("Direct C condition budget exceeded")
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            return f"!({self.condition(node.operand, depth+1)})"
        if isinstance(node, ast.BoolOp) and isinstance(node.op, (ast.And, ast.Or)):
            temp = f"truth{self.count}_{len(self.lines)}"
            first = self.condition(node.values[0], depth+1)
            self.lines.append(f"int {temp} = !!({first});")
            for child in node.values[1:]:
                self.lines.append(f"if ({temp if isinstance(node.op, ast.And) else '!' + temp}) {{")
                self.expressions.clear()
                value = self.condition(child, depth+1)
                self.lines.append(f"{temp} = !!({value});")
                self.lines.append("}")
                self.expressions.clear()
            return temp
        if isinstance(node, ast.Compare) and len(node.ops) == 1:
            operators = {ast.Eq: "==", ast.NotEq: "!=", ast.Lt: "<",
                         ast.LtE: "<=", ast.Gt: ">", ast.GtE: ">="}
            op = operators.get(type(node.ops[0]))
            if op is None:
                raise ValueError("Unsupported direct C comparison")
            a = self.expression(node.left, depth+1)
            b = self.expression(node.comparators[0], depth+1)
            return f"({a} {op} {b})"
        return self.expression(node, depth+1)

    def statements(self, statements, depth=0):
        # Only bounded assignments, conditionals and while statements. All bindings must be definite
        # at each read; branch-local C storage is declared at function scope.
        for stmt in statements:
            self.expressions.clear()
            self.statement_count += 1
            if self.statement_count > 64 or depth > MAX_DEPTH:
                raise ValueError("Direct C statement budget exceeded")
            if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name):
                name = stmt.targets[0].id
                value = self.expression(stmt.value)
                if name not in self.locals:
                    self.locals[name] = f"local{len(self.locals)}"
                self.names[name] = self.locals[name]
                self.lines.append(f"{self.names[name]} = {value};")
            elif (isinstance(stmt, ast.AugAssign) and isinstance(stmt.target, ast.Name)
                  and stmt.target.id in self.names):
                name = stmt.target.id
                # The existing storage is stable, and all values are exact
                # integers. Reuse the same checked arithmetic emitter.
                value = self.expression(ast.BinOp(left=ast.Name(id=name, ctx=ast.Load()),
                                                   op=stmt.op, right=stmt.value))
                self.lines.append(f"{self.names[name]} = {value};")
            elif isinstance(stmt, ast.If):
                test = self.condition(stmt.test)
                previous = self.names.copy()
                self.lines.append(f"if ({test}) {{")
                self.statements(stmt.body, depth+1)
                yes = self.names.copy()
                self.lines.append("} else {")
                self.names = previous.copy()
                self.statements(stmt.orelse, depth+1)
                no = self.names.copy()
                self.lines.append("}")
                # If a parameter is rebound on only one path, the C value
                # cannot be represented by one definite storage location.
                if any(yes[name] != no[name] for name in yes.keys() & no.keys()):
                    raise ValueError("Direct C branch rebinds a parameter on only one path")
                self.names = {name: yes[name] for name in yes.keys() & no.keys()}
            elif isinstance(stmt, ast.For) and not stmt.orelse:
                self.range_loop(stmt, depth)
            elif isinstance(stmt, ast.While) and not stmt.orelse:
                self.has_loops = True
                previous = self.names.copy()
                # Re-evaluate the condition on each iteration, with a single
                # function-wide counter shared by all nested loops.
                self.lines.append("for (;;) {")
                test = self.condition(stmt.test)
                self.lines.append(f"if (!({test})) break;")
                self.lines.append("if (loop_budget == 0) Py_RETURN_NOTIMPLEMENTED;")
                self.lines.append("--loop_budget;")
                self.statements(stmt.body, depth+1)
                # The loop may execute zero times. Only existing, stable
                # storage is available both at the back edge and after it.
                if any(self.names.get(name) != storage for name, storage in previous.items()):
                    raise ValueError("Direct C loop changes a pre-existing binding's storage; initialize locals before the loop")
                self.names = previous
                self.lines.append("}")
            else:
                raise ValueError("Direct C supports only simple assignments, if statements and bounded while statements before return")

    def range_loop(self, stmt, depth):
        iterator = stmt.iter
        if not (isinstance(stmt.target, ast.Name) and isinstance(iterator, ast.Call)
                and _name(iterator.func, "range") and not iterator.keywords
                and 1 <= len(iterator.args) <= 3):
            raise ValueError("Direct C supports only positional builtin range loops")
        target = stmt.target.id
        if target in self.names or target == "range":
            raise ValueError("Direct C range loop requires a fresh target")
        self.has_range = self.has_loops = True
        previous = self.names.copy()
        # Evaluate each argument exactly once, before loop initialization.
        # Snapshot values: loop body assignments cannot change range bounds.
        tag = f"range{self.statement_count}_{len(self.lines)}"
        args = [self.expression(arg) for arg in iterator.args]
        start, stop, step = ("0LL", args[0], "1LL") if len(args) == 1 else (
            args[0], args[1], args[2] if len(args) == 3 else "1LL")
        cur, limit, stride = tag+"_cur", tag+"_stop", tag+"_step"
        self.lines.extend([f"long long {cur} = {start};",
                           f"long long {limit} = {stop};",
                           f"long long {stride} = {step};",
                           f"if ({stride} == 0) Py_RETURN_NOTIMPLEMENTED;",
                           "for (;;) {",
                           f"if ({stride} > 0 ? {cur} >= {limit} : {cur} <= {limit}) break;",
                           "if (loop_budget == 0) Py_RETURN_NOTIMPLEMENTED;",
                           "--loop_budget;"])
        if target not in self.locals:
            self.locals[target] = f"local{len(self.locals)}"
        storage = self.locals[target]
        self.names[target] = storage
        self.lines.append(f"{storage} = {cur};")
        self.statements(stmt.body, depth+1)
        if any(self.names.get(name) != storage for name, storage in previous.items()):
            raise ValueError("Direct C range loop changes pre-existing binding storage")
        self.names = previous
        self.lines.extend([f"if (!add_i({cur}, {stride}, &{cur})) Py_RETURN_NOTIMPLEMENTED;", "}"])
        self.expressions.clear()

    def expression(self, node, depth=0):
        self.count += 1
        if self.count > MAX_NODES or depth > MAX_DEPTH:
            raise ValueError("Direct C expression budget exceeded")
        if isinstance(node, ast.Name) and node.id in self.names:
            return self.names[node.id]
        if isinstance(node, ast.Constant) and type(node.value) is int and -2**31 <= node.value < 2**31:
            return f"({node.value}LL)"
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in self.helpers:
            helper = node.func.id
            parameters, body = self.helpers[helper]
            if node.keywords or len(node.args) != len(parameters):
                raise ValueError("Direct C inline call requires exact positional arity")
            arguments = [self.expression(arg, depth+1) for arg in node.args]
            # Argument evaluation occurs once, in source order. The helper
            # contains no calls, assignments, external names or side effects.
            tag = f"inline{self.count}_{len(self.lines)}"
            bindings = {}
            for i, (name, value) in enumerate(zip(parameters, arguments)):
                storage = f"{tag}_{i}"
                self.lines.append(f"long long {storage} = {value};")
                bindings[name] = storage
            self.dependencies.add(helper)
            previous = self.names
            self.names = bindings
            self.expressions.clear()
            try:
                return self.expression(body, depth+1)
            finally:
                self.names = previous
                self.expressions.clear()
        if isinstance(node, ast.IfExp):
            # Branch-local temporaries cannot be shared across C scopes.
            self.expressions.clear()
            test = self.condition(node.test, depth+1)
            temp = f"choice{self.count}_{len(self.lines)}"
            self.lines.append(f"long long {temp};")
            self.lines.append(f"if ({test}) {{")
            self.expressions.clear()
            yes = self.expression(node.body, depth+1)
            self.lines.append(f"{temp} = {yes};")
            self.lines.append("} else {")
            self.expressions.clear()
            no = self.expression(node.orelse, depth+1)
            self.lines.append(f"{temp} = {no};")
            self.lines.append("}")
            self.expressions.clear()
            return temp
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            value = self.expression(node.operand, depth+1)
            a, b, helper = "0LL", value, "sub_i"
        elif isinstance(node, ast.BinOp) and type(node.op) in (ast.Add, ast.Sub, ast.Mult, ast.FloorDiv, ast.Mod):
            a = self.expression(node.left, depth+1)
            b = self.expression(node.right, depth+1)
            helper = {ast.Add: "add_i", ast.Sub: "sub_i", ast.Mult: "mul_i",
                      ast.FloorDiv: "divmod_i", ast.Mod: "divmod_i"}[type(node.op)]
        else:
            raise ValueError("Direct C supports only parameter names and bounded integer arithmetic")
        flag = ", 1" if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mod) else ", 0"
        extra = flag if helper == "divmod_i" else ""
        key = (helper, a, b, extra)
        if key in self.expressions:
            return self.expressions[key]
        temp = f"v{self.count}_{len(self.lines)}"
        self.lines.append(f"long long {temp};")
        self.lines.append(f"if (!{helper}({a}, {b}, &{temp}{extra})) Py_RETURN_NOTIMPLEMENTED;")
        self.expressions[key] = temp
        return temp


def _function(fn, index, helpers):
    args = fn.args
    if (fn.decorator_list or getattr(fn, "type_params", ()) or fn.returns is not None
            or args.posonlyargs or args.kwonlyargs or args.vararg or args.kwarg or args.defaults
            or not 1 <= len(args.args) <= MAX_ARGS or any(a.annotation is not None for a in args.args)):
        raise ValueError("Direct C functions require 1–8 simple unannotated parameters and no decorators")
    names = [arg.arg for arg in args.args]
    body = _body(fn)
    reduction = len(body) == 3 and isinstance(body[1], ast.For) and _name(body[1].iter, names[0])
    if reduction:
        init, loop, ret = body
        if not (isinstance(init, ast.Assign) and len(init.targets) == 1
                and isinstance(init.targets[0], ast.Name)
                and isinstance(init.value, ast.Constant) and type(init.value.value) is int and init.value.value == 0
                and isinstance(loop, ast.For) and isinstance(loop.target, ast.Name)
                and _name(loop.iter, names[0]) and not loop.orelse and len(loop.body) == 1
                and isinstance(ret, ast.Return)):
            raise ValueError("Unsupported direct C reduction shape")
        acc, item = init.targets[0].id, loop.target.id
        update = loop.body[0]
        if (acc in names or item in names or item == acc or not _name(ret.value, acc)
                or not isinstance(update, ast.AugAssign) or not _name(update.target, acc)
                or not isinstance(update.op, ast.Add)):
            raise ValueError("Unsupported direct C reduction body")
        expression = update.value
    elif body and isinstance(body[-1], ast.Return):
        expression = body[-1].value
        # Returning a parameter directly must preserve object identity.
        if not isinstance(expression, (ast.BinOp, ast.UnaryOp)):
            # Keep scalar return types and identity contract unchanged.
            raise ValueError("Direct C scalar functions must return an arithmetic expression")
    else:
        raise ValueError("Direct C supports single-return functions or one sum reduction")
    bindings = {name: f"a{i}" for i, name in enumerate(names) if not reduction or i != 0}
    if reduction:
        bindings[item] = "item"
    local_names = set(names)
    local_names.update(node.id for node in ast.walk(fn)
                       if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store))
    visible_helpers = {name: helper for name, helper in helpers.items()
                       if name not in local_names and name != fn.name}
    emitter = _Emitter(bindings, visible_helpers)
    if not reduction:
        emitter.statements(body[:-1])
    if emitter.has_range and ('range' in names or any(isinstance(node, ast.Name) and node.id == 'range'
            and isinstance(node.ctx, ast.Store) for node in ast.walk(fn))):
        raise ValueError('Direct C cannot compile a locally rebound range')
    emitter.expressions.clear()
    result = emitter.expression(expression)
    lines = [f"static PyObject *fn{index}(PyObject *self, PyObject *args) {{",
             "(void)self;", f"if (PyTuple_GET_SIZE(args) != {len(names)}) Py_RETURN_NOTIMPLEMENTED;",
             "if (PyErr_CheckSignals() < 0) return NULL;", "int status;"]
    for i in range(1 if reduction else 0, len(names)):
        lines += [f"long long a{i};", f"status = exact_i(PyTuple_GET_ITEM(args, {i}), &a{i});",
                  "if (status < 0) return NULL;", "if (!status) Py_RETURN_NOTIMPLEMENTED;"]
    if reduction:
        lines += ["PyObject *seq = PyTuple_GET_ITEM(args, 0);",
                  "int is_list = PyList_CheckExact(seq);",
                  "if (!is_list && !PyTuple_CheckExact(seq)) Py_RETURN_NOTIMPLEMENTED;",
                  "Py_ssize_t n = is_list ? PyList_GET_SIZE(seq) : PyTuple_GET_SIZE(seq);",
                  "if (n > 32768) Py_RETURN_NOTIMPLEMENTED;",
                  "long long total = 0;",
                  "for (Py_ssize_t i = 0; i < n; ++i) {",
                  "long long item;",
                  "status = exact_i(is_list ? PyList_GET_ITEM(seq, i) : PyTuple_GET_ITEM(seq, i), &item);",
                  "if (status < 0) return NULL;", "if (!status) Py_RETURN_NOTIMPLEMENTED;"]
    if emitter.has_loops:
        lines.append(f"unsigned long loop_budget = {MAX_LOOP_ITERATIONS}UL;")
    lines += [f"long long {local};" for local in emitter.locals.values()]
    lines += emitter.lines
    if reduction:
        lines += [f"if (!add_i(total, {result}, &total)) Py_RETURN_NOTIMPLEMENTED;", "}",
                  "if (PyErr_CheckSignals() < 0) return NULL;", "return PyLong_FromLongLong(total);"]
    else:
        lines += ["if (PyErr_CheckSignals() < 0) return NULL;", f"return PyLong_FromLongLong({result});"]
    lines += ["}"]
    return "\n".join(lines), len(names), emitter.has_range, tuple(sorted(emitter.dependencies))


def _inline_candidates(body):
    """Select only single-return arithmetic helpers; no recursive expansion."""
    result = {}
    for fn in body:
        if not isinstance(fn, ast.FunctionDef):
            continue
        statements = _body(fn)
        if len(statements) != 1 or not isinstance(statements[0], ast.Return):
            continue
        value = statements[0].value
        if not isinstance(value, (ast.BinOp, ast.UnaryOp)):
            continue
        args = fn.args
        if (fn.decorator_list or getattr(fn, "type_params", ()) or fn.returns is not None
                or args.posonlyargs or args.kwonlyargs or args.vararg or args.kwarg or args.defaults
                or not 1 <= len(args.args) <= MAX_ARGS or any(a.annotation is not None for a in args.args)):
            continue
        names = tuple(arg.arg for arg in args.args)
        if any(isinstance(node, ast.Call) or (isinstance(node, ast.Name) and node.id not in names)
               for node in ast.walk(value)):
            continue
        result[fn.name] = (names, value)
    return result


def plan_direct_c(source: bytes, module: str) -> DirectPlan:
    if type(source) is not bytes:
        raise TypeError("Direct C source must be bytes")
    if len(source) > MAX_SOURCE:
        raise ValueError("Direct C source exceeds 256 KiB")
    if not module.isascii() or not module.isidentifier():
        raise ValueError("Direct C currently requires a flat ASCII module name")
    tree = ast.parse(source)
    compile(tree, "<direct C input>", "exec")
    body = tree.body
    if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) and type(body[0].value.value) is str:
        body = body[1:]
    if not 1 <= len(body) <= MAX_FUNCTIONS:
        raise ValueError("Direct C requires 1–64 functions in a dedicated module")
    functions, code, methods, range_functions, dependencies = [], [_PREAMBLE], [], [], []
    helpers = _inline_candidates(body)
    seen = set()
    for index, fn in enumerate(body):
        if (not isinstance(fn, ast.FunctionDef) or not fn.name.isascii()
                or fn.name.startswith("_") or fn.name in seen or fn.name == "globals"):
            raise ValueError("Direct C accepts only distinct public ASCII function definitions")
        seen.add(fn.name)
        compiled, arity, has_range, calls = _function(fn, index, helpers)
        if calls:
            dependencies.append((fn.name, calls))
        if has_range:
            range_functions.append(fn.name)
        functions.append((fn.name, arity))
        code.append(compiled)
        methods.append(f'    {{"{fn.name}", fn{index}, METH_VARARGS, NULL}},')
    if range_functions:
        code.append("static PyObject *range_is_builtin(PyObject *self, PyObject *value) { "
                    "(void)self; return PyBool_FromLong(value == (PyObject *)&PyRange_Type); }")
        methods.append('    {"_range_is_builtin", range_is_builtin, METH_O, NULL},')
    # Include the emitted implementation in the name so compiler changes
    # do not accidentally reuse an older companion for identical source.
    digest = hashlib.sha256(module.encode("ascii") + b"\0" + source + b"\0" + "\n".join(code).encode("ascii"))
    companion = "_repy_c_" + digest.hexdigest()[:32]
    code += ["static PyMethodDef methods[] = {", *methods, "    {NULL, NULL, 0, NULL}", "};",
             f'static struct PyModuleDef module = {{PyModuleDef_HEAD_INIT, "{companion}", NULL, -1, methods}};',
             f"PyMODINIT_FUNC PyInit_{companion}(void) {{ return PyModule_Create(&module); }}"]
    return DirectPlan(companion, "\n".join(code) + "\n", tuple(functions), tuple(range_functions), tuple(dependencies))


def bind_module(namespace, companion, functions, range_functions=(), dependencies=()):
    """Bind a trusted companion to its original Python functions."""
    if os.environ.get("REPY_PURE_PYTHON") == "1":
        return
    try:
        native = importlib.import_module(companion)
    except ModuleNotFoundError as error:
        if error.name != companion:
            raise
        return
    monitoring = getattr(sys, "monitoring", None)
    original_functions = {name: namespace[name] for name, _ in functions}
    original_codes = {name: fn.__code__ for name, fn in original_functions.items()}
    wrappers = {}
    wrapper_codes = {}
    calls_by_name = dict(dependencies)

    def bind(original, implementation, arity, uses_range, calls):
        original_code = original.__code__
        @functools.wraps(original)
        def call(*args, **kwargs):
            if (original.__code__ is not original_code or kwargs or len(args) != arity or sys.gettrace() is not None or sys.getprofile() is not None
                    or (monitoring is not None and any(monitoring.get_tool(i) is not None for i in range(6)))):
                return original(*args, **kwargs)
            if calls:
                if type(original.__globals__) is not dict:
                    return original(*args)
                for name in calls:
                    expected = wrappers[name]
                    if (original.__globals__.get(name) is not expected
                            or expected.__code__ is not wrapper_codes[name]
                            or original_functions[name].__code__ is not original_codes[name]):
                        return original(*args)
            if uses_range:
                if type(original.__globals__) is not dict or type(original.__builtins__) is not dict:
                    return original(*args)
                resolved = original.__globals__.get('range', original.__builtins__.get('range'))
                if not native._range_is_builtin(resolved):
                    return original(*args)
            result = implementation(*args)
            return original(*args) if result is NotImplemented else result
        call.__repy_native_kernel__ = "direct_c"
        return call

    for name, arity in functions:
        wrapper = bind(original_functions[name], getattr(native, name), arity,
                       name in range_functions, calls_by_name.get(name, ()))
        wrappers[name] = wrapper
        wrapper_codes[name] = wrapper.__code__
    namespace.update(wrappers)
