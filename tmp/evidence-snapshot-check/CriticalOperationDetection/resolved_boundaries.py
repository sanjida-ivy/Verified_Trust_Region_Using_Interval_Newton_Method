"""Attach portable input-space equations to the detected boundary records."""
import ast

import sympy as sp

from .symbolic_expression import _expression, _graph_resolver


def arithmetic_zero_boundary(expression):
    """Collapse branches only when they have the same zero equation."""
    expression = sp.piecewise_fold(expression)
    if not isinstance(expression, sp.Piecewise):
        return expression, []
    branches, zero_functions, prior = [], [], []
    for function, condition in expression.args:
        guard = sp.And(condition, sp.Not(sp.Or(*prior)))
        branches.append({'function': sp.sstr(function), 'condition': sp.sstr(guard),
                         'equation': f'{sp.sstr(function)} = 0'})
        prior.append(condition)
        coefficient, remainder = sp.factor_terms(function).as_coeff_Mul()
        zero_functions.append(remainder if coefficient.is_nonzero else function)
    # Multiplying an equation by a nonzero numerical constant preserves its
    # roots. Never discard guards when the branch zero sets differ.
    if expression.args[-1][1] == sp.true and all(item == zero_functions[0] for item in zero_functions):
        return zero_functions[0], branches
    return expression, branches


def resolve_record_boundaries(records, graph):
    symbols = {node['label']: sp.Symbol(node['label'], real=True)
               for node in graph['nodes'] if node['kind'] == 'input'}
    expand = _graph_resolver(graph, symbols)
    internal_expand = _graph_resolver(graph, symbols, internal_arithmetic=True)
    for record in records:
        functions, equations, variables = [], [], set()
        for boundary in record['boundaries']:
            boundary.update(boundary_function=None, boundary_equation=None,
                            variables=[], parameters=[], resolution_status='UNRESOLVED',
                            resolution_reason='')
            try:
                # Integer families are explicit equations, but require enumeration
                # before they can be sent to the scalar Interval Newton solver.
                family = 'k is any' in boundary.get('note', '')
                resolver = expand
                arithmetic_resolver = internal_expand
                if family:
                    if 'k' in symbols:
                        raise ValueError('Boundary parameter k conflicts with input k.')
                    resolver = _graph_resolver(graph, {**symbols, 'k': sp.Symbol('k', integer=True)})
                    arithmetic_resolver = _graph_resolver(graph, {**symbols, 'k': sp.Symbol('k', integer=True)},
                                                          internal_arithmetic=True)
                original = resolver(boundary['expression'])
                expression, branches = arithmetic_zero_boundary(arithmetic_resolver(boundary['expression']))
                if branches:
                    boundary['original_boundary_function'] = sp.sstr(original)
                    boundary['original_boundary_equation'] = f"{sp.sstr(original)} {boundary['relation']}"
                    boundary['arithmetic_branches'] = branches
                    boundary['boundary_derivation'] = 'Derived from the internal arithmetic branches; guards are retained unless all branch zero equations coincide.'
                source = sp.sstr(original)
                arithmetic_source = sp.sstr(expression)
                # Only emit expressions supported by the portable parser.
                ast.parse(source, mode='eval')
                _expression(source, {**symbols, **({'k': sp.Symbol('k', integer=True)} if family else {})})
                _expression(arithmetic_source, {**symbols, **({'k': sp.Symbol('k', integer=True)} if family else {})})
                if expression.has(sp.zoo, sp.oo, -sp.oo, sp.nan):
                    raise ValueError('Boundary expression is not finite.')
                names = sorted(str(symbol) for symbol in original.free_symbols
                               if str(symbol) in symbols)
                boundary.update(boundary_function=source,
                                boundary_equation=f"{source} {boundary['relation']}",
                                arithmetic_boundary_function=arithmetic_source,
                                arithmetic_boundary_equation=f"{arithmetic_source} {boundary['relation']}",
                                variables=names,
                                resolution_status='PARAMETERIZED' if family else 'RESOLVED')
                if family:
                    boundary['parameters'] = [{'name': 'k', 'domain': 'integers',
                        'exclude': [0] if 'nonzero integer' in boundary.get('note', '') else []}]
                    boundary['resolution_reason'] = 'Enumerate the integer boundary family within D before scalar root finding.'
                functions.append(source)
                equations.append(boundary['boundary_equation'])
                variables.update(names)
            except (ValueError, SyntaxError, KeyError, TypeError, ArithmeticError,
                    NotImplementedError, RecursionError) as error:
                boundary['resolution_reason'] = str(error)
        # Lists preserve multiple boundary equations without inventing extra records.
        record['boundary_functions'] = functions
        record['boundary_equations'] = equations
        record['variables'] = sorted(variables)
        statuses = {boundary['resolution_status'] for boundary in record['boundaries']}
        record['boundary_resolution_status'] = ('UNRESOLVED' if 'UNRESOLVED' in statuses else
                                                 'PARAMETERIZED' if 'PARAMETERIZED' in statuses else 'RESOLVED')
