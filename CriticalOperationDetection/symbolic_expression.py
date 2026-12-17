"""Validated symbolic parsing and occurrence-specific graph expansion."""
import ast
import operator

import sympy as sp


def _expression(source, symbols):
    binary = {ast.Add: operator.add, ast.Sub: operator.sub,
              ast.Mult: operator.mul, ast.Div: operator.truediv,
              ast.Pow: operator.pow, ast.FloorDiv: lambda a, b: sp.floor(a/b),
              ast.Mod: sp.Mod}
    functions = {name: getattr(sp, name) for name in
                 ('sin', 'cos', 'tan', 'asin', 'acos', 'atan', 'sqrt',
                  'exp', 'log', 'sinh', 'cosh', 'tanh', 'floor', 'ceiling')}
    functions.update(abs=sp.Abs, fabs=sp.Abs, min=sp.Min, max=sp.Max,
                     Abs=sp.Abs, Min=sp.Min, Max=sp.Max, Mod=sp.Mod, sign=sp.sign,
                     Piecewise=sp.Piecewise, And=sp.And, Or=sp.Or, Not=sp.Not,
                     Eq=sp.Eq, Ne=sp.Ne, Lt=sp.Lt, Le=sp.Le, Gt=sp.Gt, Ge=sp.Ge,
                     relu=lambda x: sp.Max(0, x),
                     ceil=sp.ceiling, ceiling=sp.ceiling,
                     trunc=lambda x: sp.Piecewise((sp.floor(x), x >= 0), (sp.ceiling(x), True)),
                     log10=lambda x: sp.log(x, 10))

    def convert(node):
        if isinstance(node, ast.Constant) and type(node.value) is bool:
            return sp.true if node.value else sp.false
        if isinstance(node, ast.Tuple):
            return tuple(convert(item) for item in node.elts)
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            return sp.Rational(str(node.value))
        if isinstance(node, ast.Name):
            if node.id in symbols:
                return symbols[node.id]
            if node.id in ('pi', 'e', 'E'):
                return sp.pi if node.id == 'pi' else sp.E
            raise ValueError(f'Unknown intermediate variable: {node.id}')
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            if node.value.id == 'math' and node.attr in ('pi', 'e'):
                return sp.pi if node.attr == 'pi' else sp.E
        if isinstance(node, ast.BinOp) and type(node.op) in binary:
            return binary[type(node.op)](convert(node.left), convert(node.right))
        if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.BitAnd, ast.BitOr)):
            return (sp.And if isinstance(node.op, ast.BitAnd) else sp.Or)(convert(node.left), convert(node.right))
        if isinstance(node, ast.Compare):
            relations = {ast.Lt: sp.Lt, ast.LtE: sp.Le, ast.Gt: sp.Gt, ast.GtE: sp.Ge,
                         ast.Eq: sp.Eq, ast.NotEq: sp.Ne}
            left, conditions = convert(node.left), []
            for relation, right in zip(node.ops, node.comparators):
                if type(relation) not in relations:
                    raise ValueError('Unsupported boundary condition')
                right = convert(right)
                conditions.append(relations[type(relation)](left, right))
                left = right
            return sp.And(*conditions)
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            return convert(node.operand) * (-1 if isinstance(node.op, ast.USub) else 1)
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.Invert, ast.Not)):
            return sp.Not(convert(node.operand))
        if isinstance(node, ast.Call) and not node.keywords:
            name = node.func.id if isinstance(node.func, ast.Name) else None
            if (isinstance(node.func, ast.Attribute) and
                    isinstance(node.func.value, ast.Name) and node.func.value.id == 'math'):
                name = node.func.attr
            if name in functions:
                return functions[name](*(convert(arg) for arg in node.args))
        raise ValueError('Unsupported boundary expression')

    return convert(ast.parse(source, mode='eval').body)


def _graph_resolver(graph, symbols, *, internal_arithmetic=False):
    nodes = {node['id']: node for node in graph['nodes']}
    incoming = {}
    for edge in graph['edges']:
        if edge['kind'] == 'data':
            incoming.setdefault(edge['target'], []).append((edge['operand'], edge['source']))
    cache, active = {}, set()

    def resolve(node_id):
        if node_id in cache:
            return cache[node_id]
        if node_id in active:
            raise ValueError('Cyclic nominal graph dependency')
        active.add(node_id)
        try:
            node = nodes[node_id]
            references = node.get('operands')
            if references is None:
                references = [source for _, source in sorted(incoming.get(node_id, []))]
            if node['kind'] == 'input':
                result = symbols[node['label']]
            elif node['kind'] == 'constant':
                # Resolve the same constant used by interval execution. A
                # display float is never an exact replacement for its bounds.
                source = node.get('expression', node.get('label', ''))
                named = {'math.pi': sp.pi, 'pi': sp.pi, 'math.e': sp.E,
                         'e': sp.E, 'E': sp.E, 'math.tau': 2*sp.pi, 'tau': 2*sp.pi}
                if source in named:
                    result = named[source]
                else:
                    bounds = node.get('nominal_bounds')
                    if bounds is not None:
                        lower, upper = map(sp.Rational, bounds)
                        if lower != upper:
                            raise ValueError('A non-point graph constant has no exact symbolic representation.')
                        result = lower
                    else:
                        result = sp.Rational(node['value'])
            elif node['kind'] in ('assignment', 'output') and len(references) == 1:
                result = resolve(references[0])
            elif (internal_arithmetic and node.get('operation') in ('abs', 'fabs')
                  and node.get('piecewise_result')):
                # Follow the shared operation recipe, retaining both paths.
                # The nominal selected_branch is deliberately not consulted.
                result = resolve(node['piecewise_result'])
            elif internal_arithmetic and node.get('operation') == 'select':
                condition, yes, no = map(resolve, references)
                result = sp.Piecewise((yes, condition), (no, True))
            elif node['kind'] == 'comparison':
                relations = {'<': sp.Lt, '<=': sp.Le, '>': sp.Gt, '>=': sp.Ge,
                             '==': sp.Eq, '!=': sp.Ne}
                result = relations[node.get('operation', node['label'])](*map(resolve, references))
                if not internal_arithmetic:
                    result = sp.Piecewise((1, result), (0, True))
            else:
                operation = node.get('operation', node['label'])
                arguments = {f'arg{i}': resolve(ref) for i, ref in enumerate(references)}
                names = list(arguments)
                if operation in ('+', '-', '*', '/', '**', '//', '%') and len(names) == 2:
                    source = f'{names[0]} {operation} {names[1]}'
                elif operation in ('+', '-') and len(names) == 1:
                    source = f'{operation}{names[0]}'
                elif operation == 'pow':
                    source = f'{names[0]} ** {names[1]}'
                elif operation.isidentifier():
                    source = f"{operation}({', '.join(names)})"
                else:
                    raise ValueError(f'Unsupported graph operation: {operation}')
                result = _expression(source, arguments)
            cache[node_id] = result
            return result
        finally:
            active.remove(node_id)

    def expand(source):
        bindings = dict(symbols)
        for node in ast.walk(ast.parse(source, mode='eval')):
            if isinstance(node, ast.Name) and node.id in nodes:
                bindings[node.id] = resolve(node.id)
        return _expression(source, bindings)

    return expand


