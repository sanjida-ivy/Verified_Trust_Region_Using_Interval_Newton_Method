"""Occurrence-aware Cartesian branch expansion for the Identify table.

Keep impossible combinations and duplicate equations as separate derivations.
Integer cells remain explicit indexed families, not nominally selected cells.
"""
import ast
from itertools import product

import sympy as sp

from .boundary_simplification import simplify_boundary
from .symbolic_expression import _expression

MAX_DISPLAY_BRANCHES = 4096


def expand_boundary_combinations(boundary, graph, symbols):
    nodes = {node['id']: node for node in graph['nodes']}
    incoming = {}
    for edge in graph['edges']:
        if edge['kind'] == 'data':
            incoming.setdefault(edge['target'], []).append((edge['operand'], edge['source']))
    cache, parameters = {}, {}
    used = set(symbols) | {'k'}

    def cell(reference):
        if reference not in parameters:
            index = 0
            while f'j{index}' in used:
                index += 1
            name = f'j{index}'
            used.add(name)
            parameters[reference] = sp.Symbol(name, integer=True)
        return parameters[reference]

    def combine(groups):
        count = 0
        for combination in product(*groups):
            choices, conditions, values = {}, [], []
            compatible = True
            for value, guards, selected in combination:
                if any(key in choices and choices[key] != choice for key, choice in selected.items()):
                    compatible = False
                    break
                choices.update(selected)
                conditions.extend(guard for guard in guards if guard not in conditions)
                values.append(value)
            if compatible:
                count += 1
                if count > MAX_DISPLAY_BRANCHES:
                    raise ValueError(f'Complete branch expansion exceeds {MAX_DISPLAY_BRANCHES} combinations; no partial table was emitted.')
                yield values, conditions, choices

    def condition(a, relation, b=0):
        return f'({sp.sstr(a)}) {relation} ({sp.sstr(b)})'

    def expand(reference):
        if reference in cache:
            return cache[reference]
        node = nodes[reference]
        refs = node.get('operands')
        if refs is None:
            refs = [source for _, source in sorted(incoming.get(reference, []))]
        if node['kind'] == 'input':
            result = [(symbols[node['label']], [], {})]
        elif node['kind'] == 'constant':
            from .symbolic_expression import _graph_resolver
            result = [(_graph_resolver(graph, symbols)(reference), [], {})]
        elif node['kind'] in ('assignment', 'output') and len(refs) == 1:
            result = expand(refs[0])
        else:
            operation = node.get('operation', node['label'])
            result = []
            for args, guards, selected in combine([expand(ref) for ref in refs]):
                a = args[0]
                alternatives = []
                if operation in ('abs', 'fabs', 'relu'):
                    alternatives = [(a, [condition(a, '>=')]),
                                    (-a if operation != 'relu' else sp.Integer(0), [condition(a, '<')])]
                elif operation in ('min', 'max'):
                    for index, value in enumerate(args):
                        relations = []
                        for other, argument in enumerate(args):
                            if index == other:
                                continue
                            relation = ('<' if other < index else '<=') if operation == 'min' else (
                                        '>' if other < index else '>=')
                            relations.append(condition(value, relation, argument))
                        alternatives.append((value, relations))
                elif operation in ('floor', 'ceil', 'trunc', '//', '%'):
                    integer = cell(reference)
                    argument = a/args[1] if operation in ('//', '%') else a
                    extra = [condition(args[1], '!=')] if operation in ('//', '%') else []
                    floor_guards = [condition(integer, '<=', argument), condition(argument, '<', integer+1)]
                    ceil_guards = [condition(integer-1, '<', argument), condition(argument, '<=', integer)]
                    value = a-args[1]*integer if operation == '%' else integer
                    if operation == 'trunc':
                        alternatives = [(value, [condition(a, '>=')]+floor_guards),
                                        (value, [condition(a, '<')]+ceil_guards)]
                    else:
                        alternatives = [(value, extra+(ceil_guards if operation == 'ceil' else floor_guards))]
                elif operation in ('<', '<=', '>', '>=', '==', '!='):
                    opposite = {'<': '>=', '<=': '>', '>': '<=', '>=': '<', '==': '!=', '!=': '=='}
                    alternatives = [(sp.Integer(1), [condition(a, operation, args[1])]),
                                    (sp.Integer(0), [condition(a, opposite[operation], args[1])])]
                else:
                    bindings = {f'arg{i}': value for i, value in enumerate(args)}
                    names = list(bindings)
                    if operation in ('+', '-', '*', '/', '**', 'pow') and len(args) == 2:
                        operator = '**' if operation == 'pow' else operation
                        source = f'{names[0]} {operator} {names[1]}'
                    elif operation in ('+', '-') and len(args) == 1:
                        source = operation+names[0]
                    else:
                        source = f"{operation}({', '.join(names)})"
                    value = _expression(source, bindings)
                    extra = []
                    if operation == '/':
                        extra.append(condition(args[1], '!='))
                    elif operation == 'sqrt':
                        extra.append(condition(a, '>='))
                    elif operation in ('log', 'log10'):
                        extra.append(condition(a, '>'))
                        if len(args) == 2:
                            extra.extend((condition(args[1], '>'), condition(args[1], '!=', 1)))
                    elif operation in ('asin', 'acos'):
                        extra.extend((condition(a, '>=', -1), condition(a, '<=', 1)))
                    elif operation == 'tan':
                        extra.append(condition(sp.cos(a), '!='))
                    elif operation in ('pow', '**'):
                        if args[1].is_integer is not True:
                            extra.append(condition(a, '>'))
                        elif args[1].is_negative is True:
                            extra.append(condition(a, '!='))
                    alternatives = [(value, extra)]
                for index, (value, extra) in enumerate(alternatives):
                    result.append((value, guards+extra, {**selected, reference: index}))
                    if len(result) > MAX_DISPLAY_BRANCHES:
                        raise ValueError(f'Complete branch expansion exceeds {MAX_DISPLAY_BRANCHES} combinations; no partial table was emitted.')
        cache[reference] = result
        return result

    references = sorted({node.id for node in ast.walk(ast.parse(boundary['expression'], mode='eval'))
                         if isinstance(node, ast.Name) and node.id in nodes})
    rows = []
    for values, conditions, choices in combine([expand(ref) for ref in references]):
        bindings = {'k': sp.Symbol('k', integer=True), **symbols, **dict(zip(references, values))}
        function = _expression(boundary['expression'], bindings)
        bindings.update({str(value): value for value in parameters.values()})
        guards = []
        for item in conditions:
            if sp.false in guards:
                # Preserve the remaining written conditions, but do not attempt
                # to evaluate e.g. a quotient already known to be undefined.
                break
            guards.append(_expression(item, bindings))
        simplified = simplify_boundary(function, guards=guards, reserved=bindings, retain_infeasible=True)
        if not simplified['branches']:
            simplified['branches'] = [dict(function=sp.sstr(function),
                equation=f'{sp.sstr(function)} = 0', condition='False',
                status='Infeasible', reason='Boundary expression is undefined on this branch.')]
        for branch in simplified['branches']:
            all_conditions = list(conditions)
            derived_condition = _expression(branch['condition'], bindings)
            if derived_condition != sp.And(*guards) and derived_condition != sp.true:
                all_conditions.append(branch['condition'])
            rows.append({**branch, 'conditions': all_conditions,
                         'condition': ' and '.join(all_conditions) or 'True',
                         'choices': choices,
                         'parameters': [str(value) for value in parameters.values()]})
            if len(rows) > MAX_DISPLAY_BRANCHES:
                raise ValueError(f'Complete branch expansion exceeds {MAX_DISPLAY_BRANCHES} combinations; no partial table was emitted.')
    from .nominal_branches import annotate_nominal_branches
    annotate_nominal_branches(rows, nodes, incoming, parameters, symbols)
    return rows
